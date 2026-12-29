"""Replay the optional-round journey with a synthetic tablet on real Postgres."""

from datetime import UTC, datetime, timedelta
from secrets import token_hex
from uuid import UUID

from fastapi.testclient import TestClient
from pytest import MonkeyPatch
from sqlalchemy import Engine, MetaData, Table, Text, cast, select

from app.api import create_app
from app.family_data_integration import ERASE
from app.kid_auth_integration import (
    COOKIE_ORIGIN,
    GUARD,
    _code,
    _onboard,
    _pair,
    _unlock,
)
from app.repeat_practice_integration import (
    MISSIONS,
    PRACTICE,
    _answer,
    _duplicate_starts,
    _finish,
    _key,
    _prompt,
    _start,
    _start_body,
)
from app.routine_missions_integration import verify_routine_missions
from app.services.exercise_contracts import read_draft
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.generation.comparison import ComparisonDraft
from app.services.parent_auth import provision_local_parent


def _unavailable(tablet: TestClient, after: UUID | None) -> None:
    response = tablet.post(MISSIONS, headers={**GUARD, **_key()}, json=_start_body("extra", after))
    assert response.status_code == 409 and response.json() == {"code": "mission_type_unavailable"}


def _families(engine: Engine, mission: UUID) -> set[tuple[str, tuple[int, ...]]]:
    with engine.connect() as connection:
        exercises = Table("mission_exercises", MetaData(), autoload_with=connection, schema="public")
        query = select(cast(exercises.c.parameters, Text)).where(exercises.c.mission_id == mission)
        families: set[tuple[str, tuple[int, ...]]] = set()
        for raw in connection.scalars(query):
            draft = read_draft(raw)
            if isinstance(draft, ArithmeticDraft) and draft.operation in ("multiplication", "division"):
                left, right = draft.operands
                if draft.operation == "division":
                    left //= right
                families.add(("fact_family", tuple(sorted((left, right)))))
            elif isinstance(draft, ComparisonDraft):
                families.add(("comparison", tuple(sorted((draft.left, draft.right)))))
            elif isinstance(draft, ArithmeticDraft):
                families.add(draft.identity)
            else:
                families.add(("neighbours", (draft.step, draft.target)))
        return families


def verify_optional_rounds(engine: Engine) -> None:
    url = engine.url.render_as_string(hide_password=False)
    email, password, pin = "optional@example.test", "synthetic-password", "2473"
    provision_local_parent(url, email, password)
    now = datetime(2026, 7, 1, 21, 59, tzinfo=UTC)
    with MonkeyPatch.context() as config:
        config.setenv("KNOWDOM_DATABASE_URL", url)
        config.setenv("KNOWDOM_PARENT_AUTH_KEY", token_hex(32))
        config.setenv("KNOWDOM_SYNTHETIC_ONBOARDING", "1")
        app = create_app(auth_clock=lambda: now)
        with TestClient(app) as parent, TestClient(app, base_url=COOKIE_ORIGIN) as tablet:
            owner, kid = _onboard(parent, email, password, pin)
            assert _pair(tablet, _code(parent, owner)) == 204
            assert _unlock(tablet, pin) == 200
            _unavailable(tablet, None)
            daily = _start(tablet, _key(), 201, "daily")
            _unavailable(tablet, daily.mission_id)
            saved, _ = _finish(tablet, daily)
            assert saved.progress.reward is not None and saved.progress.reward.amount == 15
            result_path = f"/api/v1/documents/kids/{kid}/daily-result"
            original = parent.get(result_path, headers=owner).json()
            assert original["mission_id"] == str(daily.mission_id) and original["independent"] == 12
            assert tablet.get(PRACTICE).json()["daily_completed"]
            assert tablet.get(PRACTICE).json()["available_mission_types"] == ["extra"]
            _unavailable(tablet, None)

            extra, keys = _duplicate_starts(tablet, "extra", after=daily.mission_id)
            assert extra.source_receipt_id is None and extra.sequence == daily.sequence + 1
            assert _start(tablet, _key(), 200, "daily").mission_id == daily.mission_id
            view = tablet.get(PRACTICE).json()
            assert view["daily_completed"] and view["status"] == "started" and not view["available_mission_types"]
            assert view["mission"]["mission_id"] == str(extra.mission_id)
            prompt = _prompt(tablet, extra)
            assert prompt.remaining == 12
            assert _answer(tablet, extra, prompt, _key(), wrong=True).status_code == 201
            retry = _prompt(tablet, extra)
            assert retry.phase == 2 and retry.exercise_id == prompt.exercise_id
            with TestClient(create_app(auth_clock=lambda: now), base_url=COOKIE_ORIGIN,
                            cookies=tablet.cookies) as reloaded:
                hint = reloaded.post(f"{MISSIONS}/{extra.mission_id}/exercises/{retry.exercise_id}/help",
                                     headers={**GUARD, **_key()}, json={"kind": "hint"})
                assert hint.status_code == 200
                assert _prompt(reloaded, extra).assistance == "hint"
                for remaining in range(12, 0, -1):
                    prompt = _prompt(reloaded, extra)
                    assert prompt.remaining == remaining
                    key = _key()
                    finalized = _answer(reloaded, extra, prompt, key)
                    assert finalized.status_code == 201
                assert _answer(reloaded, extra, prompt, key).json() == finalized.json()
                assert finalized.json()["progress"]["reward"]["amount"] == 6
            _unavailable(tablet, daily.mission_id)
            for key in keys:
                replay = _start(tablet, key, 200, "extra", after=daily.mission_id)
                assert replay.mission_id == extra.mission_id and replay.status == "completed"
            assert len(current := _families(engine, extra.mission_id)) == 12
            seen = _families(engine, daily.mission_id)
            assert not seen & current
            latest = extra
            for coins in (8, 8, 3, 0):
                next_round = _start(tablet, _key(), 201, "extra", after=latest.mission_id)
                actual = _families(engine, next_round.mission_id)
                assert len(actual) == 12 and not current & actual
                assert not seen & actual
                seen |= current
                current = actual
                latest = next_round
                finished, _ = _finish(tablet, latest)
                assert finished.progress.reward is not None and finished.progress.reward.amount == coins
            assert tablet.get("/api/v1/kid/treasury").json() == {"balance": 140}
            assert parent.get(result_path, headers=owner).json() == original
            history = parent.get(f"/api/v1/documents/practice-history?kid_id={kid}", headers=owner).json()
            assert [(row["mission_id"], row["coins"]) for row in history[-2:]] == [
                (str(extra.mission_id), 6), (str(daily.mission_id), 15),
            ]
            _verify_no_extra_schedule(engine, UUID(kid), daily.mission_id)

            key = _key()
            abandoned = _start(tablet, key, 201, "extra", after=latest.mission_id)
            prompt = _prompt(tablet, abandoned)
            now += timedelta(minutes=2)
            assert _answer(tablet, abandoned, prompt, _key()).json() == {"code": "mission_closed"}
            assert _start(tablet, key, 200, "extra", after=latest.mission_id).status == "expired"
            assert tablet.get(PRACTICE).json() == {
                "status": "ready", "mission": None, "daily_completed": False, "available_mission_types": ["daily"],
                "practice_date": "2026-07-02", "estimated_minutes": 10, "remaining_exercises": None,
            }
            _unavailable(tablet, latest.mission_id)
            tomorrow = _start(tablet, _key(), 201, "daily")
            assert tomorrow.sequence == 1 and tomorrow.practice_date == daily.practice_date + timedelta(days=1)
            _finish(tablet, tomorrow)
            _unavailable(tablet, latest.mission_id)
            assert tablet.get("/api/v1/kid/treasury").json() == {"balance": 155}
            assert parent.post(ERASE, headers=owner, json={"password": password}).status_code == 204
    verify_routine_missions(engine)


def _verify_no_extra_schedule(engine: Engine, kid: UUID, daily: UUID) -> None:
    with engine.connect() as connection:
        meta = MetaData()
        topics, attempts, exercises, missions, progress = (
            Table(name, meta, autoload_with=connection, schema="public")
            for name in ("mission_topic_reviews", "mission_attempts", "mission_exercises", "missions", "progress")
        )
        reviews = connection.scalars(
            select(exercises.c.mission_id).select_from(topics.join(attempts).join(exercises))
            .where(topics.c.kid_id == kid).distinct(),
        ).all()
        queued = connection.scalars(
            select(progress.c.mission_id).select_from(progress.join(missions)).where(missions.c.kid_id == kid).distinct(),
        ).all()
    assert reviews == queued == [daily]
