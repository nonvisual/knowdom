"""Verify that the expanded PostgreSQL constraints preserve older teaching data."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from alembic import command
from pytest import raises
from sqlalchemy import Engine, MetaData, Table, select
from sqlalchemy.exc import IntegrityError

from app.core.curriculum import SkillId
from app.migrations import migration_config
from app.progress_integration import _seed_a4_session, _seed_receipt
from app.repositories import onboarding, practice_focus, topic_pause
from app.repositories.database import lock_migrations
from app.services.parent_auth import provision_local_parent
from app.topic_pause_migration_integration import _history

PRIOR = "0023_topic_pause"


def verify_curriculum_migration(engine: Engine) -> None:
    config = migration_config()
    url = engine.url.render_as_string(hide_password=False)
    family = provision_local_parent(url, "pre-curriculum@example.test", "synthetic-password")
    now = datetime(2026, 12, 27, 12, tzinfo=UTC)
    with engine.connect() as connection, connection.begin() as transaction:
        lock_migrations(connection)
        config.attributes["connection"] = connection
        command.downgrade(config, PRIOR)
        kid = onboarding.create(connection, family, "amber-castle", 1, now).kid_id
        receipt = _seed_receipt(connection, family, kid, now)
        saved = _seed_a4_session(connection, kid, receipt, now, None, sequence=1)
        meta = MetaData()
        receipts, exercises, pauses, focuses = (
            Table(name, meta, schema="public", autoload_with=connection)
            for name in ("worksheet_receipts", "mission_exercises", "topic_pauses", "practice_focus")
        )
        document = connection.execute(select(receipts.c.document_id).where(receipts.c.id == receipt)).scalar_one()
        exercise, new_exercise = connection.scalars(
            select(exercises.c.id).where(exercises.c.mission_id == saved)
            .order_by(exercises.c.ordinal).limit(2),
        ).all()
        due = now.date() + timedelta(days=14)
        focus = practice_focus.StoredFocus(document, 1, ("multiplication", "division"))
        practice_focus.save(connection, kid, focus)
        replay_key = uuid4()
        topic_pause.record(connection, kid, replay_key, "division", exercise, now, due)
        before = _history(connection, kid)
        with raises(IntegrityError, match="practice_focus_supported_topics"), connection.begin_nested():
            practice_focus.save(connection, kid, practice_focus.StoredFocus(document, 1, ("hundreds",)))
        with raises(IntegrityError, match="topic_pause_supported_topic"), connection.begin_nested():
            topic_pause.record(connection, kid, uuid4(), "hundreds", new_exercise, now, due)

        command.upgrade(config, "head")
        assert practice_focus.load(connection, family, kid) == (True, focus)
        assert topic_pause.load(connection, kid) == {"division": topic_pause.TopicPause(exercise, due)}
        assert topic_pause.replay(connection, kid, replay_key) == exercise
        assert _history(connection, kid) == before

        for invalid in (["rounding"], [], ["hundreds", "hundreds"], ["thousands", "comparison"], [None]):
            with raises(IntegrityError, match="practice_focus_supported_topics"), connection.begin_nested():
                connection.execute(focuses.update().where(focuses.c.kid_id == kid).values(topics=invalid))
        with raises(IntegrityError, match="topic_pause_supported_topic"), connection.begin_nested():
            connection.execute(pauses.update().where(pauses.c.kid_id == kid).values(topic="rounding"))

        # Each kind of new data independently prevents a lossy rollback.
        downgrade = "without losing lesson history or settings"
        with raises(RuntimeError, match=downgrade), connection.begin_nested():
            practice_focus.save(connection, kid, practice_focus.StoredFocus(
                document, 1, ("comparison", "hundreds", "thousands"),
            ))
            assert practice_focus.load(connection, family, kid)[1] != focus
            command.downgrade(config, PRIOR)
        for skill in ("comparison", "hundreds", "thousands"):
            with raises(RuntimeError, match=downgrade), connection.begin_nested():
                topic_pause.record(connection, kid, uuid4(), skill, new_exercise, now, due)
                assert topic_pause.load(connection, kid)[skill].exercise_id == new_exercise
                command.downgrade(config, PRIOR)
        with raises(RuntimeError, match=downgrade), connection.begin_nested():
            connection.execute(exercises.update().where(exercises.c.id == exercise).values(
                help_facts={"skill": "comparison", "example": [42, 47, -1]},
            ))
            command.downgrade(config, PRIOR)

        command.downgrade(config, PRIOR)
        assert practice_focus.load(connection, family, kid) == (True, focus)
        assert topic_pause.replay(connection, kid, replay_key) == exercise
        assert _history(connection, kid) == before
        command.upgrade(config, "head")
        assert topic_pause.load(connection, kid) == {"division": topic_pause.TopicPause(exercise, due)}
        assert _history(connection, kid) == before

        # #247: ensure 0024 data (including its object guide) survives both ways.
        expanded = "0024_curriculum_skills"
        command.downgrade(config, expanded)
        old_guide = {"skill": "comparison", "example": [42, 47, -1]}
        connection.execute(exercises.update().where(exercises.c.id == exercise).values(help_facts=old_guide))
        old_focus = practice_focus.StoredFocus(document, 1, ("division", "hundreds"))
        practice_focus.save(connection, kid, old_focus)
        new_skills: tuple[SkillId, ...] = ("addition", "subtraction", "tens")
        for new_skill in new_skills:
            with raises(IntegrityError, match="topic_pause_supported_topic"), connection.begin_nested():
                topic_pause.record(connection, kid, uuid4(), new_skill, new_exercise, now, due)
        command.upgrade(config, "head")
        for new_skill in new_skills:
            with raises(RuntimeError, match=downgrade), connection.begin_nested():
                topic_pause.record(connection, kid, uuid4(), new_skill, new_exercise, now, due)
                assert topic_pause.load(connection, kid)[new_skill].exercise_id == new_exercise
                command.downgrade(config, expanded)
        for invalid_new in (["subtraction", "addition"], ["tens", "tens"], ["addition", None]):
            with raises(IntegrityError, match="practice_focus_supported_topics"), connection.begin_nested():
                connection.execute(focuses.update().where(focuses.c.kid_id == kid).values(topics=invalid_new))
        with raises(RuntimeError, match=downgrade), connection.begin_nested():
            new_focus = practice_focus.StoredFocus(document, 1, ("hundreds", "addition", "subtraction"))
            practice_focus.save(connection, kid, new_focus)
            assert practice_focus.load(connection, family, kid) == (True, new_focus)
            command.downgrade(config, expanded)
        for guide in ({"skill": "addition", "example": [38, 24, 62]},
                      {"skill": "subtraction", "example": [64, 28, 36]}, {"skill": "tens", "example": [10, 20, 30]}):
            with raises(RuntimeError, match=downgrade), connection.begin_nested():
                connection.execute(exercises.update().where(exercises.c.id == exercise).values(help_facts=guide))
                command.downgrade(config, expanded)
        with raises(RuntimeError, match=downgrade), connection.begin_nested():
            connection.execute(exercises.update().where(exercises.c.id == exercise).values(
                help_facts=None, parameters={"kind": "neighbouring_multiples", "target": 20, "step": 10},
            ))
            command.downgrade(config, expanded)
        command.downgrade(config, expanded)
        assert practice_focus.load(connection, family, kid) == (True, old_focus)
        assert topic_pause.replay(connection, kid, replay_key) == exercise
        assert connection.scalar(select(exercises.c.help_facts).where(exercises.c.id == exercise)) == old_guide
        command.upgrade(config, "head")
        assert topic_pause.load(connection, kid) == {"division": topic_pause.TopicPause(exercise, due)}
        transaction.rollback()
    print("PASS: #243 and #247 migrations preserve compatible history and guard focus, pauses and help")
