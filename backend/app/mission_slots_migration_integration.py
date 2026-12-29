"""Verify the split index, legacy resume, and supported 0029 rollback."""

from datetime import datetime, timedelta
from uuid import uuid4

from alembic import command
from pytest import raises
from sqlalchemy import Engine, MetaData, Table, select
from sqlalchemy.exc import IntegrityError

from app.core.economy.ledger import EmberGrant, MissionGrant, TreasuryScope
from app.migrations import migration_config
from app.numeric_attempt_routes import MissionProgress
from app.progress_integration import _seed_a4_session, _seed_receipt
from app.repositories import economy, first_mission, numeric_attempts, onboarding
from app.repositories.database import lock_migrations
from app.repositories.economy import BERLIN
from app.services.numeric_attempts import Progress
from app.services.parent_auth import provision_local_parent

PRIOR = "0028_curriculum_recovery"


def verify_mission_slots_migration(engine: Engine) -> None:
    config = migration_config()
    url = engine.url.render_as_string(hide_password=False)
    family = provision_local_parent(url, "pre-mission-slots@example.test", "synthetic-password")
    now = datetime(2026, 12, 27, 16, tzinfo=BERLIN)
    with engine.connect() as connection, connection.begin() as transaction:
        lock_migrations(connection)
        config.attributes["connection"] = connection
        command.downgrade(config, PRIOR)
        kid = onboarding.create(connection, family, "amber-castle", 1, now).kid_id
        receipt = _seed_receipt(connection, family, kid, now - timedelta(days=1))
        worksheet = _seed_a4_session(connection, kid, receipt, now, None, sequence=1)
        metadata = MetaData()
        missions, starts, exercises, attempts = (
            Table(name, metadata, autoload_with=connection, schema="public")
            for name in ("missions", "mission_start_requests", "mission_exercises", "mission_attempts")
        )
        connection.execute(missions.update().where(missions.c.id == worksheet).values(status="started", completed_at=None))
        key = uuid4()
        connection.execute(starts.insert().values(kid_id=kid, request_key=key, mission_id=worksheet))
        e, a = exercises.c, attempts.c
        frozen = (select(e.id, e.ordinal, e.parameters, a.exercise_snapshot).select_from(exercises.outerjoin(attempts))
                  .where(e.mission_id == worksheet).order_by(e.id, a.phase))
        before = connection.execute(frozen).all()
        for _ in range(2):
            command.upgrade(config, "head")
            snapshot = first_mission.last(connection, family, kid, key, slot="side", on_day=now.date())
            assert snapshot is not None and snapshot.id == worksheet and snapshot.status == "started"
            assert snapshot.lesson_kind == "worksheet" and not snapshot.independent
            assert first_mission.last(connection, family, kid, slot="main", on_day=now.date()) is None
            assert connection.execute(frozen).all() == before
            command.downgrade(config, PRIOR)
            assert connection.execute(frozen).all() == before

        command.upgrade(config, "head")
        upgraded = Table("missions", MetaData(), autoload_with=connection, schema="public")
        insert = upgraded.insert().values(kid_id=kid, status="started", topic_id="A2", started_at=now, independent=True)
        main = insert.values(lesson_kind="daily")
        main_id = uuid4()
        connection.execute(main.values(id=main_id, practice_date=now.date(), sequence=2))
        with raises(IntegrityError, match="mission_active_main"), connection.begin_nested():
            connection.execute(main.values(id=uuid4(), practice_date=now.date() + timedelta(days=1), sequence=1))
        with raises(IntegrityError, match="mission_one_active"), connection.begin_nested():
            connection.execute(insert.values(id=uuid4(), practice_date=now.date(), sequence=3,
                                             lesson_kind="side", side_mode="mixed", side_minutes=5))
        connection.execute(upgraded.update().where(upgraded.c.id == main_id).values(status="expired"))
        with raises(IntegrityError, match="one_main_per_day"), connection.begin_nested():
            connection.execute(main.values(id=uuid4(), practice_date=now.date(), sequence=3, independent=False))
        with raises(RuntimeError, match="without losing mission history or start replay"), connection.begin_nested():
            command.downgrade(config, PRIOR)
        assert connection.execute(frozen).all() == before
        transaction.rollback()
    print("PASS: #254 0029 upgrade/rollback preserves legacy work and rejects lossy rollback after a typed start")
    _verify_ember_migration(engine)


def _verify_ember_migration(engine: Engine) -> None:
    config = migration_config()
    url = engine.url.render_as_string(hide_password=False)
    family = provision_local_parent(url, "pre-ember@example.test", "synthetic-password")
    now = datetime(2026, 12, 27, 16, tzinfo=BERLIN)
    prior = "0029_mission_slots"
    revision = "0030_ember_rewards"
    with engine.connect() as connection, connection.begin() as transaction:
        lock_migrations(connection)
        config.attributes["connection"] = connection
        command.downgrade(config, prior)
        kid = onboarding.create(connection, family, "amber-castle", 1, now).kid_id
        scope = TreasuryScope(family, kid)
        receipt = _seed_receipt(connection, family, kid, now - timedelta(days=1))
        worksheet = _seed_a4_session(connection, kid, receipt, now, 12, sequence=1)
        old_grant = MissionGrant(worksheet, 1, 0, "new")
        committed = economy.apply(connection, scope, old_grant, "old-worksheet", lambda: now)
        assert committed.reward_policy_version == 2 and committed.amount == 15
        missions = Table("missions", MetaData(), autoload_with=connection, schema="public")
        side_insert = missions.insert().values(
            kid_id=kid, status="completed", topic_id="A2", started_at=now, completed_at=now, independent=True,
            lesson_kind="side", side_mode="mixed", side_minutes=10, practice_date=now.date(),
        )
        old_side, new_side = uuid4(), uuid4()
        connection.execute(side_insert.values(id=old_side, sequence=2))
        side_grant = MissionGrant(old_side, 2, 0, side_minutes=10)
        side_committed = economy.apply(connection, scope, side_grant, "old-side", lambda: now)
        assert side_committed.reward_policy_version == 3 and side_committed.amount == 8
        for _ in range(2):
            command.upgrade(config, revision)
            assert economy.apply(connection, scope, old_grant, "old-worksheet", lambda: now) == committed
            assert economy.apply(connection, scope, EmberGrant(worksheet, "new"), "new-key", lambda: now) == committed
            assert economy.apply(connection, scope, EmberGrant(old_side), "old-side", lambda: now) == side_committed
            for entry, material in ((committed, "new"), (side_committed, None)):
                saved = numeric_attempts.reward(connection, family, kid, entry.cause_id)
                progress = MissionProgress.from_progress(Progress(None, "completed", saved))
                assert progress.model_dump()["reward"] == {
                    "amount": entry.amount, "balance_after": entry.balance_after, "material": material,
                    "bonus": "none", "bonus_amount": 0,
                }
            assert economy.side_ember_preview(connection, scope, now.date()) == 1
            command.downgrade(config, prior)
            assert economy.apply(connection, scope, old_grant, "new-key", lambda: now) == committed
        command.upgrade(config, revision)
        connection.execute(side_insert.values(id=new_side, sequence=3))
        award = economy.apply(connection, scope, EmberGrant(new_side), "ember-side", lambda: now)
        assert award.reward_policy_version == 4 and award.amount == 1
        assert economy.apply(connection, scope, EmberGrant(new_side), "after-midnight",
                             lambda: now + timedelta(days=1)) == award
        command.downgrade(config, prior)
        assert economy.apply(connection, scope, EmberGrant(new_side), "ember-side", lambda: now) == award
        command.upgrade(config, revision)
        assert economy.apply(connection, scope, EmberGrant(new_side), "ember-side", lambda: now) == award
        transaction.rollback()
    print("PASS: #270 Ember migration counts history and preserves old and new grants across rollback and re-upgrade")
