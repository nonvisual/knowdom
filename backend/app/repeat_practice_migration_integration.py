from datetime import UTC, datetime, timedelta

from alembic import command
from pytest import raises
from sqlalchemy import Engine, MetaData, Table, inspect, select

from app.core.economy.ledger import MissionGrant, TreasuryScope
from app.migrations import migration_config
from app.progress_integration import _seed_a4_session, _seed_receipt
from app.repositories import economy, onboarding
from app.repositories.database import lock_migrations
from app.services.parent_auth import provision_local_parent


def verify_repeat_practice_roundtrip(engine: Engine) -> None:
    config = migration_config()
    url = engine.url.render_as_string(hide_password=False)
    family = provision_local_parent(url, "repeat-migration@example.test", "synthetic-password")
    now = datetime(2026, 7, 1, 12, tzinfo=UTC)
    with engine.begin() as connection:
        lock_migrations(connection)
        config.attributes["connection"] = connection
        command.downgrade(config, "0015_progress")
        kid = onboarding.create(connection, family, "amber-castle", 1, now).kid_id
        receipt = _seed_receipt(connection, family, kid, now - timedelta(days=2))
        first = _seed_a4_session(connection, kid, receipt, now - timedelta(days=1), 12)
        later = _seed_a4_session(connection, kid, receipt, now, 12)
        pages = Table("mission_pages", MetaData(), autoload_with=connection, schema="public")
        connection.execute(pages.insert(), [
            {"mission_id": mission, "receipt_id": receipt} for mission in (first, later)
        ])
        scope, grant = TreasuryScope(family, kid), MissionGrant(first, 1, 0)
        legacy = economy.apply(connection, scope, grant, "legacy", lambda: now)

        for _ in range(2):
            command.upgrade(config, "0016_repeat_practice")
            metadata = MetaData()
            missions, pages, exercises = (
                Table(name, metadata, autoload_with=connection, schema="public")
                for name in ("missions", "mission_pages", "mission_exercises")
            )
            sequence = connection.execute(select(missions.c.sequence).where(missions.c.kid_id == kid)).scalars()
            assert list(sequence) == [1, 1]
            assert set(connection.execute(select(pages.c.mission_id, pages.c.is_new)
                                          .where(pages.c.receipt_id == receipt))) == {(first, True), (later, False)}
            legacy_sources = connection.execute(select(exercises.c.source_receipt_id).where(
                exercises.c.mission_id.in_([first, later]),
            )).scalars()
            assert list(legacy_sources) == [None] * 24
            assert economy.apply(connection, scope, grant, "legacy", lambda: now) == legacy
            command.downgrade(config, "0015_progress")
            schema = inspect(connection)
            assert not schema.has_table("mission_start_requests", schema="public")
            assert "sequence" not in {col["name"] for col in schema.get_columns("missions", schema="public")}
            assert ["kid_id", "practice_date"] in [
                constraint["column_names"] for constraint in schema.get_unique_constraints("missions", schema="public")
            ]
        command.upgrade(config, "0016_repeat_practice")
    print("PASS: F-012 repeat schema upgrade/downgrade/re-upgrade preserves legacy exercises and ledger")


def verify_repeat_practice_downgrade_guard(engine: Engine) -> None:
    config = migration_config()
    with engine.begin() as connection:
        lock_migrations(connection)
        config.attributes["connection"] = connection
        with raises(RuntimeError, match="without losing mission history"), connection.begin_nested():
            command.downgrade(config, "0015_progress")
        assert inspect(connection).has_table("mission_start_requests", schema="public")
        assert "advice" in {col["name"] for col in inspect(connection).get_columns("progress", schema="public")}
    print("PASS: F-012 schema downgrade refuses to discard recorded repeat practice")
