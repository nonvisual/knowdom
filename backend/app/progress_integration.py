from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

from alembic import command
from fastapi.testclient import TestClient
from pydantic import TypeAdapter
from sqlalchemy import Connection, Engine, MetaData, Table, column, func, select, table
from sqlalchemy.dialects.postgresql import JSONB

from app.core.arithmetic import answer_for
from app.core.practice_advice import recommend
from app.core.progress import Observation, Progress, observations
from app.kid_auth_integration import GUARD
from app.migrations import migrate, migration_config
from app.photo_extraction_integration import ScriptedAdapter
from app.repositories import onboarding, progress
from app.repositories.database import lock_migrations
from app.repositories.economy import BERLIN
from app.services.llm.provider import ModelProvider
from app.services.parent_auth import provision_local_parent
from app.services.photo_extraction import PhotoExtraction
from app.services.progress import refresh

_FIXTURE = Path("docs/fixtures/m1-a4-single-error")
_PROGRESS = table(
    "progress", column("mission_id"), column("locale"), column("observations", JSONB),
    column("lease"), schema="public",
)


def progress_rows(engine: Engine, mission: str) -> dict[str, bool]:
    with engine.connect() as connection:
        rows = connection.execute(
            select(_PROGRESS.c.locale, _PROGRESS.c.observations.is_not(None))
            .where(_PROGRESS.c.mission_id == UUID(mission)),
        ).all()
    snapshots = {locale: saved for locale, saved in rows}
    assert len(snapshots) == len(rows)
    return snapshots


def verify_progress_reclaim(engine: Engine, mission: str, now: datetime) -> datetime:
    with engine.connect() as second:
        with engine.begin() as first:
            original = progress.claim(first, now)
            assert original is not None and (original.mission, original.locale) == (UUID(mission), "en")
            with second.begin():
                second.execute(select(func.set_config("lock_timeout", "2s", True)))
                assert progress.claim(second, now) is None
        with second.begin():
            assert progress.claim(second, original.lease - timedelta(microseconds=1)) is None
            reclaimed_at = original.lease + timedelta(microseconds=1)
            replacement = progress.claim(second, reclaimed_at)
            assert replacement is not None
            assert (replacement.mission, replacement.locale, replacement.day) == (
                original.mission, original.locale, original.day,
            )
            assert replacement.lease > original.lease
            facts = observations(progress.exercises(second, replacement, reclaimed_at))
            advice = recommend(replacement.day, progress.practice_attempts(second, replacement, reclaimed_at))
            assert facts
        with engine.begin() as late:
            progress.save(late, original, [], recommend(original.day, []), reclaimed_at)
        assert progress_rows(engine, mission) == {"de": True, "en": False}
        with second.begin():
            progress.save(second, replacement, facts, advice, reclaimed_at)
        with engine.begin() as late:
            progress.save(late, original, [], recommend(original.day, []), reclaimed_at)
    print("PASS: F-003 independent workers skip locked jobs, respect leases, and reject stale saves")
    return reclaimed_at


def finish_synthetic_session(
    parent: TestClient, tablet: TestClient, owner: dict[str, str], family: UUID, kid: str,
    extraction: PhotoExtraction,
) -> str:
    def key() -> dict[str, str]:
        return {"Idempotency-Key": str(uuid4())}

    uploaded = parent.post(f"/api/v1/kids/{kid}/documents", content=(_FIXTURE / "worksheet.png").read_bytes(),
                           headers={**owner, **key(), "Content-Type": "image/png", "X-Photo-Attestation": "1"})
    assert uploaded.status_code == 202
    extraction.process(family, UUID(uploaded.json()["photo_id"]), ModelProvider(ScriptedAdapter(
        lambda: (_FIXTURE / "extraction.v1.json").read_bytes(),
    )))
    document = uploaded.json()["document_id"]
    assert parent.post(f"/api/v1/documents/{document}/confirm", headers={**owner, **key()},
                       json={"draft_revision": 1}).status_code == 200
    started = tablet.post("/api/v1/kid/missions", headers={**GUARD, **key()}, json={"mission_type": "fresh"})
    assert started.status_code == 201
    mission: str = started.json()["mission_id"]
    root = f"/api/v1/kid/missions/{mission}"
    for index in range(12):
        prompt = tablet.get(f"{root}/progress").json()["prompt"]
        params = prompt["parameters"]
        answer = answer_for(params["operation"], tuple(params["operands"]))
        endpoint = f"{root}/exercises/{prompt['exercise_id']}/attempts"
        for phase in range(1, 3 if index < 3 else 2):
            submitted = tablet.post(endpoint, headers={**GUARD, **key()}, json={
                "phase": phase, "answer": str(int(answer) - 1) if phase == 1 and index < 3 else answer,
                "active_ms": 4000,
            })
            assert submitted.status_code == 201
    assert tablet.get(f"{root}/progress").json()["status"] == "completed"
    return mission


def _seed_a4_session(
    connection: Connection, kid: UUID, receipt: UUID, now: datetime, modern_a4_count: int | None,
    *, sequence: int | None = None, started_at: datetime | None = None,
) -> UUID:
    metadata = MetaData()
    missions, exercises, attempts = [
        Table(name, metadata, autoload_with=connection, schema="public")
        for name in ("missions", "mission_exercises", "mission_attempts")
    ]
    mission = uuid4()
    extra = {} if sequence is None else {"sequence": sequence}
    connection.execute(missions.insert().values(
        id=mission, kid_id=kid, source_receipt_id=receipt,
        practice_date=now.date() if started_at is None else started_at.astimezone(BERLIN).date(),
        status="completed", topic_id="A4", started_at=started_at or now - timedelta(minutes=5), completed_at=now,
        **extra,
    ))
    for ordinal in range(1, 13):
        exercise = uuid4()
        column_layout = modern_a4_count is None or ordinal <= modern_a4_count
        left, right = (21 + (ordinal - 1) // 9 * 10 + (ordinal - 1) % 9, 39) if column_layout else (ordinal, 7)
        params = dict(operation="addition", layout="column" if column_layout else "inline", operands=[left, right])
        if modern_a4_count is not None:
            params["topic_id"] = "A4" if column_layout else "A2"
        answer = str(left + right)
        connection.execute(exercises.insert().values(
            id=exercise, mission_id=mission, ordinal=ordinal, parameters=params, key_id=uuid4(), answer_key=answer,
            acceptance={}, rule_version="numeric-integer.v1",
            template_version="a4-column-addition.v1" if modern_a4_count is None else "mixed-arithmetic.v1",
            verifier_version="exact-arithmetic.v2",
        ))
        snapshot = select(func.to_jsonb(exercises.table_valued())).where(exercises.c.id == exercise).scalar_subquery()
        if modern_a4_count is None and ordinal % 2:
            connection.execute(attempts.insert().values(
                id=uuid4(), exercise_id=exercise, phase=1, answer=str(left + right - 1), verdict="incorrect",
                submitted_at=now - timedelta(seconds=1), exercise_snapshot=snapshot,
            ))
            phase = 2
        else:
            phase = 1
        connection.execute(attempts.insert().values(
            id=uuid4(), exercise_id=exercise, phase=phase, answer=answer, verdict="correct", submitted_at=now,
            exercise_snapshot=snapshot,
        ))
    return mission


def _seed_receipt(connection: Connection, family: UUID, kid: UUID, confirmed_at: datetime) -> UUID:
    document, receipt = uuid4(), uuid4()
    metadata = MetaData()
    documents = Table("documents", metadata, autoload_with=connection, schema="public")
    receipts = Table("worksheet_receipts", metadata, autoload_with=connection, schema="public")
    connection.execute(documents.insert().values(
        id=document, family_id=family, kid_id=kid, status="confirmed",
        curriculum_id="DE-BB", taxonomy_version="taxonomy/v0.1",
    ))
    connection.execute(receipts.insert().values(
        id=receipt, family_id=family, document_id=document, draft_revision=1,
        confirmed_at=confirmed_at, next_practice_date=confirmed_at.date() + timedelta(days=1),
        confirmed_item={"operands": [21, 39], "answer": "60", "observed_mark": "correct", "verdict": "correct"},
    ))
    return receipt


def verify_progress_upgrade(engine: Engine) -> None:
    config = migration_config()
    url = engine.url.render_as_string(hide_password=False)
    family = provision_local_parent(url, "pre-mixed-progress@example.test", "synthetic-password")
    now = datetime.now(UTC).replace(hour=12, minute=0, second=0, microsecond=0)
    with engine.begin() as connection:
        lock_migrations(connection)
        config.attributes["connection"] = connection
        command.downgrade(config, "0012_verdict_disputes")
        kid = onboarding.create(connection, family, "amber-castle", 1, now).kid_id
        receipt = _seed_receipt(connection, family, kid, now - timedelta(days=6))
        for days_ago in (5, 4, 3):
            _seed_a4_session(connection, kid, receipt, now - timedelta(days=days_ago), None)
        command.upgrade(config, "0014_active_time")
        for days_ago, size in ((2, 4), (1, 3), (0, 3)):
            _seed_a4_session(connection, kid, receipt, now - timedelta(days=days_ago), size)
    migrate(url, "upgrade")
    with engine.begin() as connection:
        assert progress.read(connection, family, kid, "de", now).updating
    assert refresh(engine, lambda: now, {"KNOWDOM_SUMMARY_PROVIDER": "templates"})
    with engine.begin() as connection:
        saved = progress.read(connection, family, kid, "de", now)
    assert not saved.updating and saved.advice is None
    comparison, = (fact for fact in saved.observations if fact.previous is not None)
    fixture = Path("frontend/src/shared/fixtures/f003-legacy-comparison.json")
    expected = TypeAdapter(Observation).validate_json(fixture.read_bytes())
    assert comparison == expected
    print("PASS: F-003 upgrade compares legacy mission-topic A4 with new per-exercise A4 in the same band")


def verify_progress_window(engine: Engine) -> None:
    url = engine.url.render_as_string(hide_password=False)
    family = provision_local_parent(url, "progress-window@example.test", "synthetic-password")
    old_family = provision_local_parent(url, "progress-outside-window@example.test", "synthetic-password")
    before = datetime(2026, 1, 31, 22, 59, 59, tzinfo=UTC)
    after = before + timedelta(seconds=2)
    latest_day = before.date()
    confirmed_at = before.replace(hour=8) - timedelta(days=31)
    outside = before.replace(hour=8) - timedelta(days=30)
    cutoff = before.replace(hour=13) - timedelta(days=29)
    settings = {"KNOWDOM_SUMMARY_PROVIDER": "templates"}
    tomorrow = latest_day + timedelta(days=1)
    empty = Progress(False, [], None, None, None, tomorrow)
    with engine.begin() as connection:
        kid = onboarding.create(connection, family, "amber-castle", 1, confirmed_at).kid_id
        old_kid = onboarding.create(connection, old_family, "amber-castle", 1, confirmed_at).kid_id
        receipt = _seed_receipt(connection, family, kid, confirmed_at)
        old_receipt = _seed_receipt(connection, old_family, old_kid, confirmed_at)
        _seed_a4_session(connection, old_kid, old_receipt, outside, 12)
        _seed_a4_session(connection, kid, receipt, outside, 12)
        _seed_a4_session(connection, kid, receipt, cutoff, None)
        latest = _seed_a4_session(connection, kid, receipt, before.replace(hour=19), 12)
        assert progress.read(connection, old_family, old_kid, "de", before) == empty
        assert progress.read(connection, family, kid, "de", before) == Progress(True, [], None, None, None, tomorrow)
    assert refresh(engine, lambda: before, settings)
    assert not refresh(engine, lambda: before, settings)
    initial = [
        Observation(kind="solved", count=24, total=24, sessions=2),
        Observation(kind="first", operation="addition", count=18, total=24, sessions=2),
        Observation(kind="help", operation="addition", count=6, total=24, sessions=2),
        Observation(kind="days", count=2, total=1, sessions=2),
        Observation(kind="afternoon", count=1, total=2, sessions=2),
        Observation(kind="evening", count=1, total=2, sessions=2),
    ]
    with engine.begin() as connection:
        assert progress.read(connection, family, kid, "de", before) == Progress(
            False, initial, latest_day, latest, None, tomorrow, 1,
        )
        legacy, = progress.archive(connection, family, kid, "de", before, 0).entries
        assert legacy.observations == initial and legacy.advice is None
        tomorrow += timedelta(days=1)
        assert progress.read(connection, old_family, old_kid, "de", after) == Progress(
            False, [], None, None, None, tomorrow,
        )
        assert progress.read(connection, family, kid, "de", after) == Progress(
            True, initial, latest_day, latest, None, tomorrow, 1,
        )
    assert refresh(engine, lambda: after, settings)
    assert not refresh(engine, lambda: after, settings)
    rolled = [
        Observation(kind="solved", count=12, total=12, sessions=1),
        Observation(kind="first", operation="addition", count=12, total=12, sessions=1),
        Observation(kind="days", count=1, total=1, sessions=1),
        Observation(kind="evening", count=1, total=1, sessions=1),
    ]
    with engine.begin() as connection:
        assert progress.read(connection, family, kid, "de", after) == Progress(
            False, rolled, latest_day, latest, None, tomorrow, 1,
        )
    print("PASS: F-003 saved observations exclude day -30 and roll day -29 out at Berlin midnight")

    with engine.begin() as connection:
        assert progress.read(connection, family, kid, "en", after) == Progress(True, [], None, None, None, tomorrow)
    expires = after + timedelta(hours=720)
    just_before = expires - timedelta(microseconds=1)
    with engine.begin() as connection:
        expired_job = progress.claim(connection, just_before)
        assert expired_job is not None and (expired_job.mission, expired_job.locale) == (latest, "en")
        assert expired_job.lease > expires
        control = _seed_a4_session(connection, old_kid, old_receipt, just_before, 12)
        progress.schedule(connection, control, just_before)
        control_job = progress.claim(connection, just_before)
        assert control_job is not None and control_job.mission == control
        assert control_job.lease == expired_job.lease
    pending_row = select(_PROGRESS.c.observations, _PROGRESS.c.lease)
    target_row = pending_row.where(_PROGRESS.c.mission_id == latest, _PROGRESS.c.locale == "en")
    control_row = pending_row.where(_PROGRESS.c.mission_id == control)
    PhotoExtraction(engine, lambda: just_before).sweep()
    with engine.connect() as connection:
        facts, lease = connection.execute(target_row).one()
        assert facts is None and lease == expired_job.lease
    PhotoExtraction(engine, lambda: expires).sweep()
    with engine.begin() as connection:
        assert connection.execute(target_row).all() == []
        progress.save(connection, expired_job, rolled, recommend(expired_job.day, []), expires)
    with engine.connect() as connection:
        assert connection.execute(target_row).all() == []
        facts, lease = connection.execute(control_row).one()
        assert facts is None and lease == control_job.lease
    print("PASS: F-003 sweep removes claimed pending snapshots at 720 hours and late saves cannot restore them")
