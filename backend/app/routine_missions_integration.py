"""Exercise the daily and day-off runtime on a real API and PostgreSQL."""

from datetime import UTC, datetime, timedelta
from secrets import token_hex
from uuid import UUID

from fastapi.testclient import TestClient
from pytest import MonkeyPatch
from sqlalchemy import Engine, column, select, table

from app.api import create_app
from app.family_data_integration import ERASE, EXPORT
from app.first_mission_routes import MissionSummary, Practice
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
    _finish,
    _key,
    _prompt,
    _start,
)
from app.services.first_mission import Selection
from app.services.parent_auth import provision_local_parent
from app.test_api import bearer, login

_MISSIONS = table("missions", column("id"), column("kid_id"), schema="public")
_REVIEWS = table("mission_topic_reviews", column("kid_id"), schema="public")
_PROGRESS = table("progress", column("mission_id"), schema="public")


def _view(tablet: TestClient) -> Practice:
    return Practice.model_validate(tablet.get(PRACTICE).json())


def _allocate(tablet: TestClient, choice: Selection, day: str, expected: int, key: dict[str, str]) -> MissionSummary | None:
    response = tablet.post(MISSIONS, headers={**GUARD, **key}, json={"mission_type": choice, "practice_date": day})
    assert response.status_code == expected, response.text
    if expected == 409:
        assert response.json() == {"code": "mission_type_unavailable"}
        return None
    return MissionSummary.model_validate(response.json())


def _off_day(tablet: TestClient, parent: TestClient, owner: dict[str, str], routine: str, pin: str) -> MissionSummary:
    saturday = _view(tablet)
    assert saturday.practice_date.isoformat() == "2026-07-04" and saturday.estimated_minutes == 5
    assert saturday.available_mission_types == ("voluntary",) and saturday.mission is None
    _allocate(tablet, "daily", "2026-07-04", 409, _key())
    _allocate(tablet, "voluntary", "2026-07-03", 409, _key())
    key = _key()
    optional = _allocate(tablet, "voluntary", "2026-07-04", 201, key)
    assert optional is not None and optional.sequence == 1 and _prompt(tablet, optional).remaining == 6
    one = _prompt(tablet, optional)
    assert _answer(tablet, optional, one, _key()).status_code == 201
    two = _prompt(tablet, optional)
    assert _answer(tablet, optional, two, _key(), wrong=True).status_code == 201
    assert tablet.post(f"{MISSIONS}/{optional.mission_id}/exercises/{two.exercise_id}/help", headers={**GUARD, **_key()},
                       json={"kind": "hint"}).status_code == 200
    assert parent.put(routine, headers=owner, json={"weekdays": [1, 6], "minutes": 15}).status_code == 200
    assert _unlock(tablet, pin) == 200
    resume = _view(tablet)
    assert resume.mission == optional and resume.remaining_exercises == 5 and resume.estimated_minutes == 5
    saved = _prompt(tablet, optional)
    assert (saved.exercise_id, saved.phase, saved.assistance) == (two.exercise_id, 2, "hint")
    assert _allocate(tablet, "voluntary", "2026-07-04", 200, key) == optional
    response, _ = _finish(tablet, optional, count=5)
    assert response.progress.reward is not None and response.progress.reward.amount == 6
    finished = _view(tablet)
    assert finished.available_mission_types == ("extra",) and not finished.daily_completed
    _allocate(tablet, "daily", "2026-07-04", 409, _key())
    extra = _start(tablet, _key(), 201, "extra", after=optional.mission_id)
    assert extra.sequence == 2 and _prompt(tablet, extra).remaining == 12
    response, _ = _finish(tablet, extra)
    assert response.progress.reward is not None and response.progress.reward.amount == 8
    stale = tablet.post(MISSIONS, headers={**GUARD, **_key()}, json={
        "mission_type": "extra", "after_mission_id": str(optional.mission_id),
    })
    assert stale.status_code == 409 and stale.json() == {"code": "mission_type_unavailable"}
    return optional


def _long_day(tablet: TestClient, lesson: MissionSummary) -> None:
    first = _prompt(tablet, lesson)
    assert first.remaining == 18
    assert _answer(tablet, lesson, first, _key()).status_code == 201
    second = _prompt(tablet, lesson)
    key = _key()
    path = f"{MISSIONS}/{lesson.mission_id}/exercises/{second.exercise_id}/defer"
    replaced = tablet.post(path, headers={**GUARD, **key}, json={})
    assert replaced.status_code == 200, replaced.text
    assert tablet.post(path, headers={**GUARD, **key}, json={}).json() == replaced.json()
    assert _prompt(tablet, lesson).exercise_id != second.exercise_id
    resumed = _view(tablet)
    assert resumed.mission is not None and resumed.remaining_exercises == 17 and resumed.estimated_minutes == 15
    ids = {exercise for block in resumed.mission.blocks for exercise in block.exercise_ids}
    assert len(ids) == 18 and first.exercise_id in ids and second.exercise_id not in ids


def verify_routine_missions(engine: Engine) -> None:
    url = engine.url.render_as_string(hide_password=False)
    email, other, password, pin = "routine-runtime@example.test", "routine-outsider@example.test", "synthetic-password", "2473"
    provision_local_parent(url, email, password)
    provision_local_parent(url, other, password)
    now = datetime(2026, 7, 3, 21, 59, tzinfo=UTC)
    with MonkeyPatch.context() as config:
        config.setenv("KNOWDOM_DATABASE_URL", url)
        config.setenv("KNOWDOM_PARENT_AUTH_KEY", token_hex(32))
        config.setenv("KNOWDOM_SYNTHETIC_ONBOARDING", "1")
        app = create_app(auth_clock=lambda: now)
        with TestClient(app) as parent, TestClient(app, base_url=COOKIE_ORIGIN) as tablet:
            owner, kid = _onboard(parent, email, password, pin)
            routine = f"/api/v1/kids/{kid}/practice-routine"
            assert parent.put(routine, headers=owner, json={"weekdays": [1, 5], "minutes": 5}).status_code == 200
            assert _pair(tablet, _code(parent, owner)) == 204 and _unlock(tablet, pin) == 200
            friday = _view(tablet)
            assert friday.practice_date.isoformat() == "2026-07-03" and friday.estimated_minutes == 5
            assert friday.available_mission_types == ("daily",)
            now += timedelta(minutes=2)
            voluntary = _off_day(tablet, parent, owner, routine, pin)
            result_path = f"/api/v1/documents/kids/{kid}/daily-result"
            assert parent.get(result_path, headers=owner).json() is None
            with engine.connect() as connection:
                assert not connection.scalar(select(select(_REVIEWS.c.kid_id).where(
                    _REVIEWS.c.kid_id == UUID(kid),
                ).exists()))
                assert not connection.scalar(select(select(_PROGRESS.c.mission_id).join(
                    _MISSIONS, _PROGRESS.c.mission_id == _MISSIONS.c.id,
                ).where(_MISSIONS.c.kid_id == UUID(kid)).exists()))
            with TestClient(app, base_url=COOKIE_ORIGIN) as outsider:
                other_owner, _ = _onboard(parent, other, password, "3691")
                assert _pair(outsider, _code(parent, other_owner)) == 204 and _unlock(outsider, "3691") == 200
                assert _view(outsider).available_mission_types == ("daily",)
                assert outsider.get(f"{MISSIONS}/{voluntary.mission_id}/progress").status_code == 404

            now += timedelta(days=2)
            assert _unlock(tablet, pin) == 200
            assert _view(tablet).available_mission_types == ("daily",)
            _allocate(tablet, "daily", "2026-07-03", 409, _key())
            monday = _allocate(tablet, "daily", "2026-07-06", 201, _key())
            assert monday is not None and monday.sequence == 1
            _long_day(tablet, monday)
            now += timedelta(minutes=16)
            owner = bearer(login(parent, email, password).access_token)
            assert parent.put(routine, headers=owner, json={"weekdays": [5], "minutes": 10}).status_code == 200
            assert _unlock(tablet, pin) == 200
            remaining = _view(tablet)
            assert remaining.remaining_exercises == 17 and remaining.estimated_minutes == 15
            committed, _ = _finish(tablet, monday, count=17)
            assert committed.progress.reward is not None and committed.progress.reward.amount == 15
            assert _view(tablet).daily_completed and _view(tablet).available_mission_types == ("extra",)
            result = parent.get(result_path, headers=owner).json()
            assert result["independent"] == 18 and result["mission_id"] == str(monday.mission_id)
            saved = parent.post(EXPORT, headers=owner, json={"password": password}).json()
            assert sorted((row["lesson_kind"], row["status"]) for row in saved["missions"]) == [
                ("daily", "completed"), ("extra", "completed"), ("voluntary", "completed"),
            ]
            assert parent.post(ERASE, headers=owner, json={"password": password}).status_code == 204
            with engine.connect() as connection:
                assert not connection.scalar(select(select(_MISSIONS.c.id).where(
                    _MISSIONS.c.kid_id == UUID(kid),
                ).exists()))
    print("PASS: #225 Berlin routine, frozen sizes and reward classes, pause recovery, isolation, export and erasure")
