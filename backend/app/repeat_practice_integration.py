from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from itertools import count
from pathlib import Path
from threading import Barrier
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from httpx2 import Response
from pydantic import TypeAdapter
from pytest import MonkeyPatch
from sqlalchemy import Engine, MetaData, Table, Text, cast, select
from sqlalchemy.exc import IntegrityError

from app.api import create_app
from app.core.arithmetic import answer_for
from app.core.progress import ProgressArchive, SavedProgress
from app.family_data_integration import ERASE
from app.first_mission_routes import MissionSummary
from app.kid_auth_integration import COOKIE_ORIGIN, GUARD, _code, _pair, _unlock
from app.numeric_attempt_routes import (
    MissionProgress,
    NumericAttemptResponse,
    NumericPrompt,
)
from app.onboarding_integration import PATH as ONBOARDING
from app.onboarding_integration import PAYLOAD
from app.photo_extraction_integration import ScriptedAdapter
from app.repeat_practice_migration_integration import (
    verify_repeat_practice_downgrade_guard,
)
from app.repositories import first_mission, progress
from app.services.curriculum import curriculum_exercises
from app.services.exercise_contracts import ExerciseDraft, read_draft
from app.services.first_mission import Selection
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.generation.comparison import ComparisonDraft
from app.services.generation.neighbours import NeighbourDraft
from app.services.llm.provider import ModelProvider
from app.services.parent_auth import provision_local_parent
from app.services.photo_extraction import PhotoExtraction
from app.services.progress import refresh
from app.services.test_photo_sanitization import synthetic_photo
from app.test_api import bearer, login
from app.worksheet_review_routes import WorksheetReceipt

MISSIONS = "/api/v1/kid/missions"
PRACTICE = "/api/v1/kid/practice"
FIRST_PAGE = Path("docs/fixtures/m1-a4-single-error/extraction.v1.json").read_bytes()
_archive = TypeAdapter(ProgressArchive)
SECOND_PAGE = b"""{
  "schema_version": "vision-extraction.v2", "curriculum_id": "DE-BB",
  "taxonomy_version": "taxonomy/v0.1", "coverage": "complete", "issues": [],
  "items": [{"page":1,"ordinal":1,"operation":"multiplication","layout":"inline","operands":[7,8],
             "observed_answer":"56","observed_mark":"correct","legibility":"clear","topic_id":"A2"}]
}"""


def _key() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid4())}


def _start(
    tablet: TestClient, key: dict[str, str], expected_status: int, mission_type: Selection = "reinforcement",
    *, after: UUID | None = None,
) -> MissionSummary:
    response = tablet.post(MISSIONS, headers={**GUARD, **key}, json=_start_body(mission_type, after))
    assert response.status_code == expected_status, response.text
    return MissionSummary.model_validate_json(response.content)


def _start_body(mission_type: Selection, after: UUID | None) -> dict[str, str]:
    choice: dict[str, str] = {"mission_type": mission_type}
    if after is not None:
        choice["after_mission_id"] = str(after)
    return choice


def _prompt(tablet: TestClient, mission: MissionSummary) -> NumericPrompt:
    prompt = MissionProgress.model_validate_json(tablet.get(f"{MISSIONS}/{mission.mission_id}/progress").content).prompt
    assert prompt is not None
    return prompt


def _drafts(engine: Engine, mission: MissionSummary) -> tuple[ExerciseDraft, ...]:
    with engine.connect() as connection:
        exercises = Table("mission_exercises", MetaData(), autoload_with=connection, schema="public")
        query = select(cast(exercises.c.parameters, Text)).where(exercises.c.mission_id == mission.mission_id)
        return tuple(read_draft(raw) for raw in connection.scalars(query.order_by(exercises.c.ordinal)))


def _answer(
    tablet: TestClient, mission: MissionSummary, prompt: NumericPrompt, key: dict[str, str], *, wrong: bool = False,
    active_ms: int | None = 2000,
) -> Response:
    draft = prompt.parameters
    if isinstance(draft, ComparisonDraft):
        answer = "<" if draft.left < draft.right else ">" if draft.left > draft.right else "="
        if wrong:
            answer = "=" if answer != "=" else "<"
    elif isinstance(draft, NeighbourDraft):
        lower = (draft.target - 1) // draft.step * draft.step
        upper = (draft.target // draft.step + 1) * draft.step
        answer = f"{lower}|{upper + int(wrong)}"
    else:
        assert isinstance(draft, ArithmeticDraft)
        answer = (str(draft.operands[1] - draft.operands[0]) if draft.blank_position != "result"
                  else answer_for(draft.operation, draft.operands))
        if wrong:
            answer = "0R0" if draft.operation == "division" else str(int(answer) + 1)
    return tablet.post(
        f"{MISSIONS}/{mission.mission_id}/exercises/{prompt.exercise_id}/attempts", headers={**GUARD, **key},
        json={"phase": prompt.phase, "answer": answer, "active_ms": active_ms},
    )


def _finish(
    tablet: TestClient, mission: MissionSummary, *, active_ms: int | None = 2000, count: int = 12,
) -> tuple[NumericAttemptResponse, set[tuple[str, tuple[int, ...]]]]:
    identities: set[tuple[str, tuple[int, ...]]] = set()
    for remaining in range(count, 0, -1):
        prompt = _prompt(tablet, mission)
        assert prompt.remaining == remaining
        identities.add(prompt.parameters.identity)
        key = _key()
        response = _answer(tablet, mission, prompt, key, active_ms=active_ms)
        assert response.status_code == 201
    committed = NumericAttemptResponse.model_validate_json(response.content)
    assert committed.progress.status == "completed" and committed.progress.reward is not None
    assert len(identities) == count
    for retry in (key, _key()):
        replay = _answer(tablet, mission, prompt, retry, active_ms=active_ms)
        assert replay.status_code == 200 and replay.json() == response.json()
    return committed, identities


def _duplicate_starts(
    tablet: TestClient, choice: Selection = "fresh", *, after: UUID | None = None,
) -> tuple[MissionSummary, tuple[dict[str, str], ...]]:
    barrier = Barrier(2, timeout=5)

    def start(key: dict[str, str], mission_type: Selection) -> Response:
        barrier.wait()
        return tablet.post(MISSIONS, headers={**GUARD, **key}, json=_start_body(mission_type, after))

    keys = (_key(), _key())
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(start, keys[0], choice)
        second = pool.submit(start, keys[1], choice)
        results = [first.result(timeout=10), second.result(timeout=10)]
    assert sorted(result.status_code for result in results) == [200, 201]
    assert results[0].json() == results[1].json()
    return MissionSummary.model_validate_json(results[0].content), keys


def verify_repeat_practice(engine: Engine) -> None:
    url = engine.url.render_as_string(hide_password=False)
    email, password = "repeat-practice@example.test", "synthetic-password"
    family = provision_local_parent(url, email, password)
    now = datetime(2026, 7, 1, 21, 58, tzinfo=UTC)
    with MonkeyPatch.context() as config:
        config.setenv("KNOWDOM_DATABASE_URL", url)
        config.setenv("KNOWDOM_PARENT_AUTH_KEY", "a" * 64)
        config.setenv("KNOWDOM_SYNTHETIC_ONBOARDING", "1")
        identifiers = count(1)
        config.setattr("app.services.first_mission.uuid4", lambda: UUID(int=next(identifiers)))
        app = create_app(auth_clock=lambda: now)
        with TestClient(app) as parent, TestClient(app, base_url=COOKIE_ORIGIN) as tablet:
            owner = bearer(login(parent, email, password).access_token)
            profile = parent.post(ONBOARDING, json=PAYLOAD, headers={**owner, **_key()})
            assert profile.status_code == 200
            kid = profile.json()["kid_id"]
            pin = "2473"
            assert parent.put("/api/v1/parent/kid-pin", headers=owner, json={"pin": pin}).status_code == 204
            assert _pair(tablet, _code(parent, owner)) == 204
            assert _unlock(tablet, pin) == 200
            assert tablet.get(PRACTICE).json()["status"] == "ready"

            def upload(color: tuple[int, int, int], fixture: bytes) -> str:
                response = parent.post(f"/api/v1/kids/{kid}/documents", content=synthetic_photo(color), headers={
                    **owner, **_key(), "Content-Type": "image/png", "X-Photo-Attestation": "1",
                })
                assert response.status_code == 202
                PhotoExtraction(engine, lambda: now).process(
                    family, UUID(response.json()["photo_id"]), ModelProvider(ScriptedAdapter(lambda: fixture)),
                )
                return f"/api/v1/documents/{response.json()['document_id']}"

            def confirm(path: str) -> WorksheetReceipt:
                response = parent.post(f"{path}/confirm", headers={**owner, **_key()}, json={"draft_revision": 1})
                assert response.status_code == 200, response.text
                return WorksheetReceipt.model_validate_json(response.content)

            original = upload((7, 8, 24), FIRST_PAGE)
            first_receipt = confirm(original)
            assert tablet.get(PRACTICE).json()["available_mission_types"] == ["daily", "fresh"]
            rejected = tablet.post(MISSIONS, headers={**GUARD, **_key()}, json={"mission_type": "reinforcement"})
            assert rejected.status_code == 409 and rejected.json() == {"code": "mission_type_unavailable"}
            daily, first_keys = _duplicate_starts(tablet)
            assert tablet.get(PRACTICE).json()["available_mission_types"] == []
            assert _start(tablet, _key(), 200, "reinforcement") == daily
            assert daily.sequence == 1
            assert daily.source_receipt_id == first_receipt.receipt_id
            _prove_single_active(engine, UUID(kid), daily)
            first, first_problems = _finish(tablet, daily)
            assert first.progress.reward is not None and first.progress.reward.amount == 15
            assert tablet.get(PRACTICE).json()["status"] == "completed"
            assert tablet.get(PRACTICE).json()["available_mission_types"] == ["daily", "reinforcement"]
            pending = upload((21, 13, 1), SECOND_PAGE)
            second_key = _key()
            review = _start(tablet, second_key, 201)
            assert review.sequence == 2 and review.practice_date == daily.practice_date
            assert review.source_receipt_id == first_receipt.receipt_id
            before_confirmation = tablet.get(PRACTICE).json()
            new_receipt = confirm(pending)
            assert new_receipt.next_practice_date == daily.practice_date
            assert tablet.get(PRACTICE).json() == before_confirmation
            assert before_confirmation["available_mission_types"] == []
            assert _start(tablet, _key(), 200, "fresh") == review
            assert parent.get(pending + "/result", headers=owner).json() == {"status": "pending"}
            second, second_problems = _finish(tablet, review)
            assert not (first_problems & second_problems)
            assert second.progress.reward is not None and second.progress.reward.amount == 8
            assert second.progress.reward.material == "review"
            prior_result = parent.get(original + "/result", headers=owner).json()
            assert prior_result["mission_id"] == str(review.mission_id)
            assert prior_result["committed_reward_summary"]["mission_completion_amount"] == 8

            assert tablet.get(PRACTICE).json()["available_mission_types"] == ["daily", "fresh", "reinforcement"]
            mixed = _start(tablet, _key(), 201, "fresh")
            assert mixed.sequence == 3 and {block.topic_id for block in mixed.blocks} == {"A2", "A4"}
            for key in first_keys:
                replay = _start(tablet, key, 200)
                assert replay.mission_id == daily.mission_id and replay.status == "completed"
            assert _start(tablet, second_key, 200).mission_id == review.mission_id
            assert parent.get(original + "/result", headers=owner).json() == prior_result
            third, _ = _finish(tablet, mixed, active_ms=None)
            assert tablet.get(PRACTICE).json()["available_mission_types"] == ["daily", "reinforcement"]
            assert third.progress.reward is not None and third.progress.reward.amount == 11
            assert third.progress.reward.material == "mixed"
            for worksheet in (original, pending):
                result = parent.get(worksheet + "/result", headers=owner).json()
                assert result["mission_id"] == str(mixed.mission_id)
                assert result["attempt_ids"][-1] == str(third.attempt_id)
                assert result["committed_reward_summary"]["mission_completion_amount"] == 11
            saved = _verify_same_day_reporting(parent, engine, now, owner, family, kid, (mixed, review, daily))
            for sequence, expected in ((4, 6), (5, 0)):
                extra = _start(tablet, _key(), 201)
                assert extra.sequence == sequence
                completed, _ = _finish(tablet, extra)
                assert completed.progress.reward is not None and completed.progress.reward.amount == expected
            assert tablet.get("/api/v1/kid/treasury").json() == {"balance": 140}
            _refresh_progress(engine, now)
            assert _read_archive(parent, owner, kid)[2:] == saved

            extra = _start(tablet, _key(), 201)
            miss = _answer(tablet, extra, _prompt(tablet, extra), _key(), wrong=True)
            assert miss.status_code == 201 and miss.json()["verdict"] == "incorrect"
            retry = _prompt(tablet, extra)
            assert retry.phase == 2
            with TestClient(create_app(auth_clock=lambda: now), base_url=COOKIE_ORIGIN,
                            cookies=tablet.cookies) as reloaded:
                assert _start(reloaded, _key(), 200) == extra
                assert _prompt(reloaded, extra) == retry
                now += timedelta(minutes=3)
                assert _answer(reloaded, extra, retry, _key()).json() == {"code": "mission_closed"}
                assert reloaded.get(PRACTICE).json()["status"] == "ready"
                assert reloaded.get(f"{MISSIONS}/{extra.mission_id}/progress").json() == {
                    "status": "expired", "prompt": None, "reward": None,
                }
            assert tablet.get("/api/v1/kid/treasury").json() == {"balance": 140}

            now += timedelta(hours=23, minutes=58)
            assert _unlock(tablet, pin) == 200
            next_daily = _start(tablet, _key(), 201)
            assert next_daily.sequence == 1 and next_daily.practice_date == daily.practice_date + timedelta(days=1)
            assert _start(tablet, _key(), 200) == next_daily
            _finish(tablet, next_daily)
            now += timedelta(minutes=2)
            third_daily = _start(tablet, _key(), 201)
            assert third_daily.sequence == 1 and third_daily.practice_date == daily.practice_date + timedelta(days=2)
            _finish(tablet, third_daily)
            _verify_review_dates(engine, UUID(kid), daily, next_daily, third_daily)
            owner = bearer(login(parent, email, password).access_token)
            waiting = upload((15, 25, 35), SECOND_PAGE)
            pending_receipt = confirm(waiting)
            both = tablet.get(PRACTICE).json()
            assert both["available_mission_types"] == ["daily", "fresh", "reinforcement"]
            choice_key = _key()
            for payload in (None, {}, {"mission_type": "unknown"}):
                invalid = tablet.post(MISSIONS, headers={**GUARD, **choice_key}, json=payload)
                assert invalid.status_code == 422
                assert tablet.get(PRACTICE).json() == both
            reinforcement = _start(tablet, choice_key, 201, "reinforcement")
            completed, _ = _finish(tablet, reinforcement)
            assert completed.progress.reward is not None
            assert completed.progress.reward.material == "review" and completed.progress.reward.amount == 8
            assert parent.get(waiting + "/result", headers=owner).json() == {"status": "pending"}
            assert tablet.get(PRACTICE).json()["available_mission_types"] == ["daily", "fresh", "reinforcement"]
            fresh = _start(tablet, _key(), 201, "fresh")
            assert fresh.source_receipt_id == pending_receipt.receipt_id
            _finish(tablet, fresh)
            assert parent.get(waiting + "/result", headers=owner).json()["mission_id"] == str(fresh.mission_id)
            verify_repeat_practice_downgrade_guard(engine)
            state = tablet.get(PRACTICE).json()
            assert not state["daily_completed"] and state["available_mission_types"] == ["daily", "reinforcement"]
            assert parent.get(f"/api/v1/documents/kids/{kid}/daily-result", headers=owner).json() is None
            lesson = _start(tablet, _key(), 201, "daily")
            assert lesson.sequence == fresh.sequence + 1 and lesson.source_receipt_id is None
            with engine.connect() as connection:
                assert first_mission.recent_curriculum_outcomes(connection, family, UUID(kid), lesson.practice_date) == ()
            _, identities = _finish(tablet, lesson)
            assert identities == {
                item.draft.identity for item in curriculum_exercises(seed=lesson.practice_date.isoformat())
            }
            state = tablet.get(PRACTICE).json()
            assert state["daily_completed"] and state["available_mission_types"] == ["extra", "reinforcement"]
            extra = _start(tablet, _key(), 201, "extra", after=lesson.mission_id)
            _finish(tablet, extra)
            assert parent.get(f"/api/v1/documents/kids/{kid}/daily-result", headers=owner).json()["mission_id"] == str(
                lesson.mission_id,
            )
            _verify_review_dates(engine, UUID(kid), daily, next_daily, third_daily, lesson)
            owner = bearer(login(parent, email, password).access_token)
            assert parent.post(ERASE, headers=owner, json={"password": password}).status_code == 204
    print("PASS: F-012/F-022/F-024 concurrent start, start and submission replay, frozen pages, repeat sets, "
          "latest linked results, shared cap, midnight expiry and original-day reviews")


def _prove_single_active(engine: Engine, kid: UUID, daily: MissionSummary) -> None:
    with engine.begin() as connection:
        missions = Table("missions", MetaData(), autoload_with=connection, schema="public")
        try:
            with connection.begin_nested():
                connection.execute(missions.insert().values(
                    id=uuid4(), kid_id=kid, source_receipt_id=daily.source_receipt_id,
                    practice_date=daily.practice_date + timedelta(days=1), sequence=1, status="started",
                    started_at=datetime(2026, 7, 2, tzinfo=UTC), topic_id="A4",
                ))
        except IntegrityError as error:
            assert "mission_one_active" in str(error.orig)
        else:
            raise AssertionError("A second active mission crossed the database boundary")


def _verify_same_day_reporting(
    parent: TestClient, engine: Engine, now: datetime, owner: dict[str, str],
    family: UUID, kid: str, missions: tuple[MissionSummary, ...],
) -> list[SavedProgress]:
    history = parent.get(f"/api/v1/documents/practice-history?kid_id={kid}", headers=owner).json()
    assert [(row["mission_id"], row["coins"]) for row in history] == [
        (str(mission.mission_id), coins) for mission, coins in zip(missions, (11, 8, 15), strict=True)
    ]
    with engine.begin() as connection:
        for index, mission in enumerate(missions):
            job = progress.Refresh(mission.mission_id, "de", mission.practice_date, now)
            sources = progress.practice_attempts(connection, job, now)
            assert {attempt.mission for attempt in sources} == {item.mission_id for item in missions[index:]}
            assert len(sources) == 12 * (len(missions) - index)
    _refresh_progress(engine, now)
    summary = parent.get(f"/api/v1/documents/progress?kid_id={kid}&locale=de", headers=owner).json()
    assert not summary["updating"] and summary["observations"][0]["total"] == 36
    assert (summary["through_practice_date"], summary["through_sequence"], summary["through_mission_id"]) == (
        missions[0].practice_date.isoformat(), missions[0].sequence, str(missions[0].mission_id),
    )
    saved = _read_archive(parent, owner, kid)
    assert [entry.mission_id for entry in saved] == [mission.mission_id for mission in missions]
    assert [entry.observations[0].total for entry in saved] == [36, 24, 12]
    for entry, measured in zip(saved, (0, 1, 1), strict=True):
        assert entry.advice is not None
        assert (entry.advice.target_date, entry.advice.measured_days, entry.advice.reason) == (
            entry.day + timedelta(days=1), measured, "sparse",
        )
    assert summary["advice"]["target_date"] == (saved[0].day + timedelta(days=1)).isoformat()
    assert summary["advice"]["measured_days"] == 0
    with engine.connect() as connection:
        pending = progress.read(connection, family, UUID(kid), "de", now + timedelta(days=1))
        assert pending.updating and pending.through_sequence == 3 and pending.through_mission_id == saved[0].mission_id
        assert pending.observations == saved[0].observations and pending.advice == saved[0].advice
    print("PASS: F-003/F-012 tied completion times use sequence for advice sources, latest snapshot and archive")
    return saved


def _read_archive(parent: TestClient, owner: dict[str, str], kid: str) -> list[SavedProgress]:
    result = parent.get(f"/api/v1/documents/progress-archive?kid_id={kid}&locale=de", headers=owner)
    return _archive.validate_json(result.raise_for_status().content).entries


def _refresh_progress(engine: Engine, now: datetime) -> None:
    while refresh(engine, lambda: now, {"KNOWDOM_SUMMARY_PROVIDER": "templates"}):
        pass


def _verify_review_dates(engine: Engine, kid: UUID, *daily: MissionSummary) -> None:
    with engine.connect() as connection:
        meta = MetaData()
        topics, attempts, exercises = (
            Table(name, meta, autoload_with=connection, schema="public")
            for name in ("mission_topic_reviews", "mission_attempts", "mission_exercises")
        )
        rows = connection.execute(
            topics.join(attempts, topics.c.attempt_id == attempts.c.id)
            .join(exercises, attempts.c.exercise_id == exercises.c.id)
            .select().where(topics.c.kid_id == kid),
        )
        assert {(row.mission_id, row.review_date) for row in rows} == {
            (mission.mission_id, mission.practice_date) for mission in daily
        }
