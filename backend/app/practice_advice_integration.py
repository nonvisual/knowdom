from datetime import UTC, datetime, timedelta
from secrets import token_hex, token_urlsafe
from uuid import UUID

from fastapi.testclient import TestClient
from pytest import MonkeyPatch
from sqlalchemy import Connection, Engine, MetaData, RowMapping, Table, select

from app.api import create_app
from app.core.economy.ledger import MissionGrant, StarterGrant, TreasuryScope
from app.core.practice_advice import TopicMinutes, UsualTime, recommend
from app.progress_integration import _seed_a4_session, _seed_receipt
from app.repositories import economy, onboarding, progress
from app.repositories.economy import BERLIN
from app.services.parent_auth import provision_local_parent
from app.services.progress import refresh
from app.test_api import bearer, login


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


def _practice_state(connection: Connection, kid: UUID) -> dict[str, list[RowMapping]]:
    metadata = MetaData()
    missions = Table("missions", metadata, autoload_with=connection, schema="public")
    exercises = Table("mission_exercises", metadata, autoload_with=connection, schema="public")
    attempts = Table("mission_attempts", metadata, autoload_with=connection, schema="public")
    mission_ids = select(missions.c.id).where(missions.c.kid_id == kid)
    exercise_ids = select(exercises.c.id).where(exercises.c.mission_id.in_(mission_ids))
    statements = [select(missions).where(missions.c.kid_id == kid),
                  select(exercises).where(exercises.c.mission_id.in_(mission_ids)),
                  select(attempts).where(attempts.c.exercise_id.in_(exercise_ids))]
    for name in ("mission_topic_reviews", "economy_entry", "economy_treasury", "economy_request"):
        table = Table(name, metadata, autoload_with=connection, schema="public")
        statements.append(select(table).where(table.c.kid_id == kid))
    return {table.name: list(connection.execute(stmt.order_by(*table.primary_key.columns)).mappings())
            for stmt in statements for table in stmt.get_final_froms() if isinstance(table, Table)}


def _seed_practice_state(connection: Connection, family: UUID, kid: UUID, mission: UUID, stamp: datetime) -> None:
    metadata = MetaData()
    exercises = Table("mission_exercises", metadata, autoload_with=connection, schema="public")
    attempts = Table("mission_attempts", metadata, autoload_with=connection, schema="public")
    reviews = Table("mission_topic_reviews", metadata, autoload_with=connection, schema="public")
    attempt = connection.execute(select(attempts.c.id).join(exercises).where(
        exercises.c.mission_id == mission, exercises.c.ordinal == 1, attempts.c.phase == 2,
    )).scalar_one()
    connection.execute(reviews.insert().values(
        kid_id=kid, curriculum_id="DE-BB", taxonomy_version="taxonomy/v0.1", topic_id="A4",
        review_date=stamp.astimezone(BERLIN).date(), attempt_id=attempt, rating="good",
    ))
    scope = TreasuryScope(family, kid)
    economy.apply(connection, scope, StarterGrant(), "synthetic-starter", lambda: stamp)
    economy.apply(connection, scope, MissionGrant(mission, 1, 6), "synthetic-mission", lambda: stamp)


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
        _seed_practice_state(connection, family, kid, cross_midnight, midnight)
        before_advice = _practice_state(connection, kid)
        assert len(before_advice) == 7 and all(before_advice.values())

    # Starts are counted once on their own civil dates. Attempts spanning midnight give
    # 6 minutes on each date, without counting one retried exercise as two outcomes.
    assert refresh(engine, lambda: now, settings)
    with engine.begin() as connection:
        assert _practice_state(connection, kid) == before_advice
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
    print("PASS: F-003 positive 7-minute advice refresh leaves missions, exercises, attempts, topic reviews and ledger unchanged")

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


def verify_resumed_practice_advice(engine: Engine) -> None:
    url = engine.url.render_as_string(hide_password=False)
    email, password = "resumed-advice@example.test", token_urlsafe()
    family = provision_local_parent(url, email, password)
    now = datetime(2026, 6, 9, 22, 1, tzinfo=UTC)
    today = now.astimezone(BERLIN).date()
    started = now - timedelta(days=31)
    practice_date = started.astimezone(BERLIN).date()
    settings = {"KNOWDOM_SUMMARY_PROVIDER": "templates"}
    with engine.begin() as connection:
        kid = onboarding.create(connection, family, "amber-castle", 1, started).kid_id
        receipt = _seed_receipt(connection, family, kid, started)
        mission = _seed_a4_session(connection, kid, receipt, now, 12)
        metadata = MetaData()
        missions, exercises, attempts = [
            Table(name, metadata, autoload_with=connection, schema="public")
            for name in ("missions", "mission_exercises", "mission_attempts")
        ]
        connection.execute(missions.update().where(missions.c.id == mission).values(
            practice_date=practice_date, started_at=started,
        ))
        for days_ago in range(3):
            ids = select(exercises.c.id).where(
                exercises.c.mission_id == mission, (exercises.c.ordinal - 1) // 4 == 2 - days_ago,
            )
            updated = connection.execute(attempts.update().where(attempts.c.exercise_id.in_(ids)).values(
                submitted_at=now - timedelta(days=days_ago), active_ms=90_000,
            ))
            assert updated.rowcount == 4
        progress.schedule(connection, mission, now)

    with MonkeyPatch.context() as config:
        config.setenv("KNOWDOM_DATABASE_URL", url)
        config.setenv("KNOWDOM_PARENT_AUTH_KEY", token_hex(32))
        config.setenv("KNOWDOM_SYNTHETIC_ONBOARDING", "1")
        with TestClient(create_app(auth_clock=lambda: now)) as client:
            owner = bearer(login(client, email, password).access_token)
            summary = f"/api/v1/documents/progress?kid_id={kid}&locale="
            archive = f"/api/v1/documents/progress-archive?kid_id={kid}&locale="
            assert client.get(summary + "de", headers=owner).raise_for_status().json()["updating"]
            assert client.get(summary + "en", headers=owner).raise_for_status().json()["updating"]
            assert refresh(engine, lambda: now, settings)
            assert refresh(engine, lambda: now, settings)
            for locale in ("de", "en"):
                live = client.get(summary + locale, headers=owner).raise_for_status().json()
                archived, = client.get(archive + locale, headers=owner).raise_for_status().json()["entries"]
                assert not live["updating"] and live["through_mission_id"] == archived["mission_id"] == str(mission)
                assert live["through_practice_date"] == practice_date.isoformat()
                assert live["observations"] == archived["observations"] == []
                advice = live["advice"]
                assert advice == archived["advice"] and archived["day"] == today.isoformat()
                assert advice["target_date"] == live["tomorrow"] == (today + timedelta(days=1)).isoformat()
                assert (advice["measured_days"], advice["reason"], advice["minutes"]) == (3, None, 6)
            assert not refresh(engine, lambda: now, settings)

            now += timedelta(days=1)
            owner = bearer(login(client, email, password).access_token)
            for locale in ("de", "en"):
                later = client.get(summary + locale, headers=owner).raise_for_status().json()
                assert not later["updating"] and later["advice"] is None and later["through_mission_id"] is None
                assert client.get(archive + locale, headers=owner).raise_for_status().json()["entries"] == [archived]
            assert not refresh(engine, lambda: now, settings)
    print("PASS: F-003 long-resumed completion supplies same-Berlin-day live and archive advice without redating")
