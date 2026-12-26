from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

from alembic import command
from sqlalchemy import Connection, Engine, MetaData, Table, select

from app.core.economy.ledger import MissionGrant, TreasuryScope
from app.core.numeric_grading import review_rating
from app.integration_support import fixture_tablet
from app.migrations import migration_config
from app.progress_integration import _seed_a4_session, _seed_receipt
from app.repositories import economy, family_data, numeric_attempts, onboarding
from app.repositories.database import lock_migrations
from app.repositories.economy import BERLIN
from app.services.first_mission import FirstMission
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.numeric_attempts import NumericAttempts
from app.services.parent_auth import Principal, provision_local_parent
from app.services.verification.arithmetic import verify
from app.services.worksheet_review import ConfirmedItem
from app.taxonomy.catalog import load_taxonomy

MONDAY = datetime(2026, 7, 6, 21, 59, tzinfo=UTC)
TUESDAY = MONDAY + timedelta(minutes=2)
MONDAY_DATE, TUESDAY_DATE = (instant.astimezone(BERLIN).date() for instant in (MONDAY, TUESDAY))
TUESDAY_NIGHT = MONDAY + timedelta(days=1)
WEDNESDAY = TUESDAY_NIGHT + timedelta(minutes=2)
CURRICULUM, TAXONOMY = "DE-BB", "taxonomy/v0.1"


def _reviews(connection: Connection, kid: UUID) -> dict[tuple[date, str], tuple[str, UUID]]:
    reviews = Table("mission_topic_reviews", MetaData(), autoload_with=connection, schema="public")
    return {(row.review_date, row.topic_id): (row.rating, row.attempt_id)
            for row in connection.execute(reviews.select().where(reviews.c.kid_id == kid))}


def _seed_unfinished(
    connection: Connection, kid: UUID, receipt: UUID, started: datetime,
) -> tuple[UUID, tuple[UUID, ...]]:
    meta = MetaData()
    missions, exercises, attempts, pages = [
        Table(name, meta, autoload_with=connection, schema="public")
        for name in ("missions", "mission_exercises", "mission_attempts", "mission_pages")
    ]
    practice_date = started.astimezone(BERLIN).date()
    mission = _seed_a4_session(connection, kid, receipt, datetime.combine(practice_date, started.timetz()), 12)
    connection.execute(missions.update().where(missions.c.id == mission).values(
        status="started", completed_at=None, started_at=started,
    ))
    connection.execute(pages.insert().values(mission_id=mission, receipt_id=receipt))
    connection.execute(attempts.delete().where(
        attempts.c.exercise_id.in_(select(exercises.c.id).where(exercises.c.mission_id == mission)),
    ))
    verified = verify(
        ArithmeticDraft(operation="addition", layout="column", operands=(41, 39)),
        load_taxonomy(CURRICULUM, TAXONOMY),
    )
    connection.execute(exercises.update().where(exercises.c.mission_id == mission).values(
        acceptance=verified.acceptance.model_dump(mode="json"),
    ))
    ids = connection.execute(select(exercises.c.id).where(exercises.c.mission_id == mission)
                             .order_by(exercises.c.ordinal)).scalars()
    return mission, tuple(ids)


def _record_legacy_review(connection: Connection, kid: UUID, attempt: numeric_attempts.Attempt) -> None:
    day = attempt.submitted_at.astimezone(BERLIN).date()
    rule = numeric_attempts.ExerciseRule(
        attempt.exercise_id, "started", "A4", CURRICULUM, TAXONOMY, "", "", "", day, 1, False,
    )
    numeric_attempts.record_daily_review(
        connection, kid, rule, day, attempt.id, review_rating(attempt.verdict, attempt.phase),
    )


def _correct_answer(connection: Connection, exercise: UUID) -> str:
    exercises = Table("mission_exercises", MetaData(), autoload_with=connection, schema="public")
    answer: str = connection.execute(select(exercises.c.answer_key).where(exercises.c.id == exercise)).scalar_one()
    return answer


def _seed_active(connection: Connection, kid: UUID, receipt: UUID) -> tuple[UUID, UUID, UUID]:
    mission, exercises = _seed_unfinished(connection, kid, receipt, MONDAY)
    first, second = exercises[:2]
    good = numeric_attempts.save(connection, first, 1, _correct_answer(connection, first), "correct", MONDAY, None)
    numeric_attempts.save(connection, second, 1, "0", "incorrect", TUESDAY, None)
    again = numeric_attempts.save(connection, second, 2, "0", "incorrect", TUESDAY, None)
    _record_legacy_review(connection, kid, good)
    _record_legacy_review(connection, kid, again)
    return mission, second, again.id


def _finish(attempts: NumericAttempts, principal: Principal, mission_id: UUID) -> UUID:
    first: UUID | None = None
    for _ in range(12):
        state = attempts.progress(principal, mission_id)
        if state.status == "completed":
            break
        assert state.prompt is not None and state.prompt.phase == 1
        draft = ArithmeticDraft.model_validate_json(state.prompt.parameters)
        answer = str(verify(draft, load_taxonomy(CURRICULUM, TAXONOMY)).answer)
        saved = attempts.submit(principal, mission_id, state.prompt.exercise_id, 1, answer, uuid4())
        assert saved.created and saved.attempt.verdict == "correct"
        if first is None:
            first = saved.attempt.id
    assert first is not None and attempts.progress(principal, mission_id).status == "completed"
    return first


def verify_legacy_review_upgrade(engine: Engine) -> None:
    url = engine.url.render_as_string(hide_password=False)
    family = provision_local_parent(url, "legacy-reviews@example.test", "synthetic-password")
    config = migration_config()
    with engine.begin() as connection:
        lock_migrations(connection)
        config.attributes["connection"] = connection
        command.downgrade(config, "0015_progress")
        kid = onboarding.create(connection, family, "amber-castle", 1, MONDAY).kid_id
        scope = TreasuryScope(family, kid)
        receipt = _seed_receipt(connection, family, kid, MONDAY - timedelta(days=2))
        meta = MetaData()
        receipts, attempts_table = (
            Table(name, meta, autoload_with=connection, schema="public")
            for name in ("worksheet_receipts", "mission_attempts")
        )
        item = ConfirmedItem(operands=(47, 28), answer="75", observed_mark="correct", verdict="correct")
        connection.execute(receipts.update().where(receipts.c.id == receipt).values(
            confirmed_item=item.model_dump(mode="json"),
        ))
        prior = _seed_a4_session(connection, kid, receipt, MONDAY - timedelta(days=1), 12)
        grant = MissionGrant(prior, 1, 0)
        reward = economy.apply(connection, scope, grant, "prior-grant", lambda: MONDAY - timedelta(days=1))
        active, failed_exercise, again = _seed_active(connection, kid, receipt)
        key = uuid4()
        numeric_attempts.record_request(connection, kid, key, again)
        saved = connection.execute(attempts_table.select().order_by(attempts_table.c.id)).all()
        assert {k: v[0] for k, v in _reviews(connection, kid).items()} == {
            (MONDAY_DATE, "A4"): "good", (TUESDAY_DATE, "A4"): "again",
        }

        for _ in range(2):
            command.upgrade(config, "0016_repeat_practice")
            assert _reviews(connection, kid) == {(MONDAY_DATE, "A4"): ("again", again)}
            assert connection.execute(attempts_table.select().order_by(attempts_table.c.id)).all() == saved
            assert economy.apply(connection, scope, grant, "prior-grant", lambda: TUESDAY) == reward
            command.downgrade(config, "0015_progress")
            assert _reviews(connection, kid) == {(MONDAY_DATE, "A4"): ("again", again)}
        command.upgrade(config, "head")
    principal = fixture_tablet(engine, family, kid, TUESDAY)
    starts = FirstMission(url, lambda: TUESDAY)
    attempts = NumericAttempts(url, lambda: TUESDAY)
    try:
        replay = attempts.submit(principal, active, failed_exercise, 2, "0", key)
        assert not replay.created and replay.attempt.id == again and replay.attempt.submitted_at == TUESDAY
        assert replay.progress.status == "expired"
        assert replay.progress.prompt is None and replay.progress.reward is None
        daily, created = starts.start(principal, uuid4(), "reinforcement")
        assert created and daily.practice_date == TUESDAY_DATE and daily.sequence == 1
        good = _finish(attempts, principal, daily.id)
        with engine.begin() as connection:
            assert _reviews(connection, kid) == {
                (MONDAY_DATE, "A4"): ("again", again), (TUESDAY_DATE, "A4"): ("good", good),
            }
            assert economy.apply(connection, scope, grant, "prior-grant", lambda: TUESDAY) == reward
            family_data.erase(connection, family)
    finally:
        starts.close()
        attempts.close()
    print("PASS: F-022 legacy Berlin-midnight upgrade fixes review dates, collisions and owning attempts")


def verify_legacy_review_reupgrade_after_completion(engine: Engine) -> None:
    url = engine.url.render_as_string(hide_password=False)
    family = provision_local_parent(url, "legacy-rollback@example.test", "synthetic-password")
    config = migration_config()
    with engine.begin() as connection:
        lock_migrations(connection)
        config.attributes["connection"] = connection
        command.downgrade(config, "0015_progress")
        kid = onboarding.create(connection, family, "amber-castle", 1, MONDAY).kid_id
        receipt = _seed_receipt(connection, family, kid, MONDAY - timedelta(days=2))
        monday, _, again = _seed_active(connection, kid, receipt)
        command.upgrade(config, "0016_repeat_practice")
        assert _reviews(connection, kid) == {(MONDAY_DATE, "A4"): ("again", again)}
        command.upgrade(config, "head")

        # Seed the historical post-midnight finish directly. Today's API closes
        # yesterday's lesson, but an upgrade must still preserve older finishes.
        prompt = numeric_attempts.prompt(connection, monday)
        assert prompt is not None and prompt.phase == 1
        numeric_attempts.save(connection, prompt.exercise_id, 1, "0", "incorrect", TUESDAY, None)
        answer = _correct_answer(connection, prompt.exercise_id)
        hard = numeric_attempts.save(connection, prompt.exercise_id, 2, answer, "correct", TUESDAY, None)
        assert review_rating(hard.verdict, hard.phase) == "hard"
        assert hard.submitted_at.astimezone(BERLIN).date() == TUESDAY_DATE
        while current := numeric_attempts.prompt(connection, monday):
            answer = _correct_answer(connection, current.exercise_id)
            numeric_attempts.save(connection, current.exercise_id, 1, answer, "correct", TUESDAY, None)
        mistakes = numeric_attempts.complete(connection, monday, TUESDAY)
        economy.apply(connection, TreasuryScope(family, kid), MissionGrant(monday, 1, mistakes),
                      f"mission_complete:{monday}", lambda: TUESDAY)
        reward = numeric_attempts.reward(connection, family, kid, monday)
        assert reward == numeric_attempts.Reward(10, 10, None)

    with engine.begin() as connection:
        lock_migrations(connection)
        config.attributes["connection"] = connection
        command.downgrade(config, "0015_progress")
        assert _reviews(connection, kid) == {(MONDAY_DATE, "A4"): ("again", again)}
        _, exercises = _seed_unfinished(connection, kid, receipt, TUESDAY_NIGHT)
        first = exercises[0]
        good = numeric_attempts.save(
            connection, first, 1, _correct_answer(connection, first), "correct", WEDNESDAY, None,
        )
        _record_legacy_review(connection, kid, good)
        assert _reviews(connection, kid) == {
            (MONDAY_DATE, "A4"): ("again", again), (WEDNESDAY.astimezone(BERLIN).date(), "A4"): ("good", good.id),
        }

        command.upgrade(config, "0016_repeat_practice")
        assert _reviews(connection, kid) == {
            (MONDAY_DATE, "A4"): ("again", again), (TUESDAY_DATE, "A4"): ("good", good.id),
        }
        assert numeric_attempts.reward(connection, family, kid, monday) == reward
        assert numeric_attempts.phase_replay(connection, prompt.exercise_id, 2) == hard
        family_data.erase(connection, family)
    print("PASS: F-022 supported rollback after legacy completion keeps assigned dates and owners on re-upgrade")


def _seed_settled_review(
    connection: Connection, kid: UUID, receipt: UUID, submitted: datetime,
) -> numeric_attempts.Attempt:
    settled = _seed_a4_session(connection, kid, receipt, submitted, None)
    exercises = Table("mission_exercises", MetaData(), autoload_with=connection, schema="public")
    first = connection.execute(select(exercises.c.id).where(
        exercises.c.mission_id == settled, exercises.c.ordinal == 1,
    )).scalar_one()
    hard = numeric_attempts.phase_replay(connection, first, 2)
    assert hard is not None
    _record_legacy_review(connection, kid, hard)
    return hard


def verify_legacy_review_settled_collision(engine: Engine) -> None:
    url = engine.url.render_as_string(hide_password=False)
    family = provision_local_parent(url, "legacy-settled-review@example.test", "synthetic-password")
    config = migration_config()
    with engine.begin() as connection:
        lock_migrations(connection)
        config.attributes["connection"] = connection
        command.downgrade(config, "0015_progress")
        kid = onboarding.create(connection, family, "amber-castle", 1, MONDAY).kid_id
        receipt = _seed_receipt(connection, family, kid, MONDAY - timedelta(days=2))
        hard = _seed_settled_review(connection, kid, receipt, TUESDAY - timedelta(days=1))

        _, active = _seed_unfinished(connection, kid, receipt, MONDAY)
        good = numeric_attempts.save(
            connection, active[0], 1, _correct_answer(connection, active[0]), "correct", TUESDAY, None,
        )
        _record_legacy_review(connection, kid, good)
        numeric_attempts.save(connection, active[1], 1, "0", "incorrect", TUESDAY, None)
        assert _reviews(connection, kid) == {
            (MONDAY_DATE, "A4"): ("hard", hard.id), (TUESDAY_DATE, "A4"): ("good", good.id),
        }
        command.upgrade(config, "0016_repeat_practice")
        assert _reviews(connection, kid) == {(MONDAY_DATE, "A4"): ("hard", hard.id)}
        family_data.erase(connection, family)
    print("PASS: F-022 settled worst rating retains its date and owner in a legacy upgrade collision")


def _legacy_correct_answers(
    connection: Connection, kid: UUID, mission: UUID, now: datetime, *, limit: int = 12,
) -> UUID:
    first: UUID | None = None
    for _ in range(limit):
        prompt = numeric_attempts.prompt(connection, mission)
        if prompt is None:
            break
        assert prompt.phase == 1
        attempt = numeric_attempts.save(
            connection, prompt.exercise_id, 1, _correct_answer(connection, prompt.exercise_id), "correct", now, None,
        )
        _record_legacy_review(connection, kid, attempt)
        if first is None:
            first = attempt.id
    assert first is not None
    return first


def _legacy_complete(
    connection: Connection, scope: TreasuryScope, mission: UUID, now: datetime, mistakes: int,
) -> numeric_attempts.Reward:
    assert numeric_attempts.prompt(connection, mission) is None
    missions = Table("missions", MetaData(), autoload_with=connection, schema="public")
    connection.execute(missions.update().where(missions.c.id == mission).values(status="completed", completed_at=now))
    grant = economy.apply(connection, scope, MissionGrant(mission, 1, mistakes), f"mission_complete:{mission}",
                          lambda: now)
    assert grant.reward_policy_version == 1
    return numeric_attempts.Reward(grant.amount, grant.balance_after, None)


def _verify_completion_under_rollback(engine: Engine, *, collision: bool) -> None:
    url = engine.url.render_as_string(hide_password=False)
    family = provision_local_parent(url, f"legacy-old-writer-{int(collision)}@example.test", "synthetic-password")
    config = migration_config()
    with engine.begin() as connection:
        lock_migrations(connection)
        config.attributes["connection"] = connection
        command.downgrade(config, "0015_progress")
        kid = onboarding.create(connection, family, "amber-castle", 1, MONDAY).kid_id
        scope = TreasuryScope(family, kid)
        receipt = _seed_receipt(connection, family, kid, MONDAY - timedelta(days=2))
        sunday = TUESDAY - timedelta(days=2)
        settled = _seed_settled_review(connection, kid, receipt, sunday)
        monday, _, again = _seed_active(connection, kid, receipt)
        expected = {
            (sunday.astimezone(BERLIN).date(), "A4"): ("hard", settled.id),
            (MONDAY_DATE, "A4"): ("again", again),
        }
        command.upgrade(config, "0016_repeat_practice")
        assert _reviews(connection, kid) == expected

        command.downgrade(config, "0015_progress")
        if collision:
            _legacy_correct_answers(connection, kid, monday, TUESDAY, limit=2)
            assert numeric_attempts.prompt(connection, monday) is not None
            command.upgrade(config, "0016_repeat_practice")
            assert _reviews(connection, kid) == expected
            command.downgrade(config, "0015_progress")

        monday_good = _legacy_correct_answers(connection, kid, monday, TUESDAY)
        monday_reward = _legacy_complete(connection, scope, monday, TUESDAY, 2)
        assert _reviews(connection, kid) == {**expected, (TUESDAY_DATE, "A4"): ("good", monday_good)}
        if collision:
            later = TUESDAY + timedelta(minutes=5)
            tuesday, _ = _seed_unfinished(connection, kid, receipt, later)
            tuesday_good = _legacy_correct_answers(connection, kid, tuesday, later)
            tuesday_reward = _legacy_complete(connection, scope, tuesday, later, 0)
            assert _reviews(connection, kid)[TUESDAY_DATE, "A4"] == ("good", monday_good)
            expected[TUESDAY_DATE, "A4"] = ("good", tuesday_good)

        attempts_table = Table("mission_attempts", MetaData(), autoload_with=connection, schema="public")
        all_attempts = attempts_table.select().order_by(attempts_table.c.id)
        saved = connection.execute(all_attempts).all()
        for _ in range(2):
            command.upgrade(config, "0016_repeat_practice")
            assert _reviews(connection, kid) == expected
            assert connection.execute(all_attempts).all() == saved
            assert numeric_attempts.reward(connection, family, kid, monday) == monday_reward
            if collision:
                assert numeric_attempts.reward(connection, family, kid, tuesday) == tuesday_reward
            command.downgrade(config, "0015_progress")
        command.upgrade(config, "0016_repeat_practice")
        assert _reviews(connection, kid) == expected
        family_data.erase(connection, family)


def verify_legacy_review_completion_under_rollback(engine: Engine) -> None:
    for collision in (False, True):
        _verify_completion_under_rollback(engine, collision=collision)
    print("PASS: F-022 completion under the rolled-back writer, partial progress, hidden owners and repeat upgrades")
