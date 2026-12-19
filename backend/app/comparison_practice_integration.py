import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from secrets import token_hex, token_urlsafe
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from httpx2 import Response
from pytest import MonkeyPatch
from sqlalchemy import Engine, column, select, table, update

from app.api import create_app
from app.core.arithmetic import answer_for
from app.kid_auth_integration import COOKIE_ORIGIN, GUARD, _code, _pair, _unlock
from app.numeric_attempt_routes import ComparisonPrompt, MissionProgress
from app.onboarding_integration import PATH as ONBOARDING
from app.onboarding_integration import PAYLOAD
from app.photo_extraction_integration import ScriptedAdapter
from app.repositories import family_data
from app.repositories.database import make_engine
from app.repositories.verdict_disputes import exercise_feedback
from app.services.extraction import extraction_scope
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.llm.provider import ModelProvider
from app.services.llm.schemas import Issue
from app.services.llm.worksheet_rows import Transcription
from app.services.parent_auth import provision_local_parent
from app.services.photo_extraction import PhotoExtraction
from app.services.test_photo_sanitization import synthetic_photo
from app.services.test_practice_plan import GRID, SIGN, SUM
from app.test_api import bearer, login

MISSIONS = "/api/v1/kid/missions"
ZERO_DIVISOR = {
    "kind": "arithmetic", "layout": "inline", "printed_operator": ":", "blank_position": "result", "operands": [42, 0],
    "answer": None, "mark": "unmarked",
}
MISSING_ADDENDS = (
    {**SUM, "blank_position": "second_addend", "operands": [34, 50], "answer": "17"},
    {**SUM, "blank_position": "first_addend", "operands": [16, 50], "answer": "35"},
)


def _key() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid4())}


@dataclass(frozen=True)
class RetryEvidence:
    wrong_sign_dispute: UUID
    second_attempt: UUID
    correct_sign: str


def _retry(
    tablet: TestClient, restarted: TestClient, mission: str, exercise: UUID, expected: str,
) -> RetryEvidence:
    root = f"{MISSIONS}/{mission}"
    progress = f"{root}/progress"
    endpoint = f"{root}/exercises/{exercise}/attempts"
    first_key = _key()
    initial = tablet.get(progress).json()
    for broken in ({"answer": ["?"]}, {"answer": 0}, {"answer": None}, {"choice": "?"}, {"answer": "?", "phase": "1"}):
        response = tablet.post(endpoint, headers={**GUARD, **first_key}, json={"phase": 1, **broken})
        assert response.status_code == 422
        assert tablet.get(progress).json() == initial

    def submit(client: TestClient, key: dict[str, str], phase: int, answer: str) -> Response:
        return client.post(endpoint, headers={**GUARD, **key}, json={"phase": phase, "answer": answer})

    wrong = submit(tablet, first_key, 1, "?")
    saved = wrong.json()
    assert wrong.status_code == 201 and saved["verdict"] == "incorrect"
    assert saved["rule_version"] == "compare_natural.v1" and saved["reveal_answer"] is None
    assert saved["progress"]["prompt"] == {**initial["prompt"], "phase": 2}
    restarted.cookies.update(tablet.cookies)
    assert restarted.get(progress).json() == saved["progress"]
    for key in (first_key, _key()):
        replay = submit(restarted, key, 1, "?")
        assert replay.status_code == 200 and replay.json() == saved
    assert submit(restarted, first_key, 1, expected).status_code == 409
    second_key = _key()
    result = submit(restarted, second_key, 2, "arbitrary text")
    revealed = result.json()
    assert result.status_code == 201 and revealed["verdict"] == "incorrect"
    assert revealed["reveal_answer"] == expected and "arbitrary text" not in result.text
    assert revealed["answer"] == "?"
    for key in (second_key, _key()):
        replay = submit(restarted, key, 2, "arbitrary text")
        assert replay.status_code == 200 and replay.json() == revealed
    assert submit(restarted, _key(), 2, expected).status_code == 409
    assert submit(restarted, _key(), 3, expected).status_code == 422
    response = restarted.post(f"{root}/attempts/{saved['attempt_id']}/dispute", headers=GUARD, json={"reason": "answer"})
    assert response.status_code == 201
    replayed = restarted.post(f"{root}/attempts/{saved['attempt_id']}/dispute", headers=GUARD, json={"reason": "rule"})
    assert replayed.status_code == 200 and replayed.json() == response.json()
    return RetryEvidence(UUID(response.json()["dispute_id"]), UUID(revealed["attempt_id"]), expected)


def _finish(
    tablet: TestClient, restarted: TestClient, mission: str, retry: bool,
) -> tuple[set[tuple[str, tuple[int, ...]]], RetryEvidence | None]:
    seen: set[tuple[str, tuple[int, ...]]] = set()
    dispute = None
    retried_addends: set[str] = set()
    for index in range(12):
        progress_path = f"{MISSIONS}/{mission}/progress"
        saved = tablet.get(progress_path)
        prompt = MissionProgress.model_validate_json(saved.content).prompt
        assert prompt is not None and prompt.phase == 1 and prompt.remaining == 12 - index
        draft = prompt.parameters
        assert draft.identity not in seen
        seen.add(draft.identity)
        if isinstance(draft, ComparisonPrompt):
            assert tuple(draft.interaction.choices) == ("<", "=", ">")
            assert set(saved.json()["prompt"]["parameters"]) == {
                "kind", "version", "profile", "topic_id", "left", "right", "interaction",
            }
            answer = "<" if draft.left < draft.right else ">" if draft.left > draft.right else "="
            if retry and dispute is None:
                dispute = _retry(tablet, restarted, mission, prompt.exercise_id, answer)
                continue
        else:
            assert isinstance(draft, ArithmeticDraft)
            answer = (str(draft.operands[1] - draft.operands[0]) if draft.blank_position != "result"
                      else answer_for(draft.operation, draft.operands))
        endpoint = f"{MISSIONS}/{mission}/exercises/{prompt.exercise_id}/attempts"
        phase = 1
        if (isinstance(draft, ArithmeticDraft) and draft.blank_position != "result"
                and draft.blank_position not in retried_addends):
            wrong = tablet.post(endpoint, headers={**GUARD, **_key()}, json={"phase": 1, "answer": str(int(answer) + 1)})
            assert wrong.status_code == 201 and wrong.json()["verdict"] == "incorrect"
            restarted.cookies.update(tablet.cookies)
            frozen = restarted.get(progress_path).json()["prompt"]
            assert frozen == {**saved.json()["prompt"], "phase": 2}
            retried_addends.add(draft.blank_position)
            phase = 2
        body = {"phase": phase, "answer": answer}
        key = _key()
        response = tablet.post(endpoint, headers={**GUARD, **key}, json=body)
        assert response.status_code == 201 and response.json()["verdict"] == "correct"
        assert response.json()["reveal_answer"] is None
        if index == 11:
            assert response.json()["progress"]["status"] == "completed"
            replay = tablet.post(endpoint, headers={**GUARD, **key}, json=body)
            assert replay.status_code == 200 and replay.json() == response.json()
    assert tablet.get(f"{MISSIONS}/{mission}/progress").json()["reward"]["amount"] > 0
    return seen, dispute


def verify_comparison_practice(engine: Engine) -> None:
    for mixed in (True, False):
        _verify(engine, mixed)
    print("PASS: #152 mixed and comparison-only Fresh/Reinforcement, frozen retry, review and one reward per mission")
    print("PASS: #152 current readers reopened v3 drafts, tagged receipts and completed history after app shutdown")
    print("PASS: #152 persisted rejection of the correct sign is eligible for remediation under the frozen rule")


def comparison_history_fixture(url: str) -> tuple[str, str]:
    engine = make_engine(url)
    try:
        return _verify(engine, True, browser=True)
    finally:
        engine.dispose()


def _verify(engine: Engine, mixed: bool, *, browser: bool = False) -> tuple[str, str]:
    url = engine.url.render_as_string(hide_password=False)
    draft_time = datetime.now(UTC) if browser else datetime(2026, 12, 17, 12, tzinfo=UTC)
    now = draft_time
    password = token_urlsafe()
    email = f"comparison-{mixed}@example.test"
    family = provision_local_parent(url, email, password)
    extraction = PhotoExtraction(engine, lambda: now)
    scope = extraction_scope("DE-BB", "taxonomy/v0.1")
    grouped_sign = {**SIGN, "left": "8.764", "right": "8.647"}
    rows: list[Mapping[str, object]] = (
        [grouped_sign, GRID, ZERO_DIVISOR, {**SUM, "mark": "uncertain"}] if mixed else [grouped_sign]
    )
    if browser:
        rows.extend(MISSING_ADDENDS)
    usable = [1, 4, 5, 6] if browser else [1, 4] if mixed else [1]
    unmarked = [{**SUM, "operands": [8, n], "answer": str(8 + n)} for n in range(7, 43)]
    with MonkeyPatch.context() as settings:
        settings.setenv("KNOWDOM_DATABASE_URL", url)
        settings.setenv("KNOWDOM_PARENT_AUTH_KEY", token_hex(32))
        settings.setenv("KNOWDOM_SYNTHETIC_ONBOARDING", "1")
        app = create_app(auth_clock=lambda: now)
        with (
            TestClient(app) as parent,
            TestClient(app, base_url=COOKIE_ORIGIN) as tablet,
            TestClient(create_app(auth_clock=lambda: now), base_url=COOKIE_ORIGIN) as restarted,
        ):
            owner = bearer(login(parent, email, password).access_token)
            profile = parent.post(ONBOARDING, json=PAYLOAD, headers={**owner, **_key()})
            assert profile.status_code == 200
            kid = profile.json()["kid_id"]
            pin = f"{uuid4().int % 10_000:04d}"
            assert parent.put("/api/v1/parent/kid-pin", headers=owner, json={"pin": pin}).status_code == 204
            assert _pair(tablet, _code(parent, owner)) == 204 and _unlock(tablet, pin) == 200

            def extracted_page(issue: Issue | None = None, *, arithmetic_only: bool = False) -> str:
                missing = issue == "missing_item"
                photo = parent.post(f"/api/v1/kids/{kid}/documents", content=synthetic_photo(
                    (19, 20, 3 if arithmetic_only else 1 if missing else 2),
                ), headers={
                    **owner, **_key(), "Content-Type": "image/png", "X-Photo-Attestation": "1",
                })
                assert photo.status_code == 202
                observations: Sequence[Mapping[str, object]] = unmarked if arithmetic_only else rows
                issues = [issue] if issue else []
                if missing:
                    observations = [GRID] * 46 + [
                        {**SIGN, "left": str(8700 + n), "mark": "unmarked"} for n in range(12)
                    ]
                    issues.append("unsupported_layout")
                transcript = Transcription.model_validate_json(json.dumps({"rows": observations, "issues": issues}))
                extraction.process(family, UUID(photo.json()["photo_id"]), ModelProvider(ScriptedAdapter(
                    lambda: transcript.draft(scope).model_dump_json().encode(),
                )))
                return f"/api/v1/documents/{photo.json()['document_id']}"

            if mixed:
                uncertain = extracted_page("missing_item")
                uncertain_draft = parent.get(uncertain, headers=owner).json()["draft"]
                assert uncertain_draft["coverage"] == "incomplete"
                assert uncertain_draft["issues"] == ["missing_item", "unsupported_layout"]
                assert len(uncertain_draft["items"]) == 58
                arithmetic = extracted_page("unsupported_layout", arithmetic_only=True)
                arithmetic_draft = parent.get(arithmetic, headers=owner).json()["draft"]
                assert arithmetic_draft["schema_version"] == "vision-extraction.v3"
                assert arithmetic_draft["coverage"] == "incomplete"
                assert arithmetic_draft["issues"] == ["unsupported_layout"]
            page = extracted_page("unsupported_layout" if mixed else None)
            draft = parent.get(page, headers=owner).json()
            assert draft["coverage_allows_confirmation"] and draft["conflicts"] == [1]
            assert draft["usable"] == usable
            assert draft["draft"]["items"][0]["observed_sign"] == "<"
            assert draft["draft"]["items"][0]["observed_mark"] == "correct"
            if mixed:
                assert draft["draft"]["coverage"] == "incomplete"
                assert draft["draft"]["issues"] == ["unsupported_layout"]
                assert draft["draft"]["items"][2] == {
                    "kind": "excluded", "ordinal": 3, "page": 1, "reason": "unmapped_item",
                }
            receipt = parent.post(f"{page}/confirm", headers={**owner, **_key()}, json={"draft_revision": 1})
            assert receipt.status_code == 200
            assert parent.get(page, headers=owner).json()["receipt"] == receipt.json()
            assert [item["ordinal"] for item in receipt.json()["confirmed_items"]] == usable
            if mixed:
                assert receipt.json()["confirmed_items"][1]["observed_mark"] == "uncertain"

            previous: set[tuple[str, tuple[int, ...]]] = set()
            for recipe in (("fresh",) if browser else ("fresh", "reinforcement")):
                assert _unlock(tablet, pin) == 200
                response = tablet.post(MISSIONS, headers={**GUARD, **_key()}, json={"mission_type": recipe})
                assert response.status_code == 201
                mission = response.json()
                assert mission["source_receipt_id"] == receipt.json()["receipt_id"]
                assert {block["topic_id"] for block in mission["blocks"]} == ({"A9", "A2"} if mixed else {"A9"})
                seen, dispute = _finish(tablet, restarted, mission["mission_id"], retry=recipe == "fresh")
                assert seen.isdisjoint(previous)
                previous = seen
                _assert_frozen(engine, mission["mission_id"], receipt.json()["receipt_id"], dispute)
                if recipe == "fresh":
                    assert dispute is not None
                    result = parent.get(f"{page}/result", headers=owner).json()
                    assert result["mission_id"] == mission["mission_id"] and result["correct_exercise_count"] == 11
                    history = parent.get("/api/v1/documents/practice-history", headers=owner, params={"kid_id": kid})
                    session, = history.json()
                    assert session["mission_id"] == mission["mission_id"]
                    missed, = [item for item in session["exercises"] if item["outcome"] == "revealed"]
                    assert missed["parameters"]["kind"] == "compare_natural"
                    assert missed["answers"] == ["?", "?"] and missed["solution"] in ("<", "=", ">")
                    _assert_scheduled(engine, kid)
                    if not browser:
                        if not mixed:
                            _assert_replay_of_rejected_correct_sign(engine, restarted, mission["mission_id"], dispute)
                        now += timedelta(days=1)
        if mixed:
            with TestClient(create_app(auth_clock=lambda: draft_time)) as recovered:
                recovered_owner = bearer(login(recovered, email, password).access_token)
                reopened = recovered.get(uncertain, headers=recovered_owner)
                assert reopened.status_code == 200 and reopened.json()["draft"] == uncertain_draft
                assert reopened.json()["coverage_allows_confirmation"]
                assert reopened.json()["usable"] == list(range(47, 59))
                if not browser:
                    partial_receipt = recovered.post(
                        f"{uncertain}/confirm", headers={**recovered_owner, **_key()}, json={"draft_revision": 1},
                    )
                    assert partial_receipt.status_code == 200
                    assert [item["ordinal"] for item in partial_receipt.json()["confirmed_items"]] == list(range(47, 59))
                    assert recovered.get(uncertain, headers=recovered_owner).json()["receipt"] == partial_receipt.json()
                reopened = recovered.get(arithmetic, headers=recovered_owner)
                assert reopened.status_code == 200 and reopened.json()["draft"] == arithmetic_draft
                assert reopened.json()["coverage_allows_confirmation"]
                assert reopened.json()["usable"] == list(range(1, 37))
                if not browser:
                    unmarked_receipt = recovered.post(
                        f"{arithmetic}/confirm", headers={**recovered_owner, **_key()}, json={"draft_revision": 1},
                    )
                    assert unmarked_receipt.status_code == 200
                    assert [item["observed_mark"] for item in unmarked_receipt.json()["confirmed_items"]] == [
                        "unmarked",
                    ] * 36
                reopened = recovered.get(page, headers=recovered_owner)
                assert reopened.status_code == 200 and reopened.json()["receipt"] == receipt.json()
                saved = recovered.get("/api/v1/documents/practice-history", headers=recovered_owner, params={
                    "kid_id": kid,
                })
                assert saved.status_code == 200 and session in saved.json()
    if not browser:
        with engine.begin() as connection:
            family_data.erase(connection, family)
    return email, password


def _assert_frozen(engine: Engine, mission: str, receipt: str, dispute: RetryEvidence | None) -> None:
    exercises = table("mission_exercises", column("mission_id"), column("source_receipt_id"), schema="public")
    ledger = table("economy_entry", column("cause_type"), column("cause_id"), schema="public")
    with engine.connect() as connection:
        sources = list(connection.scalars(select(exercises.c.source_receipt_id).where(
            exercises.c.mission_id == UUID(mission),
        )))
        assert sources == [UUID(receipt)] * 12
        assert len(connection.execute(select(ledger.c.cause_id).where(
            ledger.c.cause_type == "mission_complete", ledger.c.cause_id == UUID(mission),
        )).all()) == 1
        if dispute is not None:
            report, = [json.loads(row) for row in exercise_feedback(connection) if str(dispute.wrong_sign_dispute) in row]
            assert report["report"]["status"] == "maintainer_review"
            assert report["exercise"]["rule_version"] == "compare_natural.v1"
            assert report["exercise"]["parameters"]["kind"] == "compare_natural"
            assert report["attempt"]["verdict"] == "incorrect"


def _assert_replay_of_rejected_correct_sign(
    engine: Engine, tablet: TestClient, mission: str, dispute: RetryEvidence,
) -> None:
    attempts = table("mission_attempts", column("id"), column("answer"), column("verdict"), schema="public")
    # Simulate a historical rejected correct sign; leave the saved rule snapshot intact.
    with engine.begin() as connection:
        changed = connection.execute(update(attempts).where(
            attempts.c.id == dispute.second_attempt, attempts.c.answer == "?", attempts.c.verdict == "incorrect",
        ).values(answer=dispute.correct_sign).returning(attempts.c.id)).scalar_one()
        assert changed == dispute.second_attempt
    endpoint = f"{MISSIONS}/{mission}/attempts/{dispute.second_attempt}/dispute"
    response = tablet.post(endpoint, headers=GUARD, json={"reason": "answer"})
    assert response.status_code == 201
    with engine.connect() as connection:
        report_id = response.json()["dispute_id"]
        report, = [json.loads(row) for row in exercise_feedback(connection) if report_id in row]
    assert report["exercise"]["rule_version"] == "compare_natural.v1"
    assert report["exercise"]["answer_key"] == report["attempt"]["answer"] == dispute.correct_sign
    assert report["attempt"]["verdict"] == "incorrect"
    assert report["report"]["status"] == "eligible_for_remediation"


def _assert_scheduled(engine: Engine, kid: str) -> None:
    reviews = table(
        "mission_topic_reviews", column("kid_id"), column("topic_id"), column("rating"), schema="public",
    )
    with engine.connect() as connection:
        assert list(connection.scalars(select(reviews.c.rating).where(
            reviews.c.kid_id == UUID(kid), reviews.c.topic_id == "A9",
        ))) == ["again"]
