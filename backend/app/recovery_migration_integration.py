"""Verify that recovery metadata can be added without rewriting history."""

from datetime import datetime, timedelta
from uuid import uuid4

from alembic import command
from pytest import raises
from sqlalchemy import Engine, MetaData, Table, select
from sqlalchemy.exc import IntegrityError

from app.migrations import migration_config
from app.progress_integration import _seed_a4_session, _seed_receipt
from app.repositories import onboarding
from app.repositories.database import lock_migrations
from app.repositories.economy import BERLIN
from app.services.parent_auth import provision_local_parent

PRIOR = "0027_routine_missions"


def verify_recovery_migration(engine: Engine) -> None:
    config = migration_config()
    url = engine.url.render_as_string(hide_password=False)
    family = provision_local_parent(url, "pre-recovery@example.test", "synthetic-password")
    now = datetime(2026, 10, 19, 12, tzinfo=BERLIN)
    with engine.connect() as connection, connection.begin() as transaction:
        lock_migrations(connection)
        config.attributes["connection"] = connection
        command.downgrade(config, PRIOR)
        kid = onboarding.create(connection, family, "amber-castle", 1, now).kid_id
        receipt = _seed_receipt(connection, family, kid, now - timedelta(days=1))
        worksheet = _seed_a4_session(connection, kid, receipt, now, None, sequence=1)
        daily, exercise = uuid4(), uuid4()
        meta = MetaData()
        missions, exercises, attempts = (
            Table(name, meta, schema="public", autoload_with=connection)
            for name in ("missions", "mission_exercises", "mission_attempts")
        )
        connection.execute(missions.insert().values(
            id=daily, kid_id=kid, practice_date=now.date(), sequence=2, status="started",
            topic_id="A2", started_at=now, lesson_kind="daily",
        ))
        connection.execute(exercises.insert().values(
            id=exercise, mission_id=daily, ordinal=1, key_id=uuid4(), answer_key="24", acceptance={},
            parameters={"layout": "inline", "operation": "multiplication", "operands": [4, 6]},
            rule_version="numeric-integer.v1", template_version="legacy", verifier_version="legacy",
            help_facts=[[4, 5, 20], [4, 1, 4], [4, 6, 24]],
        ))
        e, a = exercises.c, attempts.c
        snapshots = (
            select(e.id, e.ordinal, e.parameters, a.exercise_snapshot).select_from(exercises.outerjoin(attempts))
            .where(e.mission_id.in_((worksheet, daily))).order_by(e.id, a.phase)
        )
        before = connection.execute(snapshots).all()
        command.upgrade(config, "head")
        assert connection.execute(snapshots).all() == before
        upgraded = Table("mission_exercises", MetaData(), schema="public", autoload_with=connection)
        assert not connection.execute(select(upgraded.c.id).where(
            upgraded.c.mission_id.in_((worksheet, daily)), upgraded.c.recovery_stage.is_not(None),
        )).first()
        update_stage = upgraded.update().where(upgraded.c.id == exercise)
        with raises(IntegrityError, match="mission_exercise_recovery_stage"), connection.begin_nested():
            connection.execute(update_stage.values(recovery_stage="invalid"))
        connection.execute(update_stage.values(recovery_stage="guided"))
        with raises(RuntimeError, match="saved recovery lesson"), connection.begin_nested():
            command.downgrade(config, PRIOR)
        connection.execute(missions.update().where(missions.c.id == daily).values(status="expired"))
        command.downgrade(config, PRIOR)
        assert connection.execute(snapshots).all() == before
        transaction.rollback()
    print("PASS: #248 upgrade and compatible rollback preserve prior worksheet and curriculum history")
