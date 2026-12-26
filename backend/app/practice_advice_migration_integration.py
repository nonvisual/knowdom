from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from alembic import command
from alembic.script import ScriptDirectory
from pydantic import BaseModel, TypeAdapter
from sqlalchemy import Connection, Engine, MetaData, Table, func, select

from app.core.practice_advice import recommend
from app.core.progress import Language, Observation
from app.migrations import migration_config
from app.progress_integration import _seed_a4_session, _seed_receipt
from app.repositories import onboarding, progress
from app.repositories.database import lock_migrations
from app.services.parent_auth import provision_local_parent

_facts = TypeAdapter(list[Observation])


class _StageThreeExport(BaseModel):
    mission_id: UUID
    locale: Language
    day: date
    created_at: datetime
    observations: list[Observation]


def _stage_three_read(connection: Connection, mission: UUID) -> list[Observation]:
    rows = Table("progress", MetaData(), autoload_with=connection, schema="public")
    raw = connection.execute(select(rows.c.observations).where(
        rows.c.mission_id == mission, rows.c.locale == "de",
    )).scalar_one()
    return _facts.validate_python(raw)


def _stage_three_export(connection: Connection, mission: UUID) -> _StageThreeExport:
    rows = Table("progress", MetaData(), autoload_with=connection, schema="public")
    raw = connection.execute(select(func.jsonb_build_object(
        "mission_id", rows.c.mission_id, "locale", rows.c.locale, "day", rows.c.day,
        "created_at", rows.c.created_at, "observations", rows.c.observations,
    )).where(rows.c.mission_id == mission, rows.c.locale == "de")).scalar_one()
    return _StageThreeExport.model_validate(raw)


def verify_practice_advice_migration(engine: Engine) -> None:
    config = migration_config()
    migration = ScriptDirectory.from_config(config).get_revision("0017_practice_advice")
    previous_revision = "0016_repeat_practice"
    assert migration is not None and migration.down_revision == previous_revision
    url = engine.url.render_as_string(hide_password=False)
    family = provision_local_parent(url, "pre-practice-advice@example.test", "synthetic-password")
    now = datetime.now(UTC).replace(hour=12, minute=0, second=0, microsecond=0)
    unexpired = now - timedelta(hours=1)
    facts = [Observation(kind="solved", count=12, total=12, sessions=1)]
    with engine.begin() as connection:
        lock_migrations(connection)
        config.attributes["connection"] = connection
        command.downgrade(config, previous_revision)
        kid = onboarding.create(connection, family, "amber-castle", 1, unexpired).kid_id
        receipt = _seed_receipt(connection, family, kid, unexpired)
        legacy = _seed_a4_session(connection, kid, receipt, unexpired, 12)
        rows = Table("progress", MetaData(), autoload_with=connection, schema="public")
        connection.execute(rows.insert().values(
            mission_id=legacy, locale="de", day=unexpired.date(), created_at=unexpired,
            requested_at=unexpired, observations=_facts.dump_python(facts, mode="json"),
        ))
        connection.execute(rows.insert().values(
            mission_id=legacy, locale="en", day=unexpired.date(), created_at=unexpired, requested_at=unexpired,
        ))

        command.upgrade(config, "0017_practice_advice")
        prior, = progress.archive(connection, family, kid, "de", now, 0).entries
        assert prior.mission_id == legacy and prior.observations == facts and prior.advice is None
        pending = progress.claim(connection, now)
        assert pending is not None and pending.mission == legacy and not pending.advice_eligible
        progress.save(connection, pending, facts, recommend(pending.day, []), now)
        legacy_saved, = progress.archive(connection, family, kid, "en", now, 0).entries
        assert legacy_saved.advice is None and legacy_saved.observations == facts
        latest = _seed_a4_session(connection, kid, receipt, now, 12, sequence=2)
        progress.schedule(connection, latest, now)
        job = progress.claim(connection, now)
        assert job is not None and job.mission == latest
        advice = recommend(job.day, [])
        progress.save(connection, job, facts, advice, now)
        assert _stage_three_read(connection, latest) == facts
        older_export = _stage_three_export(connection, latest)
        assert older_export.observations == facts
        saved, earlier = progress.archive(connection, family, kid, "de", now, 0).entries
        assert saved.mission_id == latest and saved.advice == advice and earlier == prior
        live = progress.read(connection, family, kid, "de", now)
        assert live.through_sequence == 2 and live.through_mission_id == latest

        command.downgrade(config, previous_revision)
        assert _stage_three_read(connection, latest) == _stage_three_read(connection, legacy) == facts
        assert _stage_three_export(connection, latest) == older_export
        columns = Table("progress", MetaData(), autoload_with=connection, schema="public").c
        assert "advice" not in columns
        missions = Table("missions", MetaData(), autoload_with=connection, schema="public")
        identity = select(missions.c.practice_date, missions.c.sequence).where(missions.c.kid_id == kid)
        assert [tuple(row) for row in connection.execute(identity.order_by(missions.c.sequence))] == [
            (now.date(), 1), (now.date(), 2),
        ]

        command.upgrade(config, "0017_practice_advice")
        latest_after, earlier_after = progress.archive(connection, family, kid, "de", now, 0).entries
        assert latest_after.mission_id == latest and latest_after.observations == facts and latest_after.advice is None
        assert earlier_after == prior
        assert _stage_three_export(connection, latest) == older_export
        command.upgrade(config, "head")
    print("PASS: F-003 0016/0017 migration preserves observations and same-day repeats on upgrade and rollback")
