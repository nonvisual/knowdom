from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from json import dumps
from uuid import UUID, uuid4

from alembic import command
from sqlalchemy import Connection, Engine, MetaData, Table, select

from app.core.economy.ledger import MissionGrant, TreasuryScope
from app.integration_support import fixture_tablet
from app.migrations import migration_config
from app.progress_integration import _seed_a4_session
from app.repositories import (
    economy,
    family_data,
    first_mission,
    numeric_attempts,
    parent_result,
)
from app.repositories.database import lock_migrations
from app.services.first_mission import FirstMission
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.numeric_attempts import NumericAttempts
from app.services.parent_auth import Principal, provision_local_parent
from app.services.verification.arithmetic import verify
from app.services.worksheet_review import ConfirmedItem
from app.taxonomy.catalog import load_taxonomy

NOW = datetime(2026, 7, 1, 21, 59, tzinfo=UTC)
CURRICULUM, TAXONOMY = "DE-BB", "taxonomy/v0.1"
KID, PROVEN, OVERFLOW = UUID(int=88), UUID(int=100), UUID(int=113)
FIRST_TWELVE = tuple(UUID(int=value) for value in range(101, 113))


@dataclass(frozen=True)
class LegacyFixture:
    active: UUID
    skipped_document: UUID
    exercise_ids: tuple[UUID, ...]
    attempt_id: UUID


def _seed_pages(connection: Connection, family: UUID) -> UUID:
    meta = MetaData()
    kids, documents, receipts = (
        Table(name, meta, autoload_with=connection, schema="public")
        for name in ("kids", "documents", "worksheet_receipts")
    )
    connection.execute(kids.insert().values(id=KID, family_id=family, kingdom_name="amber-castle"))
    confirmed_at = NOW - timedelta(days=2)
    for index, receipt in enumerate((PROVEN, *FIRST_TWELVE, OVERFLOW)):
        document = uuid4()
        item = ConfirmedItem(
            operands=(27, 38 + index), answer=str(65 + index), verdict="correct", observed_mark="correct",
        )
        if receipt == PROVEN:
            item = item.model_copy(update={"answer": "64", "verdict": "incorrect", "observed_mark": "incorrect"})
        elif receipt == OVERFLOW:
            item = ConfirmedItem(
                operands=(7, 8), answer="56", operation="multiplication", topic_id="A2", layout="inline",
                verdict="correct", observed_mark="correct",
            )
        connection.execute(documents.insert().values(
            id=document, family_id=family, kid_id=KID, status="confirmed",
            curriculum_id=CURRICULUM, taxonomy_version=TAXONOMY,
        ))
        connection.execute(receipts.insert().values(
            id=receipt, family_id=family, document_id=document, draft_revision=1,
            confirmed_at=confirmed_at + timedelta(seconds=index),
            next_practice_date=confirmed_at.date(), confirmed_item=item.model_dump(mode="json"),
        ))
        if receipt == OVERFLOW:
            return document
    raise AssertionError("Missing overflow page")


def _seed_active(connection: Connection, skipped_document: UUID) -> LegacyFixture:
    meta = MetaData()
    missions, pages, exercises = (
        Table(name, meta, autoload_with=connection, schema="public")
        for name in ("missions", "mission_pages", "mission_exercises")
    )
    active = uuid4()
    connection.execute(missions.insert().values(
        id=active, kid_id=KID, source_receipt_id=OVERFLOW, practice_date=NOW.date(),
        status="started", topic_id="A4", started_at=NOW,
    ))
    connection.execute(pages.insert(), [
        {"mission_id": active, "receipt_id": receipt} for receipt in (*FIRST_TWELVE, OVERFLOW)
    ])
    catalog = load_taxonomy(CURRICULUM, TAXONOMY)
    ids = tuple(uuid4() for _ in range(12))
    for ordinal, exercise in enumerate(ids, 1):
        draft = ArithmeticDraft(operation="addition", layout="column", operands=(200 + ordinal, 82))
        verified = verify(draft, catalog)
        connection.execute(exercises.insert().values(
            id=exercise, mission_id=active, ordinal=ordinal, parameters=draft.model_dump(mode="json"),
            key_id=uuid4(), answer_key=str(verified.answer), acceptance=verified.acceptance.model_dump(mode="json"),
            rule_version=verified.rule_version, template_version=verified.template_version,
            verifier_version=verified.verifier_version,
        ))
    missed = numeric_attempts.save(connection, ids[0], 1, "0", "incorrect", NOW, None)
    return LegacyFixture(active, skipped_document, ids, missed.id)


def _finish(
    attempts: NumericAttempts, kid: Principal, mission_id: UUID, exercise_ids: tuple[UUID, ...],
) -> numeric_attempts.Reward:
    for exercise in exercise_ids:
        progress = attempts.progress(kid, mission_id)
        assert progress.prompt is not None and progress.prompt.exercise_id == exercise
        phase = progress.prompt.phase
        draft = ArithmeticDraft.model_validate_json(progress.prompt.parameters)
        answer = str(verify(draft, load_taxonomy(CURRICULUM, TAXONOMY)).answer)
        result = attempts.submit(kid, mission_id, exercise, phase, answer, uuid4())
        assert result.created and result.attempt.verdict == "correct"
    replay = attempts.submit(kid, mission_id, exercise, phase, answer, uuid4())
    assert not replay.created and replay.attempt == result.attempt
    assert replay.progress == result.progress and result.progress.reward is not None
    return result.progress.reward


def _verify_links(
    engine: Engine, mission: UUID, expected: dict[UUID, bool],
) -> set[tuple[str, tuple[int, ...]]]:
    with engine.connect() as connection:
        meta = MetaData()
        pages, exercises = (
            Table(name, meta, autoload_with=connection, schema="public")
            for name in ("mission_pages", "mission_exercises")
        )
        linked = dict(connection.execute(select(pages.c.receipt_id, pages.c.is_new)
                                         .where(pages.c.mission_id == mission)).tuples().all())
        rows = connection.execute(exercises.select().where(exercises.c.mission_id == mission)).all()
    assert linked == expected
    assert {row.source_receipt_id for row in rows} == set(expected)
    catalog = load_taxonomy(CURRICULUM, TAXONOMY)
    identities: set[tuple[str, tuple[int, ...]]] = set()
    for row in rows:
        draft = ArithmeticDraft.model_validate_json(dumps(row.parameters))
        assert draft.topic_id == ("A2" if row.source_receipt_id == OVERFLOW else "A4")
        verified = verify(draft, catalog)
        assert row.answer_key == str(verified.answer)
        assert (row.rule_version, row.template_version, row.verifier_version) == (
            verified.rule_version, verified.template_version, verified.verifier_version,
        )
        identities.add(draft.identity)
    assert len(rows) == len(identities) == 12
    return identities


def verify_legacy_repeat_practice(engine: Engine) -> None:
    url = engine.url.render_as_string(hide_password=False)
    family = provision_local_parent(url, "legacy-repeat@example.test", "synthetic-password")
    config = migration_config()
    scope = TreasuryScope(family, KID)
    with engine.begin() as connection:
        lock_migrations(connection)
        config.attributes["connection"] = connection
        command.downgrade(config, "0015_progress")
        skipped = _seed_pages(connection, family)
        prior = _seed_a4_session(connection, KID, PROVEN, NOW - timedelta(days=1), 12)
        pages = Table("mission_pages", MetaData(), autoload_with=connection, schema="public")
        connection.execute(pages.insert().values(mission_id=prior, receipt_id=PROVEN))
        prior_grant = MissionGrant(prior, 1, 0)
        original = economy.apply(connection, scope, prior_grant, "legacy-completed", lambda: NOW - timedelta(days=1))
        legacy = _seed_active(connection, skipped)
        command.upgrade(config, "head")

    principal = fixture_tablet(engine, family, KID, NOW)
    starts = FirstMission(url, lambda: NOW)
    attempts = NumericAttempts(url, lambda: NOW)
    try:
        with engine.connect() as connection:
            source = first_mission.sources(connection, family, KID, NOW).get("fresh")
            assert source is not None
            assert [(page.receipt_id, page.used) for page in source.pages] == [
                *((receipt, False) for receipt in (*FIRST_TWELVE, OVERFLOW)), (PROVEN, True),
            ]
        key = uuid4()
        resumed, created = starts.start(principal, key, "reinforcement")
        assert not created and resumed.id == legacy.active and resumed.exercise_ids == legacy.exercise_ids
        prompt = attempts.progress(principal, legacy.active).prompt
        assert prompt is not None and prompt.phase == 2 and prompt.remaining == 12
        retried_miss = attempts.submit(principal, legacy.active, legacy.exercise_ids[0], 1, "0", uuid4())
        assert not retried_miss.created and retried_miss.attempt.id == legacy.attempt_id
        assert _finish(attempts, principal, legacy.active, resumed.exercise_ids) == numeric_attempts.Reward(11, 26, None)
        with engine.begin() as connection:
            assert parent_result.read(connection, family, legacy.skipped_document) == (None, True)
            assert economy.apply(connection, scope, prior_grant, "legacy-completed", lambda: NOW) == original

        one, created = starts.start(principal, uuid4(), "fresh")
        assert created and one.sequence == 2
        first = _verify_links(engine, one.id, {**dict.fromkeys(FIRST_TWELVE[:8], True), PROVEN: False})
        assert _finish(attempts, principal, one.id, one.exercise_ids) == numeric_attempts.Reward(11, 37, "mixed")
        with engine.connect() as connection:
            source = first_mission.sources(connection, family, KID, NOW).get("fresh")
            assert source is not None
            assert [page.receipt_id for page in source.pages if not page.used] == [*FIRST_TWELVE[8:], OVERFLOW]
        two, created = starts.start(principal, uuid4(), "fresh")
        assert created and two.sequence == 3
        second = _verify_links(engine, two.id, {
            PROVEN: False, **dict.fromkeys(FIRST_TWELVE[8:], True), OVERFLOW: True,
        })
        assert not first & second
        assert _finish(attempts, principal, two.id, two.exercise_ids) == numeric_attempts.Reward(11, 48, "mixed")
        with engine.begin() as connection:
            assert set(first_mission.sources(connection, family, KID, NOW)) == {"reinforcement"}
            result, _ = parent_result.read(connection, family, legacy.skipped_document)
            assert result is not None and result.mission_id == two.id
            family_data.erase(connection, family)
    finally:
        starts.close()
        attempts.close()
    print("PASS: F-012 legacy active retry and grant, ambiguous pooled links, exact overflow displacement and verified sources")
