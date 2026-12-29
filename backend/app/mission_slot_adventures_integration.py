"""Shared two-slot proof helpers and the tutor-selected adventure journey."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import Engine, MetaData, Table

from app.core.lesson_policy import SIDE_HISTORY_DAYS, topic_returns_on
from app.first_mission_routes import MissionSummary, PracticeHome
from app.kid_auth_integration import GUARD, _code, _pair, _unlock
from app.repeat_practice_integration import (
    MISSIONS,
    PRACTICE,
    _answer,
    _drafts,
    _finish,
    _key,
    _prompt,
)
from app.repositories import topic_pause
from app.services.curriculum import skill_for
from app.test_api import bearer, login
from app.topic_pause_integration import _family

HOME = f"{PRACTICE}/home"
MAIN = f"{MISSIONS}/main"
SIDE = f"{MISSIONS}/side"
PASSWORD = "synthetic-password"
PIN = "2473"


def _home(tablet: TestClient) -> PracticeHome:
    response = tablet.get(HOME)
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store", response.text
    return PracticeHome.model_validate_json(response.content)


def _side_body(home: PracticeHome, **selection: str | int) -> dict[str, object]:
    latest = home.side.latest_mission_id
    return {"practice_date": home.practice_date.isoformat(), "latest_side_mission_id": str(latest) if latest else None,
            "selection": selection or {"mode": "mixed"}}


def _post(tablet: TestClient, path: str, body: dict[str, object], key: dict[str, str] | None = None) -> Response:
    return tablet.post(path, headers={**GUARD, **(key or _key())}, json=body)


def _summary(response: Response, status: int = 201) -> MissionSummary:
    assert response.status_code == status, response.text
    return MissionSummary.model_validate_json(response.content)


def _main(tablet: TestClient, home: PracticeHome, status: int = 201) -> MissionSummary:
    return _summary(_post(tablet, MAIN, {"practice_date": home.practice_date.isoformat()}), status)


def _unavailable(result: Response) -> None:
    assert result.status_code == 409 and result.json() == {"code": "mission_type_unavailable"}, result.text


def _reward(
    tablet: TestClient, mission: MissionSummary, amount: int, count: int,
    bonus: str = "none", bonus_amount: int = 0,
) -> None:
    committed, _ = _finish(tablet, mission, count=count)
    reward = committed.progress.reward
    assert reward is not None
    assert (reward.amount, reward.bonus, reward.bonus_amount) == (amount, bonus, bonus_amount)
    restored = tablet.get(f"{MISSIONS}/{mission.mission_id}/progress")
    assert restored.status_code == 200 and restored.json()["reward"] == reward.model_dump()


def _exercise(mission: MissionSummary, exercise: UUID, action: str) -> str:
    return f"{MISSIONS}/{mission.mission_id}/exercises/{exercise}/{action}"


def _next_answer(tablet: TestClient, main: MissionSummary, *, wrong: bool = False) -> dict[str, str]:
    answer = _answer(tablet, main, _prompt(tablet, main), _key(), wrong=wrong)
    assert answer.status_code == 201, answer.text
    result: dict[str, str] = answer.json()
    return result


def _report(tablet: TestClient, main: MissionSummary, answer: dict[str, str]) -> None:
    report = _post(tablet, f"{MISSIONS}/{main.mission_id}/attempts/{answer['attempt_id']}/dispute", {"reason": "answer"})
    assert report.status_code == 201, report.text


def _check_evidence(tablet: TestClient, main: MissionSummary) -> None:
    first = _prompt(tablet, main)
    assert _post(tablet, _exercise(main, first.exercise_id, "help"), {"kind": "hint"}).status_code == 200
    assert _home(tablet).side.generated_modes == ("mixed",)
    helped = _next_answer(tablet, main)
    retry_available = _home(tablet)
    assert retry_available.side.generated_modes == ("mixed", "retry")
    _report(tablet, main, helped)
    assert _home(tablet).side.generated_modes == ("mixed",)
    _unavailable(_post(tablet, SIDE, _side_body(retry_available, mode="retry")))
    _next_answer(tablet, main, wrong=True)
    assert _home(tablet).side.generated_modes == ("mixed",)
    _next_answer(tablet, main)
    assert _home(tablet).side.generated_modes == ("mixed", "retry")
    better = _next_answer(tablet, main)
    before_dispute = _home(tablet)
    assert before_dispute.side.generated_modes == ("mixed", "familiar", "retry")
    _report(tablet, main, better)
    assert _home(tablet).side.generated_modes == ("mixed", "retry")
    _unavailable(_post(tablet, SIDE, _side_body(before_dispute, mode="familiar")))


def _check_legacy_replay(tablet: TestClient, engine: Engine, home: PracticeHome) -> MissionSummary:
    key = _key()
    body = _side_body(home, mode="familiar")
    mission = _summary(_post(tablet, SIDE, body, key))
    saved = _home(tablet).side
    assert saved.mode == "topic" and saved.skill is not None
    # Historical storage fixture: the same verified single-skill rows and the exact pre-#268 binding format.
    legacy = _side_body(home, mode="topic", skill=saved.skill)
    binding = f"side:{home.practice_date}:{home.side.latest_mission_id}:topic:5:{saved.skill}"
    with engine.begin() as connection:
        requests = Table("mission_start_requests", MetaData(), autoload_with=connection, schema="public")
        connection.execute(requests.update().where(requests.c.mission_id == mission.mission_id).values(binding=binding))
    assert _home(tablet).side.mission == mission
    assert _summary(_post(tablet, SIDE, legacy, key), 200) == mission
    _unavailable(_post(tablet, SIDE, legacy))
    assert _prompt(tablet, mission).remaining == 6
    _reward(tablet, mission, 5, 6)
    _unavailable(_post(tablet, SIDE, _side_body(_home(tablet), mode="topic", skill=saved.skill)))
    return mission


def verify_tutor_evidence(engine: Engine) -> None:
    with _family(engine, "tutor-adventures", datetime(2026, 7, 1, 13, tzinfo=UTC)) as family:
        tablet = family.tablet
        routine = f"/api/v1/kids/{family.kid}/practice-routine"
        assert family.parent.put(routine, headers=family.owner, json={"weekdays": [3], "minutes": 10}).status_code == 200
        main = _main(tablet, _home(tablet))
        _check_evidence(tablet, main)
        prompt = _prompt(tablet, main)
        skill = skill_for(prompt.parameters)
        assert skill is not None
        independent = _next_answer(tablet, main)
        available, key = _home(tablet), _key()
        body = _side_body(available, mode="familiar", minutes=10)
        for override in ({"skill": skill}, {"difficulty": "hard"}):
            forged = _post(tablet, SIDE, _side_body(available, mode="familiar", **override), key)
            assert forged.status_code == 422  # A familiar request accepts neither topic nor difficulty.
        with engine.begin() as connection:
            # Persist the same pause record the defer endpoint writes. Use the actual skill/evidence to
            # isolate the pause predicate without also changing the side predecessor or losing evidence.
            topic_pause.record(connection, UUID(family.kid), uuid4(), skill, prompt.exercise_id,
                               family.now, topic_returns_on(available.practice_date))
        assert _home(tablet).side.generated_modes == ("mixed", "retry")
        _unavailable(_post(tablet, SIDE, body, key))
        with engine.begin() as connection:
            topic_pause.clear(connection, UUID(family.kid), (skill,))
        side = _summary(_post(tablet, SIDE, body, key))
        assert _home(tablet).main.mission == main and _home(tablet).side.skill == skill
        assert {skill_for(draft) for draft in _drafts(engine, side)} == {skill}
        _report(tablet, main, independent)
        assert "familiar" not in _home(tablet).side.generated_modes
        assert _summary(_post(tablet, SIDE, body, key), 200) == side
        changed = _post(tablet, SIDE, _side_body(available, mode="familiar", minutes=5), key)
        assert changed.status_code == 409 and changed.json() == {"code": "idempotency_conflict"}
        _reward(tablet, side, 5, 12)
        origin = family.now
        family.advance(origin + timedelta(days=1))
        rest_day = _home(tablet)
        assert rest_day.main.status == "day_off" and "familiar" in rest_day.side.generated_modes
        legacy = _check_legacy_replay(tablet, engine, rest_day)
        history = family.parent.get(f"/api/v1/documents/practice-history?kid_id={family.kid}", headers=family.owner)
        assert history.status_code == 200, history.text
        saved = {row["mission_id"]: row for row in history.json()}
        for mission, length in ((side, 10), (legacy, 5)):
            row = saved[str(mission.mission_id)]
            assert (row["status"], row["side_mode"], row["side_minutes"], row["side_skill"]) == (
                "completed", "topic", length, skill,
            )
        family.now = origin + timedelta(days=SIDE_HISTORY_DAYS + 1)
        family.owner = bearer(login(family.parent, family.email, PASSWORD).access_token)
        assert _pair(tablet, _code(family.parent, family.owner)) == 204 and _unlock(tablet, PIN) == 200
        assert "familiar" in _home(tablet).side.generated_modes  # Inclusive cutoff for day-two answers.
        family.advance(origin + timedelta(days=SIDE_HISTORY_DAYS + 2))
        stale = _home(tablet)
        assert stale.side.generated_modes == ("mixed",)
        _unavailable(_post(tablet, SIDE, _side_body(stale, mode="familiar")))
        assert _summary(_post(tablet, SIDE, body, key), 200).status == "completed"
        family.erase()
    print("PASS: #268 real Postgres evidence, stale choices, replay, day off, legacy provenance and expiry")
