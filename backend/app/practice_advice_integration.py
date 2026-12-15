from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import Connection, Engine, MetaData, Table, select

from app.core.practice_advice import TopicMinutes, UsualTime, recommend
from app.progress_integration import _seed_a4_session, _seed_receipt
from app.repositories import onboarding, progress
from app.repositories.economy import BERLIN
from app.services.parent_auth import provision_local_parent
from app.services.progress import refresh


def _timing(connection: Connection, older: UUID, cross_midnight: UUID, stamp: datetime) -> None:
    metadata = MetaData()
    attempts, exercises = [
        Table(name, metadata, autoload_with=connection, schema="public")
        for name in ("mission_attempts", "mission_exercises")
    ]

    def update(mission: UUID, **values: int | datetime) -> None:
        ids = select(exercises.c.id).where(exercises.c.mission_id == mission)
        connection.execute(attempts.update().where(attempts.c.exercise_id.in_(ids)).values(**values))

    update(older, active_ms=20_000)
    update(cross_midnight, active_ms=30_000, submitted_at=stamp)
    before_midnight = select(exercises.c.id).where(
        exercises.c.mission_id == cross_midnight, exercises.c.ordinal % 2 == 1,
    )
    connection.execute(attempts.update().where(
        attempts.c.exercise_id.in_(before_midnight), attempts.c.phase == 1,
    ).values(active_ms=60_000, submitted_at=stamp - timedelta(minutes=2)))


def verify_practice_advice(engine: Engine) -> None:
    url = engine.url.render_as_string(hide_password=False)
    family = provision_local_parent(url, "practice-advice@example.test", "synthetic-password")
    midnight = datetime(2026, 6, 9, 22, 1, tzinfo=UTC)
    now = midnight + timedelta(hours=2, minutes=10)
    today = now.astimezone(BERLIN).date()
    confirmed_at = midnight - timedelta(days=5)
    settings = {"KNOWDOM_SUMMARY_PROVIDER": "templates"}
    with engine.begin() as connection:
        kid = onboarding.create(connection, family, "amber-castle", 1, confirmed_at).kid_id
        receipt = _seed_receipt(connection, family, kid, confirmed_at)
        _seed_a4_session(connection, kid, receipt, midnight - timedelta(days=3, hours=4), 3)
        older = _seed_a4_session(connection, kid, receipt, midnight - timedelta(days=2, hours=4), None)
        cross_midnight = _seed_a4_session(connection, kid, receipt, midnight, None)
        _timing(connection, older, cross_midnight, midnight)
        progress.schedule(connection, cross_midnight, midnight)
        newer = _seed_a4_session(connection, kid, receipt, now, 12)  # No timing; not in the older snapshot.

    # Starts are counted once on their own civil dates. Attempts spanning midnight give
    # 6 minutes on each date, without counting one retried exercise as two outcomes.
    assert refresh(engine, lambda: now, settings)
    with engine.begin() as connection:
        progress.schedule(connection, newer, now)
        pending = progress.read(connection, family, kid, "de", now)
        prior, = progress.archive(connection, family, kid, "de", now, 0).entries
        assert pending.updating and pending.through_mission_id == prior.mission_id == cross_midnight
        assert pending.observations == prior.observations
        advice = prior.advice
        assert advice is not None and pending.advice == advice
        assert advice.target_date == pending.tomorrow == today + timedelta(days=1)
        assert (advice.observed_days, advice.measured_days, advice.baseline_minutes) == (4, 3, 6)
        assert (advice.direction, advice.minutes, advice.focus) == ("more", 7, "A4")
        assert advice.topics == (TopicMinutes("A4", 4, 27, 12, 2), TopicMinutes("A2", 3, 9, 0, 0))
        assert advice.usual_time == UsualTime("evening", 3, 3, 3)
        assert not progress.archive(connection, family, kid, "en", now, 0).entries

    assert refresh(engine, lambda: now, settings)
    with engine.begin() as connection:
        current = progress.read(connection, family, kid, "de", now)
        latest, earlier = progress.archive(connection, family, kid, "de", now, 0).entries
        assert not current.updating and current.through_mission_id == latest.mission_id == newer
        assert latest.day == earlier.day == today and earlier == prior
        assert current.advice == latest.advice and latest.advice is not None
        assert latest.advice.target_date == advice.target_date and latest.advice.reason == "sparse"
        later = now + timedelta(days=1)
        stale = progress.read(connection, family, kid, "de", later)
        assert stale.updating and stale.advice is not None
        assert stale.advice == latest.advice and stale.tomorrow > stale.advice.target_date

    with engine.begin() as connection:
        assert progress.archive(connection, family, kid, "de", midnight + timedelta(hours=720), 0).entries == [latest]
        assert not progress.archive(connection, family, kid, "de", now + timedelta(hours=720), 0).entries
        job = progress.claim(connection, later)
        assert job is not None
    with engine.begin() as connection:
        progress.save(connection, job, [], recommend(job.day, []), job.lease + timedelta(microseconds=1))
        assert progress.read(connection, family, kid, "de", later).updating
        rows = Table("progress", MetaData(), autoload_with=connection, schema="public")
        connection.execute(rows.insert(), [
            {"mission_id": older, "locale": "de", "day": today - timedelta(days=offset),
             "created_at": now - timedelta(days=offset), "requested_at": now - timedelta(days=offset),
             "observations": []}
            for offset in range(1, 13)
        ])
        first_page = progress.archive(connection, family, kid, "de", later, 0)
        second_page = progress.archive(connection, family, kid, "de", later, 1)
        assert first_page.has_older and len(first_page.entries) == 12
        assert not second_page.has_older and len(second_page.entries) == 2
        assert second_page.entries[0].day < first_page.entries[-1].day

    locale_switch = job.lease + timedelta(microseconds=1)
    with engine.begin() as connection:
        assert progress.read(connection, family, kid, "en", locale_switch).updating
    assert refresh(engine, lambda: locale_switch, settings)
    assert refresh(engine, lambda: locale_switch, settings)
    with engine.begin() as connection:
        rolled, original, *_ = progress.archive(connection, family, kid, "de", locale_switch, 0).entries
        translated, = progress.archive(connection, family, kid, "en", locale_switch, 0).entries
        assert rolled.advice is None and translated.advice is None
        assert rolled.observations == translated.observations and rolled.observations
        assert original == latest
    print("PASS: F-003 advice uses complete Berlin submission days, source boundary and immutable dated history")
