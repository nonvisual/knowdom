from datetime import UTC, datetime, timedelta
from uuid import uuid4

from alembic import command
from pytest import raises
from sqlalchemy import Connection, Engine, MetaData, Table, func, select, update
from sqlalchemy.exc import IntegrityError

from app.migrations import migration_config
from app.progress_integration import _seed_a4_session, _seed_receipt
from app.repositories import onboarding
from app.repositories.database import lock_migrations
from app.services.parent_auth import provision_local_parent

PRIOR = "0020_daily_practice"


def _missions(connection: Connection) -> Table:
    return Table("missions", MetaData(), autoload_with=connection, schema="public")


def verify_optional_rounds_migration(engine: Engine) -> None:
    config = migration_config()
    url = engine.url.render_as_string(hide_password=False)
    family = provision_local_parent(url, "optional-migration@example.test", "synthetic-password")
    now = datetime(2026, 9, 2, 12, tzinfo=UTC)
    with engine.connect() as connection, connection.begin() as transaction:
        lock_migrations(connection)
        config.attributes["connection"] = connection
        command.downgrade(config, PRIOR)
        kid = onboarding.create(connection, family, "amber-castle", 1, now).kid_id
        receipt = _seed_receipt(connection, family, kid, now - timedelta(days=1))
        worksheet, daily = uuid4(), uuid4()
        # A worksheet might already occupy sequence 1 when the daily lesson
        # lands. The source receipt, not sequence, identifies legacy rows.
        values = {"kid_id": kid, "practice_date": now.date(), "started_at": now, "completed_at": now,
                  "topic_id": "A2", "status": "completed"}
        connection.execute(_missions(connection).insert(), [
            {**values, "id": mission, "source_receipt_id": source, "sequence": sequence}
            for mission, source, sequence in ((worksheet, receipt, 1), (daily, None, 2))
        ])
        for _ in range(2):
            command.upgrade(config, "head")
            m = _missions(connection).c
            rows = connection.execute(select(m.id, m.lesson_kind, m.source_receipt_id)
                                      .where(m.kid_id == kid).order_by(m.sequence)).all()
            assert [tuple(row) for row in rows] == [(worksheet, "worksheet", receipt), (daily, "daily", None)]
            command.downgrade(config, PRIOR)
            m = _missions(connection).c
            rows = connection.execute(select(m.id, m.source_receipt_id).where(m.kid_id == kid)
                                      .order_by(m.sequence)).all()
            assert [tuple(row) for row in rows] == [(worksheet, receipt), (daily, None)]
        command.upgrade(config, "head")
        missions = _missions(connection)
        insert = missions.insert().values(**values, source_receipt_id=None)
        with raises(IntegrityError, match="one_curriculum_lesson"), connection.begin_nested():
            connection.execute(insert.values(id=uuid4(), lesson_kind="daily", sequence=3))
        with raises(IntegrityError, match="mission_lesson_provenance"), connection.begin_nested():
            connection.execute(insert.values(id=uuid4(), lesson_kind="worksheet", sequence=3))
        for sequence in (3, 4):
            connection.execute(insert.values(id=uuid4(), lesson_kind="extra", sequence=sequence))
        with raises(RuntimeError, match="Cannot downgrade optional rounds"), connection.begin_nested():
            command.downgrade(config, PRIOR)
        assert connection.scalar(select(func.count()).select_from(missions).where(
            missions.c.kid_id == kid, missions.c.lesson_kind == "extra",
        )) == 2
        transaction.rollback()
    _verify_routine_missions_migration(engine, now)


def _verify_routine_missions_migration(engine: Engine, now: datetime) -> None:
    config = migration_config()
    url = engine.url.render_as_string(hide_password=False)
    family = provision_local_parent(url, "pre-routine-missions@example.test", "synthetic-password")
    with engine.connect() as connection, connection.begin() as transaction:
        lock_migrations(connection)
        config.attributes["connection"] = connection
        prior = "0026_practice_routine"
        command.downgrade(config, prior)
        kid = onboarding.create(connection, family, "amber-castle", 1, now).kid_id
        receipt = _seed_receipt(connection, family, kid, now - timedelta(days=1))
        worksheet = _seed_a4_session(connection, kid, receipt, now, None, sequence=1)
        missions = _missions(connection)
        daily, extra = uuid4(), uuid4()
        for mission, kind, sequence, status in ((daily, "daily", 2, "completed"), (extra, "extra", 3, "expired")):
            connection.execute(missions.insert().values(
                id=mission, kid_id=kid, practice_date=now.date(), sequence=sequence, status=status,
                lesson_kind=kind, topic_id="A2", started_at=now,
            ))
        exercises = Table("mission_exercises", MetaData(), autoload_with=connection, schema="public")
        scopes = (
            select(missions).where(missions.c.kid_id == kid).order_by(missions.c.sequence),
            select(exercises).where(exercises.c.mission_id == worksheet).order_by(exercises.c.ordinal),
        )
        before = tuple(connection.execute(query).all() for query in scopes)
        command.upgrade(config, "head")
        assert tuple(connection.execute(query).all() for query in scopes) == before
        with raises(IntegrityError, match="one_curriculum_lesson"), connection.begin_nested():
            connection.execute(update(missions).where(missions.c.id == extra).values(
                status="started", lesson_kind="voluntary",
            ))
        with raises(IntegrityError, match="mission_exercises_ordinal_check"), connection.begin_nested():
            connection.execute(update(exercises).where(exercises.c.mission_id == worksheet, exercises.c.ordinal == 12)
                               .values(ordinal=19))
        connection.execute(update(exercises).where(exercises.c.mission_id == worksheet, exercises.c.ordinal == 12)
                           .values(ordinal=18))
        with raises(RuntimeError, match="without losing lesson history"), connection.begin_nested():
            command.downgrade(config, prior)
        connection.execute(update(exercises).where(exercises.c.mission_id == worksheet, exercises.c.ordinal == 18)
                           .values(ordinal=12))
        connection.execute(update(missions).where(missions.c.id == extra).values(lesson_kind="voluntary"))
        with raises(RuntimeError, match="without losing lesson history"), connection.begin_nested():
            command.downgrade(config, prior)
        connection.execute(update(missions).where(missions.c.id == extra).values(lesson_kind="extra"))
        command.downgrade(config, prior)
        assert tuple(connection.execute(query).all() for query in scopes) == before
        with raises(IntegrityError, match="mission_exercises_ordinal_check"), connection.begin_nested():
            connection.execute(update(exercises).where(exercises.c.mission_id == worksheet, exercises.c.ordinal == 12)
                               .values(ordinal=18))
        transaction.rollback()
    print("PASS: #225 mission migration preserves legacy history and refuses incompatible rollback")
