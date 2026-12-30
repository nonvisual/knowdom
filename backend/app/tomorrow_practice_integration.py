"""Use the real API and Postgres to compare synthetic next-day lessons."""

from contextlib import ExitStack
from datetime import UTC, datetime, timedelta
from itertools import count
from secrets import token_hex
from uuid import UUID

from fastapi.testclient import TestClient
from pytest import MonkeyPatch
from sqlalchemy import Engine, MetaData, Table, select

from app.api import create_app
from app.core.lesson_policy import DELAYED_CHECK_DAYS
from app.family_data_integration import ERASE
from app.first_mission_routes import MissionSummary
from app.kid_auth_integration import (
    COOKIE_ORIGIN,
    GUARD,
    _code,
    _onboard,
    _pair,
    _unlock,
)
from app.numeric_attempt_routes import NumericPrompt
from app.repeat_practice_integration import (
    MISSIONS,
    PRACTICE,
    _answer,
    _drafts,
    _finish,
    _key,
    _prompt,
    _start,
)
from app.repositories.first_mission import (
    curriculum_encounters,
    recent_curriculum_outcomes,
)
from app.repositories.numeric_attempts import HelpKind
from app.services.curriculum import curriculum_exercises
from app.services.curriculum_skills import difficulty_band, freshness_key
from app.services.exercise_contracts import ExerciseDraft
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.parent_auth import provision_local_parent
from app.test_api import bearer, login
from app.topic_pause_integration import ARITHMETIC_MODES, _arithmetic_modes


def _help(tablet: TestClient, mission: MissionSummary, prompt: NumericPrompt, kind: HelpKind) -> None:
    response = tablet.post(f"{MISSIONS}/{mission.mission_id}/exercises/{prompt.exercise_id}/help",
                           headers={**GUARD, **_key()}, json={"kind": kind})
    assert response.status_code == 200 and _prompt(tablet, mission).assistance == kind


def _previous(*latest_first: tuple[ExerciseDraft, ...]) -> tuple[str, ...]:
    return tuple(draft.model_dump_json() for lesson in latest_first for draft in reversed(lesson))


def _division_tables(lesson: tuple[ExerciseDraft, ...]) -> dict[int, int]:
    opening = lesson[0]
    assert len(lesson) == 12 and isinstance(opening, ArithmeticDraft)
    assert opening.operation == "multiplication" and max(opening.operands) <= 10
    split = {index: draft.operands[1] for index, draft in enumerate(lesson)
             if isinstance(draft, ArithmeticDraft) and draft.operation == "division"
             and draft.operands[0] // draft.operands[1] > 10}
    assert len(split) == 3
    return split


def _first_day(tablet: TestClient, initial: MissionSummary, helped: int) -> str:
    report_path = None
    for slot in range(12):
        prompt = _prompt(tablet, initial)
        assert prompt.remaining == 12 - slot and prompt.phase == 1
        if slot == helped:
            _help(tablet, initial, prompt, "hint")
        response = _answer(tablet, initial, prompt, _key())
        assert response.status_code == 201 and response.json()["verdict"] == "correct"
        if slot == helped:
            report_path = f"{MISSIONS}/{initial.mission_id}/attempts/{response.json()['attempt_id']}/dispute"
        if slot == 11:
            assert response.json()["progress"]["reward"]["amount"] == 12
    assert report_path is not None
    return report_path


def verify_tomorrow_practice(engine: Engine) -> None:
    """Same score, different help; pre-start reports matter, post-start reports don't rewrite."""
    url = engine.url.render_as_string(hide_password=False)
    password, pin = "synthetic-password", "2473"
    now = datetime(2026, 7, 1, 21, 59, tzinfo=UTC)
    with MonkeyPatch.context() as config, ExitStack() as stack:
        config.setenv("KNOWDOM_DATABASE_URL", url)
        config.setenv("KNOWDOM_PARENT_AUTH_KEY", token_hex(32))
        config.setenv("KNOWDOM_SYNTHETIC_ONBOARDING", "1")
        _arithmetic_modes(config)
        # Optional-round seeds include the kid ID. Keep the synthetic facts stable.
        ids = count(219_000)
        config.setattr("app.repositories.onboarding.uuid4", lambda: UUID(int=next(ids)))
        app = create_app(auth_clock=lambda: now)
        parent = stack.enter_context(TestClient(app))
        tablets = tuple(stack.enter_context(TestClient(app, base_url=COOKIE_ORIGIN)) for _ in range(3))
        emails = tuple(f"tomorrow-{i}@example.test" for i in range(len(tablets)))
        keys = tuple(_key() for _ in tablets)
        original, reports, scopes = [], [], []
        bands: dict[int, int] = {}
        for i, (email, tablet, key) in enumerate(zip(emails, tablets, keys, strict=True)):
            family = provision_local_parent(url, email, password)
            owner, kid = _onboard(parent, email, password, pin)
            scopes.append((family, UUID(kid)))
            assert _pair(tablet, _code(parent, owner)) == 204 and _unlock(tablet, pin) == 200
            today = _start(tablet, key, 201, "daily")
            original.append(today)
            if not bands:
                bands = _division_tables(_drafts(engine, today))
                first_slot = next(iter(bands))
                other_slot = next(slot for slot, divisor in bands.items() if divisor != bands[first_slot])
            helped = other_slot if i == 1 else first_slot
            reports.append(_first_day(tablet, today, helped))
            result = parent.get(f"/api/v1/documents/kids/{kid}/daily-result", headers=owner).json()
            assert (result["independent"], result["assisted"], result["revealed"]) == (11, 1, 0)
            assert _start(tablet, _key(), 200, "daily").mission_id == today.mission_id

        a, b, control = tablets
        first = _drafts(engine, original[0])
        assert first == _drafts(engine, original[1]) == _drafts(engine, original[2])
        assert _division_tables(first) == bands
        report = {"reason": "wording"}
        assert b.post(reports[0], headers=GUARD, json=report).status_code == 404
        assert b.get(f"{MISSIONS}/{original[0].mission_id}/progress").status_code == 404
        assert control.post(reports[2], headers=GUARD, json=report).status_code == 201
        with engine.connect() as connection:
            assert recent_curriculum_outcomes(connection, *scopes[0], original[0].practice_date) == ()
            assert curriculum_encounters(connection, *scopes[0], original[0].practice_date) == ()

        now += timedelta(minutes=2)
        for tablet, key, old in zip(tablets, keys, original, strict=True):
            assert tablet.get(PRACTICE).json()["status"] == "ready"
            assert _start(tablet, key, 200, "daily").mission_id == old.mission_id
        key = _key()
        a_next = _start(a, key, 201, "daily")
        b_next = _start(b, _key(), 201, "daily")
        c_next = _start(control, _key(), 201, "daily")
        assert all(m.practice_date == original[0].practice_date + timedelta(days=1)
                   and m.sequence == 1 and m.source_receipt_id is None for m in (a_next, b_next, c_next))
        a_plan, b_plan, c_plan = (_drafts(engine, mission) for mission in (a_next, b_next, c_next))
        assert set(_division_tables(a_plan).values()) == {bands[first_slot]}
        assert set(_division_tables(b_plan).values()) == {bands[other_slot]}
        assert c_plan == tuple(e.draft for e in curriculum_exercises(
            seed="2026-07-02", previous=_previous(first), modes=ARITHMETIC_MODES,
        ))
        for plan in (a_plan, b_plan):
            assert not {draft.identity for draft in plan} & {draft.identity for draft in first}

        prompt = _prompt(a, a_next)
        filed = a.post(reports[0], headers=GUARD, json=report)
        assert filed.status_code == 201
        replay = a.post(reports[0], headers=GUARD, json=report)
        assert replay.status_code == 200 and replay.json() == filed.json()
        assert _start(a, key, 200, "daily") == _start(a, _key(), 200, "daily") == a_next
        assert _prompt(a, a_next) == prompt and _drafts(engine, a_next) == a_plan
        _finish(a, a_next)
        _finish(b, b_next)  # A fresh first-try success closes the earlier request for help.
        extra, retry_report, drafts = _partial_extra(a, a_next)

        now += timedelta(days=1)
        assert _unlock(a, pin) == _unlock(b, pin) == 200
        a_day = a_next.practice_date + timedelta(days=1)
        with engine.connect() as connection:
            dated = curriculum_encounters(connection, *scopes[0], a_day)
            assert {row.day for row in dated} == {a_next.practice_date, original[0].practice_date}
            assert all(row.day == a_next.practice_date for row in dated[:3])
            assert curriculum_encounters(connection, scopes[1][0], scopes[0][1], a_day) == ()
            outcomes = {ArithmeticDraft.model_validate_json(raw): outcome
                        for raw, outcome in recent_curriculum_outcomes(connection, *scopes[0], a_day)}
            assert {ArithmeticDraft.model_validate_json(row.parameters): row.outcome for row in dated} == outcomes
            assert [outcomes.get(draft) for draft in drafts] == ["retry", "reveal", "hint", None]
            assert recent_curriculum_outcomes(connection, scopes[1][0], scopes[0][1], a_day) == ()
        # A report about either attempt excludes the whole encounter, not just that attempt.
        assert a.post(retry_report, headers=GUARD, json=report).status_code == 201
        with engine.connect() as connection:
            rows = recent_curriculum_outcomes(connection, *scopes[0], a_day)
            assert all(ArithmeticDraft.model_validate_json(raw) != drafts[0] for raw, _ in rows)
            assert len(rows) == 24  # Stable row limit after filtering.
        assert a.get(f"{MISSIONS}/{extra.mission_id}/progress").json()["status"] == "expired"
        a_third = _start(a, _key(), 201, "daily")
        b_third = _start(b, _key(), 201, "daily")
        assert a_third.sequence == b_third.sequence == 1 and a_third.practice_date == b_third.practice_date == a_day
        a_third_plan, b_third_plan = _drafts(engine, a_third), _drafts(engine, b_third)
        assert next(iter(_division_tables(a_third_plan).values())) == drafts[2].operands[1]
        assert b_third_plan == tuple(e.draft for e in curriculum_exercises(
            seed=a_day.isoformat(), previous=_previous(b_plan, first), modes=ARITHMETIC_MODES,
        ))
        assert set(_division_tables(b_third_plan).values()) != {bands[other_slot]}

        # The control child left the second lesson unanswered. Its unused
        # questions affect freshness but cannot count as learning evidence.
        check_day = original[2].practice_date + timedelta(days=DELAYED_CHECK_DAYS)
        now += timedelta(days=(check_day - a_day).days)
        assert _unlock(control, pin) == 200
        with engine.connect() as connection:
            history = curriculum_encounters(connection, *scopes[2], check_day)
            assert len(history) == 11 and {row.outcome for row in history} == {"independent"}
        check = _start(control, _key(), 201, "daily")
        planned = _drafts(engine, check)
        previous = _previous(c_plan, first)
        assert planned == tuple(e.draft for e in curriculum_exercises(
            seed=check_day.isoformat(), previous=previous, modes=ARITHMETIC_MODES, history=history, day=check_day,
        ))
        assert planned != tuple(e.draft for e in curriculum_exercises(
            seed=check_day.isoformat(), previous=previous, modes=ARITHMETIC_MODES,
        ))
        assert difficulty_band(planned[0]) in {difficulty_band(draft) for draft in first}
        assert not {freshness_key(d) for d in planned} & {freshness_key(d) for d in (*first, *c_plan)}
        assert _start(control, _key(), 200, "daily") == check

        for email in emails:
            owner = bearer(login(parent, email, password).access_token)
            assert parent.post(ERASE, headers=owner, json={"password": password}).status_code == 204
        _assert_erased(engine, scopes)
    print("PASS: real API and Postgres paired histories, extra evidence, rollover and capture-only reports")


def _assert_erased(engine: Engine, scopes: list[tuple[UUID, UUID]]) -> None:
    family_ids, kid_ids = zip(*scopes, strict=True)
    with engine.connect() as connection:
        metadata = MetaData()
        families = Table("families", metadata, autoload_with=connection, schema="public")
        missions = Table("missions", metadata, autoload_with=connection, schema="public")
        assert connection.execute(select(families.c.id).where(families.c.id.in_(family_ids))).first() is None
        remaining = select(missions.c.id).where(missions.c.kid_id.in_(kid_ids))
        assert connection.execute(remaining).first() is None, "Tomorrow's fixture left missions on the shared database"


def _partial_extra(tablet: TestClient, daily: MissionSummary) -> tuple[MissionSummary, str, tuple[ArithmeticDraft, ...]]:
    extra = _start(tablet, _key(), 201, "extra", after=daily.mission_id)
    drafts: list[ArithmeticDraft] = []
    report_path = None
    recovery: list[str] = []
    for slot in range(12):
        prompt = _prompt(tablet, extra)
        draft = prompt.parameters
        assert isinstance(draft, ArithmeticDraft)
        if slot < 2:
            drafts.append(draft)
            assert _answer(tablet, extra, prompt, _key(), wrong=True).status_code == 201
            retry = _prompt(tablet, extra)
            assert retry.phase == 2 and retry.exercise_id == prompt.exercise_id
            attempt = _answer(tablet, extra, retry, _key(), wrong=slot == 1)
            assert attempt.status_code == 201
            if slot == 0:
                report_path = f"{MISSIONS}/{extra.mission_id}/attempts/{attempt.json()['attempt_id']}/dispute"
            continue
        if prompt.recovery_stage in ("guided", "fresh"):
            recovery.append(prompt.recovery_stage)
        elif len(drafts) == 3:
            drafts.append(draft)
            _help(tablet, extra, prompt, "example")
            break
        elif draft.operation == "division" and draft.operands[0] // draft.operands[1] > 10:
            # The reveal replaces the original first hard division slot.
            # Test tomorrow's revisit using the next saved hard division.
            drafts.append(draft)
            _help(tablet, extra, prompt, "hint")
        assert _answer(tablet, extra, prompt, _key()).status_code == 201
    assert report_path is not None and len(drafts) == 4 and recovery == ["guided", "fresh"]
    return extra, report_path, tuple(drafts)
