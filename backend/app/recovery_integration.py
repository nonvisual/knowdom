"""Fourteen simulated Berlin dates against a real API and PostgreSQL."""

from datetime import datetime, timedelta
from secrets import token_hex
from typing import Literal
from uuid import UUID

from fastapi.testclient import TestClient
from pydantic import TypeAdapter
from pytest import MonkeyPatch
from sqlalchemy import Engine, MetaData, Table, func, select

from app.api import create_app
from app.core.curriculum import SkillId
from app.family_data_integration import ERASE
from app.first_mission_routes import MissionSummary, Practice
from app.kid_auth_integration import (
    COOKIE_ORIGIN,
    GUARD,
    _code,
    _onboard,
    _pair,
    _unlock,
)
from app.numeric_attempt_routes import NumericAttemptResponse, NumericPrompt
from app.repeat_practice_integration import (
    MISSIONS,
    PRACTICE,
    _answer,
    _duplicate_starts,
    _finish,
    _key,
    _prompt,
    _start,
)
from app.repositories.economy import BERLIN
from app.services.curriculum import SKILLS, skill_for
from app.services.curriculum_recovery import difficulty
from app.services.curriculum_skills import freshness_key
from app.services.parent_auth import provision_local_parent
from app.test_api import bearer, login
from app.worksheet_review_routes import PracticeSession

_history = TypeAdapter(list[PracticeSession])


def _reveal(tablet: TestClient, lesson: MissionSummary, prompt: NumericPrompt) -> tuple[NumericPrompt, dict[str, str], NumericAttemptResponse]:
    assert _answer(tablet, lesson, prompt, _key(), wrong=True).status_code == 201
    retry = _prompt(tablet, lesson)
    assert retry.phase == 2 and retry.exercise_id == prompt.exercise_id
    key = _key()
    response = _answer(tablet, lesson, retry, key, wrong=True)
    assert response.status_code == 201, response.text
    result = NumericAttemptResponse.model_validate_json(response.content)
    assert result.reveal_answer is not None
    return retry, key, result


def _hard_multiplication(tablet: TestClient, lesson: MissionSummary) -> NumericPrompt:
    prompt = _prompt(tablet, lesson)
    while skill_for(prompt.parameters) != "multiplication" or difficulty(prompt.parameters)[0] <= 10:
        assert prompt.remaining > 2
        assert _answer(tablet, lesson, prompt, _key()).status_code == 201
        prompt = _prompt(tablet, lesson)
    return prompt


def _ids(lesson: MissionSummary) -> set[UUID]:
    return {exercise for block in lesson.blocks for exercise in block.exercise_ids}


def _guide(
    tablet: TestClient, lesson: MissionSummary, stuck: NumericPrompt, *, fail: bool = False, defer: bool = False,
) -> NumericPrompt:
    # Treat a committed result as lost, unlock again, and obtain the already saved work from both reads and replays.
    retry, key, committed = _reveal(tablet, lesson, stuck)
    assert _unlock(tablet, "2473") == 200
    progress = committed.progress
    guided = _prompt(tablet, lesson)
    assert guided == progress.prompt
    assert guided.remaining == stuck.remaining - 1 and guided.recovery_stage == "guided"
    assert guided.assistance == "hint" and guided.guidance is not None and len(guided.guidance.facts) == 1
    assert skill_for(guided.parameters) == "multiplication"
    assert difficulty(guided.parameters) < difficulty(stuck.parameters)
    assert guided.exercise_id not in _ids(lesson)
    home = Practice.model_validate_json(tablet.get(PRACTICE).content)
    assert home.mission is not None
    assert stuck.exercise_id in _ids(home.mission) and guided.exercise_id in _ids(home.mission)
    assert len(_ids(home.mission)) == len(_ids(lesson))
    for replay_key in (key, _key()):
        replay = _answer(tablet, lesson, retry, replay_key, wrong=True)
        assert replay.status_code == 200 and NumericAttemptResponse.model_validate_json(replay.content) == committed
    if defer:
        path = f"{MISSIONS}/{lesson.mission_id}/exercises/{guided.exercise_id}/defer"
        headers = {**GUARD, **_key()}
        pause = tablet.post(path, headers=headers)
        assert pause.status_code == 200
        assert tablet.post(path, headers=headers).json() == pause.json()
    elif fail:
        _reveal(tablet, lesson, guided)
    else:
        assert _answer(tablet, lesson, guided, _key()).status_code == 201
    return guided


def _parent_history(parent: TestClient, owner: dict[str, str], kid: str, lesson: MissionSummary) -> PracticeSession:
    rows = parent.get("/api/v1/documents/practice-history", headers=owner, params={"kid_id": kid})
    assert rows.status_code == 200, f"Parent history on {lesson.practice_date}: HTTP {rows.status_code}"
    result, = (row for row in _history.validate_json(rows.content) if row.mission_id == lesson.mission_id)
    return result


def _complete(tablet: TestClient, lesson: MissionSummary, amount: int) -> None:
    saved, _ = _finish(tablet, lesson, count=_prompt(tablet, lesson).remaining)
    assert saved.progress.reward is not None and saved.progress.reward.amount == amount


def _one_slot(tablet: TestClient, lesson: MissionSummary, reward: int) -> tuple[int, int, int]:
    while (stuck := _prompt(tablet, lesson)).remaining > 2:
        assert _answer(tablet, lesson, stuck, _key()).status_code == 201
    _, _, revealed = _reveal(tablet, lesson, stuck)
    last = _prompt(tablet, lesson)
    assert last == revealed.progress.prompt and last.remaining == 1
    assert last.exercise_id not in _ids(lesson) and last.recovery_stage in ("guided", "familiar")
    _complete(tablet, lesson, reward)
    assisted = int(last.assistance is not None)
    return len(_ids(lesson)) - 1 - assisted, assisted, 1


def _recovery_day(tablet: TestClient, lesson: MissionSummary, i: int) -> tuple[int, int, int]:
    if i == 0:
        while (last := _prompt(tablet, lesson)).remaining > 1:
            assert _answer(tablet, lesson, last, _key()).status_code == 201
        _, _, final = _reveal(tablet, lesson, last)
        assert final.progress.status == "completed" and final.progress.prompt is None
        assert final.progress.reward is not None and final.progress.reward.amount == 10
        return 5, 0, 1

    stuck = _hard_multiplication(tablet, lesson)
    guided = _guide(tablet, lesson, stuck, fail=i == 2, defer=i == 5)
    upcoming = _prompt(tablet, lesson)
    assert upcoming.guidance is None and upcoming.assistance is None
    if i == 1:
        assert upcoming.recovery_stage == "fresh" and upcoming.remaining == guided.remaining - 1
        assert skill_for(upcoming.parameters) == skill_for(stuck.parameters)
        assert len({freshness_key(p.parameters) for p in (stuck, guided, upcoming)}) == 3
    else:
        assert upcoming.recovery_stage == "familiar" and skill_for(upcoming.parameters) != "multiplication"
        if i == 2:
            _reveal(tablet, lesson, upcoming)
            assert _prompt(tablet, lesson).recovery_stage == "familiar"  # No second guide.
    _complete(tablet, lesson, 13 if i == 5 else 10)
    size = len(_ids(lesson))
    return (size - 2, 1, 1) if i == 1 else (size - 3, 0, 3) if i == 2 else (size - 1, 0, 1)


def _assert_history(
    parent: TestClient, owner: dict[str, str], kid: str, lesson: MissionSummary, totals: tuple[int, int, int], *, daily: bool,
) -> set[SkillId | None]:
    history = _parent_history(parent, owner, kid, lesson)
    assert history.status == "completed" and len(history.exercises) == sum(totals)
    assert len({freshness_key(e.parameters) for e in history.exercises}) == sum(totals)
    assert (sum(e.outcome == "first" and e.assistance is None for e in history.exercises),
            sum(e.outcome == "first" and e.assistance is not None for e in history.exercises),
            sum(e.outcome == "revealed" for e in history.exercises)) == totals
    if daily:
        result = parent.get(f"/api/v1/documents/kids/{kid}/daily-result", headers=owner).json()
        assert result["mission_id"] == str(lesson.mission_id)
        assert (result["independent"], result["assisted"], result["revealed"]) == totals
    return {skill_for(e.parameters) for e in history.exercises}


def _verify_saved_days(engine: Engine, kid: str, completed: set[UUID], rolled: MissionSummary) -> None:
    with engine.connect() as connection:
        meta = MetaData()
        missions, ledger, exercises = (
            Table(name, meta, schema="public", autoload_with=connection)
            for name in ("missions", "economy_entry", "mission_exercises")
        )
        m, reward, e = missions.c, ledger.c, exercises.c
        rows = connection.execute(
            select(m.id, m.lesson_kind, m.status, func.count(reward.id).label("grants"), m.practice_date)
            .select_from(missions.outerjoin(ledger, (reward.cause_id == m.id) & (reward.cause_type == "mission_complete")))
            .where(m.kid_id == UUID(kid)).group_by(m.id),
        ).all()
        assert {r.id for r in rows if r.status == "completed"} == completed
        assert {r.lesson_kind for r in rows} == {"daily", "extra", "voluntary"}
        assert {r.id for r in rows if r.status == "expired"} == {rolled.mission_id}
        assert all(r.grants == int(r.status == "completed") for r in rows)
        assert all(r.practice_date.day != 23 for r in rows)
        assert not connection.execute(
            select(e.id).select_from(exercises.join(missions)).where(
                m.kid_id == UUID(kid), e.template_version.like("llm.%") | e.source_receipt_id.is_not(None),
            ),
        ).first()


def verify_recovery_fortnight(engine: Engine) -> None:
    url = engine.url.render_as_string(hide_password=False)
    email, password, pin = "guided-recovery@example.test", "synthetic-password", "2473"
    provision_local_parent(url, email, password)
    start = now = datetime(2026, 10, 19, 12, tzinfo=BERLIN)
    with MonkeyPatch.context() as config:
        config.setenv("KNOWDOM_DATABASE_URL", url)
        config.setenv("KNOWDOM_PARENT_AUTH_KEY", token_hex(32))
        config.setenv("KNOWDOM_SYNTHETIC_ONBOARDING", "1")
        config.setenv("KNOWDOM_AI_TEACHER", "0")
        app = create_app(auth_clock=lambda: now)
        with TestClient(app) as parent, TestClient(app, base_url=COOKIE_ORIGIN) as tablet:
            owner, kid = _onboard(parent, email, password, pin)
            assert _pair(tablet, _code(parent, owner)) == 204
            completed: set[UUID] = set()
            skills: set[SkillId | None] = set()
            rolled: MissionSummary | None = None
            rollover_replay: tuple[NumericPrompt, dict[str, str], NumericAttemptResponse] | None = None
            for i in range(14):
                now = start + timedelta(days=i)
                if i == 12:
                    now = now.replace(hour=23, minute=59)
                if i == 13:
                    now = now.replace(hour=0, minute=1)
                owner = bearer(login(parent, email, password).access_token)
                assert _unlock(tablet, pin) == 200
                size = 6 * (i % 3 + 1)
                routine = f"/api/v1/kids/{kid}/practice-routine"
                days = [d for d in range(1, 8) if i != 3 or d != now.isoweekday()]
                assert parent.put(routine, headers=owner, json={"weekdays": days, "minutes": size * 5 // 6}).status_code == 200
                home = Practice.model_validate_json(tablet.get(PRACTICE).content)
                assert home.practice_date == now.date() and home.mission is None
                if i == 4:
                    assert not home.daily_completed
                    continue
                if i == 13:
                    assert rolled is not None and rollover_replay is not None
                    old_prompt, old_key, old_result = rollover_replay
                    replay = _answer(tablet, rolled, old_prompt, old_key, wrong=True)
                    assert replay.status_code == 200 and replay.json()["progress"]["status"] == "expired"
                    assert replay.json()["attempt_id"] == str(old_result.attempt_id)
                    assert replay.json()["progress"]["reward"] is None
                    pending = old_result.progress.prompt
                    assert pending is not None
                    assert _answer(tablet, rolled, pending, _key()).json() == {"code": "mission_closed"}
                choice: Literal["voluntary", "daily"] = "voluntary" if i == 3 else "daily"
                assert home.available_mission_types == (choice,)
                lesson, _ = _duplicate_starts(tablet, choice)
                assert lesson.practice_date == now.date() and _prompt(tablet, lesson).remaining == size
                if i == 12:
                    rolled = lesson
                    rollover_replay = _reveal(tablet, lesson, _prompt(tablet, lesson))
                    continue
                if i in (0, 1, 2, 5):
                    totals = _recovery_day(tablet, lesson, i)
                elif choice == "voluntary":
                    totals = _one_slot(tablet, lesson, 5)
                else:
                    # The first perfect main for each of the three lengths improves on its missed predecessor.
                    _complete(tablet, lesson, 13 if i in (6, 7, 8) else 12)
                    totals = (size, 0, 0)
                skills.update(_assert_history(parent, owner, kid, lesson, totals, daily=choice == "daily"))
                completed.add(lesson.mission_id)
                if choice == "voluntary":
                    extra = _start(tablet, _key(), 201, "extra", after=lesson.mission_id)
                    extra_totals = _one_slot(tablet, extra, 3)
                    skills.update(_assert_history(parent, owner, kid, extra, extra_totals, daily=False))
                    completed.add(extra.mission_id)
            assert skills == set(SKILLS)
            assert rolled is not None and len(completed) == 13
            _verify_saved_days(engine, kid, completed, rolled)
            # Later fixtures roll this shared database back to before long
            # and voluntary rounds existed. Do not leave this family's data behind.
            assert parent.post(ERASE, headers=owner, json={"password": password}).status_code == 204
    print("PASS: #248 two weeks on PostgreSQL, all skills and lengths, recovery, paused topic, replay and Berlin rollover")
