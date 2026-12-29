"""Drive the two-slot journeys through FastAPI and real PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from secrets import token_hex
from threading import Barrier
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from httpx2 import Response
from pytest import MonkeyPatch
from sqlalchemy import Engine, MetaData, Table, func, select

from app.api import create_app
from app.core.economy.ledger import MissionGrant, TreasuryScope
from app.core.lesson_policy import SIDE_HISTORY_DAYS, topic_returns_on
from app.family_data_integration import ERASE, EXPORT
from app.first_mission_routes import MissionSummary, PracticeHome
from app.kid_auth_integration import (
    COOKIE_ORIGIN,
    GUARD,
    _code,
    _onboard,
    _pair,
    _unlock,
)
from app.progress_integration import _seed_receipt
from app.repeat_practice_integration import (
    MISSIONS,
    PRACTICE,
    _answer,
    _drafts,
    _finish,
    _key,
    _prompt,
)
from app.repositories import economy, economy_test_support, topic_pause
from app.services.curriculum import SKILLS, skill_for
from app.services.curriculum_skills import freshness_key
from app.services.parent_auth import provision_local_parent
from app.test_api import bearer, login
from app.topic_pause_integration import _DIVISION_WORK, _family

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


def _preview(tablet: TestClient, amount: int) -> None:
    assert tuple(item.base_coins for item in _home(tablet).side.lengths) == (amount, amount)


def _exercise(mission: MissionSummary, exercise: UUID, action: str) -> str:
    return f"{MISSIONS}/{mission.mission_id}/exercises/{exercise}/{action}"


def _racing_start(tablet: TestClient, day: PracticeHome) -> tuple[MissionSummary, dict[str, str]]:
    body = _side_body(day)
    keys = [_key(), _key()]
    barrier = Barrier(2, timeout=5)

    def try_start(key: dict[str, str]) -> Response:
        barrier.wait()
        return _post(tablet, SIDE, body, key)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(try_start, keys))
    assert sorted(result.status_code for result in results) == [201, 409]
    win = next(i for i, result in enumerate(results) if result.status_code == 201)
    _unavailable(results[1 - win])
    return _summary(results[win]), keys[win]


def _side_first(tablet: TestClient, app_tablet: TestClient, engine: Engine) -> tuple[MissionSummary, MissionSummary]:
    before = _home(tablet)
    assert before.main.status == "ready" and before.main.estimated_minutes == 5
    assert [(item.minutes, item.exercise_count, item.base_coins) for item in before.side.lengths] == [
        (5, 6, 5), (10, 12, 5),
    ]
    assert before.side.default_minutes == 5 and before.side.generated_modes == ("mixed",)
    rejected = _post(tablet, SIDE, _side_body(before, mode="topic", skill="addition"))
    _unavailable(rejected)  # On 197d826 this request started an Addition side on first use.
    _unavailable(_post(tablet, SIDE, _side_body(before, mode="retry")))
    side, key = _racing_start(tablet, before)
    assert side.sequence == 1 and _prompt(tablet, side).remaining == 6
    main = _main(tablet, before)
    assert main.sequence == 2 and _prompt(tablet, main).remaining == 6
    assert _main(tablet, before, 200) == main
    changed = _post(tablet, SIDE, _side_body(before, mode="mixed", minutes=10), key)
    assert changed.status_code == 409 and changed.json() == {"code": "idempotency_conflict"}
    cross = _post(tablet, MAIN, {"practice_date": before.practice_date.isoformat()}, key)
    assert cross.status_code == 409 and cross.json() == {"code": "idempotency_conflict"}
    assert not ({freshness_key(d) for d in _drafts(engine, main)} & {freshness_key(d) for d in _drafts(engine, side)})

    main_prompt, side_prompt = _prompt(tablet, main), _prompt(tablet, side)
    help_key = _key()
    helped = _post(tablet, _exercise(side, side_prompt.exercise_id, "help"), {"kind": "hint"}, help_key)
    assert helped.status_code == 200, helped.text
    assert "retry" not in _home(tablet).side.generated_modes  # Help is not evidence before the question is resolved.
    saved = _prompt(tablet, side)
    assert saved.guidance is not None and saved.guidance.kind == "hint"
    assert _prompt(tablet, main) == main_prompt
    assert _unlock(app_tablet, PIN) == 200  # Independent paired tablet session in a restarted app.
    resumed = _home(app_tablet)
    assert resumed.main.mission == main and resumed.side.mission == side
    assert _prompt(app_tablet, side) == saved
    assert _post(app_tablet, _exercise(side, saved.exercise_id, "help"), {"kind": "hint"}, help_key).json() == helped.json()
    assert _home(tablet).main.status == "started"
    _answer(app_tablet, main, main_prompt, _key(), wrong=True).raise_for_status()
    _reward(app_tablet, main, 10, 6)
    _preview(tablet, 5)  # A main completion does not advance the side award.
    _reward(app_tablet, side, 5, 6)
    _preview(tablet, 3)
    assert _summary(_post(tablet, SIDE, _side_body(before), key), 200).status == "completed"
    _unavailable(_post(tablet, SIDE, _side_body(before)))  # Loser cannot allocate even after winner completes.
    assert _main(tablet, before, 200).status == "completed"
    return main, side


def _retry_and_pause(tablet: TestClient, engine: Engine, main: MissionSummary) -> MissionSummary:
    # A resolved helped first answer was enough for same-day retry. The
    # tutor takes the recent independent evidence for a familiar round.
    current = _home(tablet)
    assert current.side.generated_modes == ("mixed", "familiar", "retry") and current.main.status == "completed"
    chosen = _summary(_post(tablet, SIDE, _side_body(current, mode="familiar", minutes=5)))
    skill, = {skill_for(d) for d in _drafts(engine, chosen)}
    assert skill is not None and _home(tablet).side.skill == skill
    initial = _prompt(tablet, chosen)
    failed = _answer(tablet, chosen, initial, _key(), wrong=True)
    assert failed.status_code == 201
    retry_key = _key()
    retry = _prompt(tablet, chosen)
    resolved = _answer(tablet, chosen, retry, retry_key)
    assert resolved.status_code == 201
    assert _answer(tablet, chosen, retry, retry_key).json() == resolved.json()
    # A key used inside the side cannot replay into a different mission.
    main_exercise = main.blocks[0].exercise_ids[0]
    crossed = _post(tablet, _exercise(main, main_exercise, "attempts"), {"phase": 2, "answer": resolved.json()["answer"]},
                    retry_key)
    assert crossed.status_code == 409 and crossed.json() == {"code": "idempotency_conflict"}, crossed.text
    report = _post(tablet, f"{MISSIONS}/{chosen.mission_id}/attempts/{resolved.json()['attempt_id']}/dispute",
                   {"reason": "answer"})
    assert report.status_code == 201
    defer = _post(tablet, _exercise(chosen, _prompt(tablet, chosen).exercise_id, "defer"), {})
    assert defer.status_code == 200 and defer.json()["status"] == "expired"
    after_pause = _home(tablet)
    assert after_pause.side.mission is not None and after_pause.side.mission.status == "expired"
    assert "retry" in after_pause.side.generated_modes
    _unavailable(_post(tablet, SIDE, _side_body(after_pause, mode="topic", skill=skill)))
    retry_round = _summary(_post(tablet, SIDE, _side_body(after_pause, mode="retry", minutes=10)))
    assert _prompt(tablet, retry_round).remaining == 12
    inputs = _drafts(engine, retry_round)
    assert len({freshness_key(d) for d in inputs}) == 12
    assert skill not in {skill_for(d) for d in inputs}
    return retry_round


def _cap(tablet: TestClient, first: MissionSummary, engine: Engine, scope: TreasuryScope, now: datetime) -> None:
    _preview(tablet, 3)  # A stopped side does not count.
    _reward(tablet, first, 3, 12)
    for index, amount in enumerate((1, 1, 0)):
        state = _home(tablet)
        assert state.main.status == "completed"
        if index == 1:
            # Simulated historical grants fill all but one Ember of today's cap.
            with engine.begin() as connection:
                for sequence in (1, 2):
                    economy.apply(connection, scope, MissionGrant(uuid4(), sequence, 2 if sequence == 2 else 0),
                                  f"pre-ember-{sequence}", lambda: now)
        _preview(tablet, amount)
        round_ = _summary(_post(tablet, SIDE, _side_body(state, mode="mixed", minutes=10)))
        _reward(tablet, round_, amount, 12)
    assert tablet.get("/api/v1/kid/treasury").json() == {"balance": 140}


def _main_first_worksheet(tablet: TestClient, engine: Engine, family: UUID, kid: UUID, now: datetime) -> None:
    home = _home(tablet)
    main = _main(tablet, home)
    assert main.sequence == 1
    with engine.begin() as connection:
        receipt = _seed_receipt(connection, family, kid, now - timedelta(minutes=1))
    assert _home(tablet).side.worksheet_mission_types == ("fresh",)
    side = _summary(_post(tablet, SIDE, _side_body(home, mode="worksheet", mission_type="fresh")))
    assert side.source_receipt_id == receipt and side.sequence == 2
    # A worksheet in the side slot has no performance bonus, and does not replace the main.
    _reward(tablet, side, 5, 12)
    assert _home(tablet).main.mission == main
    prompt = _prompt(tablet, main)
    _post(tablet, _exercise(main, prompt.exercise_id, "help"), {"kind": "hint"}).raise_for_status()
    # Improvement over yesterday wins over perfection, even with help.
    _reward(tablet, main, 13, 6, "improved", 3)
    with engine.connect() as connection:
        assert economy_test_support.mission_basis(connection, family, kid, main.mission_id) == "ember::main:improved:3"
    assert _home(tablet).side.worksheet_mission_types == ("reinforcement",)


def _rollover_before(tablet: TestClient) -> tuple[MissionSummary, MissionSummary, dict[str, object], dict[str, str]]:
    home = _home(tablet)
    main = _main(tablet, home)
    main_prompt = _prompt(tablet, main)
    key = _key()
    body = _side_body(home, mode="mixed")
    side = _summary(_post(tablet, SIDE, body, key))
    saved = _prompt(tablet, side)
    assert _post(tablet, _exercise(side, saved.exercise_id, "help"), {"kind": "hint"}).status_code == 200
    saved = _prompt(tablet, side)
    # A pause does not rewrite the other slot's frozen current question or guidance.
    defer = _post(tablet, _exercise(main, main_prompt.exercise_id, "defer"), {})
    assert defer.status_code == 200 and _prompt(tablet, main).exercise_id != main_prompt.exercise_id
    assert _prompt(tablet, side) == saved
    # Two failures install a checked recovery step in this saved side.
    _answer(tablet, side, saved, _key(), wrong=True).raise_for_status()
    second = _prompt(tablet, side)
    assert second.phase == 2 and second.guidance == saved.guidance
    _answer(tablet, side, second, _key(), wrong=True).raise_for_status()
    recovered = _prompt(tablet, side)
    assert recovered.recovery_stage in ("guided", "familiar") and recovered.remaining == 5
    return main, side, body, key


def _rollover_after(tablet: TestClient, old_main: MissionSummary, old_side: MissionSummary) -> None:
    fresh = _home(tablet)
    assert fresh.main.status == "day_off" and fresh.side.latest_mission_id is None
    _unavailable(_post(tablet, MAIN, {"practice_date": fresh.practice_date.isoformat()}))
    _unavailable(_post(tablet, SIDE, {**_side_body(fresh), "practice_date": old_side.practice_date.isoformat()}))
    new_side = _summary(_post(tablet, SIDE, _side_body(fresh)))
    assert new_side.sequence == 1 and new_side.practice_date == old_side.practice_date + timedelta(days=1)
    for old in (old_main, old_side):
        assert tablet.get(f"{MISSIONS}/{old.mission_id}/progress").json() == {
            "status": "expired", "prompt": None, "reward": None,
        }
    _preview(tablet, 5)
    _reward(tablet, new_side, 5, 6)


def _check_parent(
    parent: TestClient, owner: dict[str, str], other: dict[str, str], kid: str, first_main: MissionSummary,
) -> None:
    history = f"/api/v1/documents/practice-history?kid_id={kid}"
    sessions = parent.get(history, headers=owner).json()
    assert {"daily", "worksheet", "side"} <= {row["lesson_kind"] for row in sessions}
    assert {"mixed", "topic", "retry"} <= {row["side_mode"] for row in sessions}
    assert any(row["lesson_kind"] == "side" and row["coins"] == 0 for row in sessions)
    calendar = parent.get(f"/api/v1/documents/practice-calendar?kid_id={kid}", headers=owner).json()
    first, = (day for day in calendar if day["day"] == first_main.practice_date.isoformat())
    assert first["sessions"] == 7 and first["active_ms"] > 0
    assert parent.get(history, headers=other).json() == []
    exported = parent.post(EXPORT, headers=owner, json={"password": PASSWORD}).json()
    by_id = {row["id"]: row for row in exported["missions"]}
    assert by_id[str(first_main.mission_id)]["lesson_kind"] == "daily"
    assert {row["side_minutes"] for row in by_id.values() if row["side_mode"] == "mixed"} == {5, 10}
    assert any(exercise["help"] for row in by_id.values() if row["lesson_kind"] == "side"
               for exercise in row["exercises"])
    assert any(entry["reward_policy_version"] == 4 and entry["amount"] == 0 for entry in exported["ledger_entries"])
    outsider = parent.post(EXPORT, headers=other, json={"password": PASSWORD}).json()
    assert outsider["missions"] == []


def verify_mission_slots(engine: Engine) -> None:
    url = engine.url.render_as_string(hide_password=False)
    email, other = "mission-slots@example.test", "mission-slots-other@example.test"
    family = provision_local_parent(url, email, PASSWORD)
    provision_local_parent(url, other, PASSWORD)
    now = datetime(2026, 7, 1, 21, 20, tzinfo=UTC)

    def clock() -> datetime:
        # A later answer in an earlier-started mission must sort after the
        # main answers. Equal timestamps break ties by mission sequence.
        nonlocal now
        now += timedelta(microseconds=1)
        return now

    with MonkeyPatch.context() as config:
        config.setenv("KNOWDOM_DATABASE_URL", url)
        config.setenv("KNOWDOM_PARENT_AUTH_KEY", token_hex(32))
        config.setenv("KNOWDOM_SYNTHETIC_ONBOARDING", "1")
        app = create_app(auth_clock=clock)
        with TestClient(app) as parent, TestClient(app, base_url=COOKIE_ORIGIN) as tablet, TestClient(
            create_app(auth_clock=clock), base_url=COOKIE_ORIGIN,
        ) as restarted:
            owner, kid = _onboard(parent, email, PASSWORD, PIN)
            routine = f"/api/v1/kids/{kid}/practice-routine"
            assert parent.put(routine, headers=owner, json={"weekdays": [3, 4, 5], "minutes": 5}).status_code == 200
            for client in (tablet, restarted):
                assert _pair(client, _code(parent, owner)) == 204 and _unlock(client, PIN) == 200
            assert parent.get(HOME, headers=owner).status_code == 403
            first_main, first_side = _side_first(tablet, restarted, engine)
            retry = _retry_and_pause(tablet, engine, first_main)
            _cap(tablet, retry, engine, TreasuryScope(family, UUID(kid)), now)
            result_path = f"/api/v1/documents/kids/{kid}/daily-result"
            assert parent.get(result_path, headers=owner).json()["mission_id"] == str(first_main.mission_id)
            with engine.connect() as connection:
                metadata = MetaData()
                reviews, attempts, exercises = (
                    Table(name, metadata, autoload_with=connection, schema="public")
                    for name in ("mission_topic_reviews", "mission_attempts", "mission_exercises")
                )
                owners = connection.scalars(
                    select(exercises.c.mission_id).select_from(reviews).join(attempts).join(exercises)
                    .where(reviews.c.kid_id == UUID(kid)).distinct(),
                ).all()
                assert owners == [first_main.mission_id]
            now += timedelta(days=1)
            assert _unlock(tablet, PIN) == 200
            _main_first_worksheet(tablet, engine, family, UUID(kid), now)
            now += timedelta(days=1, minutes=39)
            assert _unlock(tablet, PIN) == 200
            old_main, old_side, old_body, old_key = _rollover_before(tablet)
            now += timedelta(minutes=2)
            assert _unlock(tablet, PIN) == 200
            _rollover_after(tablet, old_main, old_side)
            assert _summary(_post(tablet, SIDE, old_body, old_key), 200).status == "expired"
            owner = bearer(login(parent, email, PASSWORD).access_token)
            other_owner, _ = _onboard(parent, other, PASSWORD, "3691")
            _check_parent(parent, owner, other_owner, kid, first_main)
            with TestClient(app, base_url=COOKIE_ORIGIN) as outsider:
                assert _pair(outsider, _code(parent, other_owner)) == 204 and _unlock(outsider, "3691") == 200
                assert _home(outsider).side.latest_mission_id is None
                assert outsider.get(f"{MISSIONS}/{first_side.mission_id}/progress").status_code == 404
                _unavailable(_post(outsider, SIDE, {**_side_body(_home(outsider)),
                                                    "latest_side_mission_id": str(old_side.mission_id)}))
            assert parent.post(ERASE, headers=owner, json={"password": PASSWORD}).status_code == 204
            with engine.connect() as connection:
                metadata = MetaData()
                for name in ("missions", "mission_start_requests", "mission_help", "economy_entry"):
                    table = Table(name, metadata, autoload_with=connection, schema="public")
                    assert connection.scalar(select(func.count()).select_from(table).where(table.c.kid_id == UUID(kid))) == 0
    _verify_tutor_evidence(engine)
    print("PASS: #268/#254 real Postgres two saved slots, retry, races, rewards, rollover, history and erasure")


def verify_stopped_main(engine: Engine) -> None:
    with _family(engine, "stopped-main", datetime(2026, 7, 1, 13, tzinfo=UTC)) as family:
        tablet = family.tablet
        routine = f"/api/v1/kids/{family.kid}/practice-routine"
        assert family.parent.put(routine, headers=family.owner, json={"weekdays": [3, 4], "minutes": 15}).status_code == 200
        home, key = _home(tablet), _key()
        body: dict[str, object] = {"practice_date": home.practice_date.isoformat()}
        main = _summary(_post(tablet, MAIN, body, key))
        worksheet = family.upload(55, _DIVISION_WORK)
        for _ in SKILLS:
            exercise = _prompt(tablet, main)
            paused = _post(tablet, _exercise(main, exercise.exercise_id, "defer"), {})
            assert paused.status_code == 200, paused.text
        assert paused.json() == {"status": "expired", "prompt": None, "reward": None}
        assert family.daily_result() is None
        assert family.record_focus(worksheet).json() == {"topics": ["division"]}
        restored = _home(tablet)
        assert restored.main.status == "stopped"
        assert restored.main.mission is not None and restored.main.mission.mission_id == main.mission_id
        assert restored.side.generated_modes == ("mixed",)
        assert _summary(_post(tablet, MAIN, body, key), 200).status == "expired"
        _unavailable(_post(tablet, MAIN, body))
        _unavailable(_post(tablet, MISSIONS, {"mission_type": "daily"}))
        assert "daily" not in tablet.get(PRACTICE).json()["available_mission_types"]
        side = _summary(_post(tablet, SIDE, _side_body(restored, mode="mixed")))
        assert {skill_for(d) for d in _drafts(engine, side)} == {"division"}
        _reward(tablet, side, 5, 6)
        assert _home(tablet).main.status == "stopped" and family.daily_result() is None
        family.advance(family.now + timedelta(days=1))
        tomorrow = _home(tablet)
        assert tomorrow.main.status == "ready"
        next_main = _main(tablet, tomorrow)
        assert next_main.practice_date == tomorrow.practice_date
        # Simulated historical grants leave only 11 Embers for this real completion.
        with engine.begin() as connection:
            scope = TreasuryScope(family.family_id, UUID(family.kid))
            for sequence, mistakes in ((1, 0), (2, 0), (3, 1)):
                economy.apply(connection, scope, MissionGrant(uuid4(), sequence, mistakes), f"old-{sequence}",
                              lambda: family.now)
        _reward(tablet, next_main, 11, 18, "perfect", 1)
        family.erase()
    print("PASS: #254 a stopped main stays closed after same-day topic restoration; side and tomorrow are available")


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


def _verify_tutor_evidence(engine: Engine) -> None:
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
