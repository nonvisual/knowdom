from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

from alembic import command
from sqlalchemy import Connection, Engine, MetaData, Table, select

from app.core.economy.ledger import MissionGrant, TreasuryScope
from app.migrations import migration_config
from app.progress_integration import _seed_a4_session, _seed_receipt
from app.repositories import economy, family_data, numeric_attempts, onboarding
from app.repositories.database import lock_migrations
from app.repositories.economy import BERLIN
from app.services.first_mission import FirstMission
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.numeric_attempts import NumericAttempts
from app.services.parent_auth import Principal, Role, provision_local_parent
from app.services.verification.arithmetic import verify
from app.services.worksheet_review import ConfirmedItem
from app.taxonomy.catalog import load_taxonomy

MONDAY = datetime(2026, 7, 6, 21, 59, tzinfo=UTC)
TUESDAY = MONDAY + timedelta(minutes=2)
MONDAY_DATE, TUESDAY_DATE = (instant.astimezone(BERLIN).date() for instant in (MONDAY, TUESDAY))
CURRICULUM, TAXONOMY = "DE-BB", "taxonomy/v0.1"


def _reviews(connection: Connection, kid: UUID) -> dict[tuple[date, str], tuple[str, UUID]]:
    reviews = Table("mission_topic_reviews", MetaData(), autoload_with=connection, schema="public")
    return {(row.review_date, row.topic_id): (row.rating, row.attempt_id)
            for row in connection.execute(reviews.select().where(reviews.c.kid_id == kid))}


def _seed_active(connection: Connection, kid: UUID, receipt: UUID) -> tuple[UUID, UUID, UUID]:
    meta = MetaData()
    missions, exercises, attempts, pages = [
        Table(name, meta, autoload_with=connection, schema="public")
        for name in ("missions", "mission_exercises", "mission_attempts", "mission_pages")
    ]
    mission = _seed_a4_session(connection, kid, receipt, MONDAY, 12)
    connection.execute(missions.update().where(missions.c.id == mission).values(status="started", completed_at=None))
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
    first, second = connection.execute(
        exercises.select().where(exercises.c.mission_id == mission).order_by(exercises.c.ordinal).limit(2),
    ).all()
    good = numeric_attempts.save(connection, first.id, 1, first.answer_key, "correct", MONDAY, None)
    numeric_attempts.save(connection, second.id, 1, "0", "incorrect", TUESDAY, None)
    again = numeric_attempts.save(connection, second.id, 2, "0", "incorrect", TUESDAY, None)
    rule = numeric_attempts.ExerciseRule(
        first.id, "started", "A4", CURRICULUM, TAXONOMY, first.answer_key,
        verified.acceptance.model_dump_json(), verified.rule_version, MONDAY_DATE, 1, False,
    )
    numeric_attempts.record_daily_review(connection, kid, rule, MONDAY_DATE, good.id, "good")
    numeric_attempts.record_daily_review(connection, kid, rule, TUESDAY_DATE, again.id, "again")
    return mission, second.id, again.id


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
        command.upgrade(config, "0016_repeat_practice")
    principal = Principal(kid, family, Role.KID, uuid4())
    starts = FirstMission(url, lambda: TUESDAY)
    attempts = NumericAttempts(url, lambda: TUESDAY)
    try:
        replay = attempts.submit(principal, active, failed_exercise, 2, "0", key)
        assert not replay.created and replay.attempt.id == again and replay.attempt.submitted_at == TUESDAY
        _finish(attempts, principal, active)
        assert attempts.progress(principal, active).reward == numeric_attempts.Reward(
            10, reward.balance_after + 10, None,
        )
        daily, created = starts.start(principal, uuid4())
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
