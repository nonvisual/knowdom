"""Verify topic-pause upgrade and rollback against existing lesson history."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from alembic import command
from sqlalchemy import Connection, Engine, MetaData, Table, inspect, select

from app.migrations import migration_config
from app.progress_integration import _seed_a4_session, _seed_receipt
from app.repositories import onboarding
from app.repositories.database import lock_migrations
from app.services.parent_auth import provision_local_parent
from app.topic_pause_integration import PRIOR


def _history(connection: Connection, kid: UUID) -> tuple[list[object], list[object]]:
    metadata = MetaData()
    missions, exercises, attempts = (
        Table(name, metadata, autoload_with=connection, schema="public")
        for name in ("missions", "mission_exercises", "mission_attempts")
    )
    saved_missions = connection.execute(
        select(missions).where(missions.c.kid_id == kid).order_by(missions.c.id),
    ).mappings().all()
    # Head may add metadata to a legacy row, but must not reinterpret it.
    # Check every added field's exact legacy default and compare all old fields.
    added_fields = {"independent": False, "side_mode": None, "side_minutes": None, "side_skill": None}
    old_missions = []
    for row in saved_missions:
        saved = dict(row)
        for field, default in added_fields.items():
            if field in missions.c:
                assert saved.pop(field) == default
        old_missions.append(saved)
    saved_attempts = connection.execute(
        select(exercises.c.id, exercises.c.ordinal, exercises.c.parameters,
               attempts.c.id, attempts.c.verdict, attempts.c.exercise_snapshot)
        .join(attempts).join(missions, missions.c.id == exercises.c.mission_id)
        .where(missions.c.kid_id == kid).order_by(exercises.c.id, attempts.c.id),
    ).all()
    return list(old_missions), list(saved_attempts)


def verify_topic_pause_migration(engine: Engine) -> None:
    config = migration_config()
    url = engine.url.render_as_string(hide_password=False)
    family = provision_local_parent(url, "pre-pause@example.test", "synthetic-password")
    now = datetime(2026, 9, 2, 12, tzinfo=UTC)
    with engine.connect() as connection, connection.begin() as transaction:
        lock_migrations(connection)
        config.attributes["connection"] = connection
        command.downgrade(config, PRIOR)
        kid = onboarding.create(connection, family, "amber-castle", 1, now).kid_id
        receipt = _seed_receipt(connection, family, kid, now - timedelta(days=1))
        # Older worksheet attempts lack topic labels. They must not be interpreted
        # as retired prompts or as evidence that the child asked to pause a topic.
        _seed_a4_session(connection, kid, receipt, now, None, sequence=1)
        missions = Table("missions", MetaData(), autoload_with=connection, schema="public")
        connection.execute(missions.insert().values(
            id=uuid4(), kid_id=kid, practice_date=now.date(), sequence=2,
            status="completed", lesson_kind="daily", topic_id="A2", started_at=now, completed_at=now,
        ))
        before = _history(connection, kid)
        assert before[0] and before[1]
        command.upgrade(config, "head")
        assert _history(connection, kid) == before
        exercises = Table("mission_exercises", MetaData(), autoload_with=connection, schema="public")
        assert connection.scalar(select(exercises.c.id).where(
            exercises.c.ordinal.is_(None) | exercises.c.return_for_pause.is_not(None),
        )) is None
        for name in ("topic_pauses", "mission_defers"):
            added = Table(name, MetaData(), autoload_with=connection, schema="public")
            assert not connection.execute(select(added)).first()
        command.downgrade(config, PRIOR)
        assert _history(connection, kid) == before
        inspector = inspect(connection)
        assert not inspector.has_table("topic_pauses", schema="public")
        assert not inspector.has_table("mission_defers", schema="public")
        assert "return_for_pause" not in {
            entry["name"] for entry in inspector.get_columns("mission_exercises", schema="public")
        }
        command.upgrade(config, "head")
        assert _history(connection, kid) == before
        transaction.rollback()
    print("PASS: #223 migration preserves pre-pause worksheet and daily history on upgrade, rollback and re-upgrade")
