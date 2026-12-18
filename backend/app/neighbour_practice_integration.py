import json
from datetime import UTC, datetime
from io import BytesIO
from secrets import token_hex, token_urlsafe
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from pytest import MonkeyPatch
from sqlalchemy import Engine, column, table, update

from app.api import create_app
from app.comparison_practice_integration import (
    MISSIONS,
    _assert_frozen,
    _assert_scheduled,
    _key,
)
from app.core.arithmetic import answer_for
from app.core.neighbours import NeighbourStep
from app.kid_auth_integration import COOKIE_ORIGIN, GUARD, _code, _pair, _unlock
from app.numeric_attempt_routes import ComparisonPrompt, MissionProgress
from app.onboarding_integration import PATH as ONBOARDING
from app.onboarding_integration import PAYLOAD
from app.photo_extraction_integration import ScriptedAdapter
from app.repositories import family_data
from app.repositories.database import make_engine
from app.repositories.verdict_disputes import exercise_feedback
from app.services.extraction import extraction_scope
from app.services.generation.neighbours import NeighbourDraft
from app.services.llm.provider import ModelProvider
from app.services.llm.test_worksheet_rows import HUNDREDS, THOUSANDS, transcription
from app.services.parent_auth import provision_local_parent
from app.services.photo_extraction import PhotoExtraction
from app.services.test_practice_plan import SIGN, SUM
from app.test_api import bearer, login


def _synthetic_worksheet(*, offset: int) -> bytes:
    image = Image.new("RGB", (580, 320), "white")
    draw = ImageDraw.Draw(image)
    for i, line in enumerate((
        "Nachbarhunderter         links      Zahl      rechts",
        "                         3500      3.467     3400",
        "                        _____      0         100",
        "Nachbartausender         links      Zahl      rechts",
        "                         3000      3.467     4000",
        "                         4000      5.000     ____",
        "Nachbarn                 3400      3.500     3600",
        "Vergleiche: 8764 < 8647",
        "8 + 7 = 15",
    )):
        draw.text((20 + offset, 20 + i * 30), line, fill="black", font_size=16)
    buffer = BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


def _pending(
    parent: TestClient, engine: Engine, now: datetime, family: UUID, kid: str, owner: dict[str, str],
    *, offset: int = 0,
) -> str:
    upload = parent.post(f"/api/v1/kids/{kid}/documents", content=_synthetic_worksheet(offset=offset), headers={
        **owner, **_key(), "Content-Type": "image/png", "X-Photo-Attestation": "1",
    })
    assert upload.status_code == 202
    data = upload.json()
    scope = extraction_scope("DE-BB", "taxonomy/v0.1")
    endpoint = {**HUNDREDS, "target": "0", "observed_left": None, "observed_right": 100}
    unfinished = {**THOUSANDS, "target": "5.000", "observed_left": 4000, "observed_right": None}
    unclear_step = {**HUNDREDS, "target": "3.500", "step": None, "observed_left": 3400, "observed_right": 3600}
    observations = transcription(HUNDREDS, endpoint, THOUSANDS, unfinished, unclear_step, SIGN, SUM)
    PhotoExtraction(engine, lambda: now).process(family, UUID(data["photo_id"]), ModelProvider(ScriptedAdapter(
        lambda: observations.reconcile(observations).draft(scope).model_dump_json().encode(),
    )))
    return str(data["document_id"])


def _confirm(parent: TestClient, path: str, owner: dict[str, str], *, exclude: bool = False) -> None:
    draft = parent.get(path, headers=owner).json()
    assert draft["status"] == "awaiting_review" and draft["receipt"] is None
    assert draft["usable"] == [1, 3, 6, 7]
    assert draft["draft"]["items"][3]["observed_right"] is None
    assert draft["draft"]["items"][4]["step"] is None
    receipt = parent.post(
        f"{path}/confirm", headers={**owner, **_key()},
        json={"draft_revision": 1, "excluded": [1] if exclude else []},
    )
    assert receipt.status_code == 200 and parent.get(path, headers=owner).json()["receipt"] == receipt.json()
    expected = [(3, "3000|4000"), (6, "<"), (7, "15")]
    assert [(item["ordinal"], item["answer"]) for item in receipt.json()["confirmed_items"]] == (
        expected if exclude else [(1, "3500|3400"), *expected]
    )


def _retry(
    engine: Engine, tablet: TestClient, restarted: TestClient, mission: str,
    exercise: UUID, draft: NeighbourDraft, answer: str,
) -> None:
    endpoint = f"{MISSIONS}/{mission}/exercises/{exercise}/attempts"
    progress = f"{MISSIONS}/{mission}/progress"
    first_key = _key()
    initial = tablet.get(progress).json()
    for malformed in ("4000", "4000|", "|4000", "4.000|5000", "4000|5000|6000"):
        response = tablet.post(endpoint, headers={**GUARD, **first_key}, json={"phase": 1, "answer": malformed})
        assert response.status_code == 422 and response.json()["code"] == "invalid_answer"
        assert tablet.get(progress).json() == initial

    def submit(client: TestClient, key: dict[str, str], phase: int, value: str, status: int) -> dict[str, object]:
        response = client.post(endpoint, headers={**GUARD, **key}, json={"phase": phase, "answer": value})
        assert response.status_code == status
        return dict(response.json())

    low, high = map(int, answer.split("|"))
    out_of_range = f"{low}|10001"
    wrong = submit(tablet, first_key, 1, out_of_range, 201)
    assert wrong["verdict"] == "incorrect" and wrong["reveal_answer"] is None
    assert wrong["rule_version"] == "neighbouring_multiples.v1"
    restarted.cookies.update(tablet.cookies)
    resume = restarted.get(progress).json()
    assert resume == wrong["progress"] and resume["prompt"] == {**initial["prompt"], "phase": 2}
    assert submit(restarted, first_key, 1, out_of_range, 200) == wrong
    assert submit(restarted, _key(), 1, out_of_range, 200) == wrong
    second_key = _key()
    farther = f"{low - draft.step}|{high}" if low else f"{low}|{high + draft.step}"
    revealed = submit(restarted, second_key, 2, farther, 201)
    assert revealed["verdict"] == "incorrect" and revealed["reveal_answer"] == answer
    assert submit(restarted, second_key, 2, farther, 200) == revealed

    dispute = f"{MISSIONS}/{mission}/attempts/{revealed['attempt_id']}/dispute"
    attempts = table("mission_attempts", column("id"), column("answer"), schema="public")
    # Historical incorrect verdict on a correct submission; the exercise snapshot remains untouched.
    with engine.begin() as connection:
        assert isinstance(revealed["attempt_id"], str)
        attempt = UUID(revealed["attempt_id"])
        connection.execute(update(attempts).where(attempts.c.id == attempt).values(answer=answer))
    report = restarted.post(dispute, headers=GUARD, json={"reason": "answer"})
    assert report.status_code == 201
    with engine.connect() as connection:
        stored, = [json.loads(row) for row in exercise_feedback(connection) if report.json()["dispute_id"] in row]
        assert stored["report"]["status"] == "eligible_for_remediation"
        assert stored["exercise"]["parameters"] == draft.model_dump()
        assert stored["exercise"]["rule_version"] == "neighbouring_multiples.v1"
        connection.execute(update(attempts).where(attempts.c.id == attempt).values(answer=farther))
        connection.commit()


def _finish(engine: Engine, tablet: TestClient, restarted: TestClient, mission: str) -> None:
    seen: set[tuple[str, tuple[int, ...]]] = set()
    steps: set[NeighbourStep] = set()
    for left in range(12, 0, -1):
        response = tablet.get(f"{MISSIONS}/{mission}/progress")
        prompt = MissionProgress.model_validate_json(response.content).prompt
        assert prompt is not None and prompt.phase == 1 and prompt.remaining == left
        draft = prompt.parameters
        assert draft.identity not in seen
        seen.add(draft.identity)
        if isinstance(draft, NeighbourDraft):
            low = (draft.target - 1) // draft.step * draft.step
            high = (draft.target // draft.step + 1) * draft.step
            key = f"{low}|{high}"
            assert set(response.json()["prompt"]["parameters"]) == {"kind", "version", "profile", "topic_id", "target", "step"}
            if not steps:
                _retry(engine, tablet, restarted, mission, prompt.exercise_id, draft, key)
                steps.add(draft.step)
                continue
            steps.add(draft.step)
        elif isinstance(draft, ComparisonPrompt):
            key = "<" if draft.left < draft.right else ">" if draft.left > draft.right else "="
        else:
            key = answer_for(draft.operation, draft.operands)
        endpoint = f"{MISSIONS}/{mission}/exercises/{prompt.exercise_id}/attempts"
        saved = tablet.post(endpoint, headers={**GUARD, **_key()}, json={"phase": 1, "answer": key})
        assert saved.status_code == 201 and saved.json()["verdict"] == "correct"
    assert steps == {100, 1000}
    assert {family for family, _ in seen} >= {"compare_natural.v1", "neighbouring_multiples.v1"}


def _verify(engine: Engine, *, browser: bool) -> tuple[str, str, str, str]:
    url = engine.url.render_as_string(hide_password=False)
    now = datetime.now(UTC)
    email, password = "neighbours@example.test", token_urlsafe()
    family = provision_local_parent(url, email, password)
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
            document = _pending(parent, engine, now, family, kid, owner)
            page = f"/api/v1/documents/{document}"
            _confirm(parent, page, owner)
            response = tablet.post(MISSIONS, headers={**GUARD, **_key()}, json={"mission_type": "fresh"})
            assert response.status_code == 201
            mission = response.json()
            mission_id, receipt = mission["mission_id"], mission["source_receipt_id"]
            _finish(engine, tablet, restarted, mission_id)
            _assert_frozen(engine, mission_id, receipt, None)
            _assert_scheduled(engine, kid)
            result = parent.get(f"{page}/result", headers=owner).json()
            assert (result["mission_id"], result["source_receipt_id"], result["correct_exercise_count"]) == (
                mission_id, receipt, 11,
            )
            sessions = parent.get("/api/v1/documents/practice-history", headers=owner, params={"kid_id": kid})
            assert sessions.status_code == 200
            session, = sessions.json()
            assert {item["parameters"].get("step") for item in session["exercises"]} == {None, 100, 1000}
            missed, = [item for item in session["exercises"] if item["outcome"] == "revealed"]
            parameters = NeighbourDraft.model_validate(missed["parameters"])
            low = (parameters.target - 1) // parameters.step * parameters.step
            high = (parameters.target // parameters.step + 1) * parameters.step
            assert missed["answers"][0] == f"{low}|10001"
            assert missed["solution"] == f"{low}|{high}"
            pending = _pending(parent, engine, now, family, kid, owner, offset=10)
            if not browser:
                _confirm(parent, f"/api/v1/documents/{pending}", owner, exclude=True)
    if not browser:
        with engine.begin() as connection:
            family_data.erase(connection, family)
    return email, password, kid, pending


def verify_neighbour_practice(engine: Engine) -> None:
    _verify(engine, browser=False)
    print("PASS: #155 mixed review exclusion, original wrong pair and both steps in history, one A9 bucket, frozen replay")


def neighbour_history_fixture(url: str) -> tuple[str, str, str, str]:
    engine = make_engine(url)
    try:
        return _verify(engine, browser=True)
    finally:
        engine.dispose()
