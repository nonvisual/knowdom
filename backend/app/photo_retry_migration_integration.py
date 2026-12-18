from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from alembic import command
from pytest import raises
from sqlalchemy import Connection, Engine, column, select, table
from sqlalchemy.exc import IntegrityError

from app.migrations import migration_config
from app.repositories import (
    onboarding,
    photo_extraction,
    photo_upload,
    worksheet_review,
)
from app.repositories.database import lock_migrations
from app.services.parent_auth import provision_local_parent

PRIOR = "0018_teacher_pool"
RETRY = "0019_discarded_photo_retry"
VERSION = table("alembic_version", column("version_num"), schema="public")
PARENTS = table("parents", column("id"), column("family_id"), schema="public")


def verify_photo_retry_migration(engine: Engine) -> None:
    config = migration_config()
    url = engine.url.render_as_string(hide_password=False)
    owner, other = (
        provision_local_parent(url, f"pre-photo-retry-{number}@example.test", "synthetic-password")
        for number in (1, 2)
    )
    now = datetime.now(UTC)
    digest, key = "a" * 64, uuid4()
    with engine.begin() as connection:
        lock_migrations(connection)
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
        command.downgrade(config, PRIOR)
        parent = connection.execute(select(PARENTS.c.id).where(PARENTS.c.family_id == owner)).scalar_one()
        kid, other_kid = (onboarding.create(connection, family, "amber-castle", 1, now).kid_id
                          for family in (owner, other))

        def create(db: Connection, family: UUID = owner, learner: UUID = kid) -> photo_upload.UploadIdentity:
            return photo_upload.create_upload(
                db, family, learner, digest, now, now + timedelta(hours=1),
                "image/png", b"synthetic temporary bytes",
            )

        old = create(connection)
        isolated = create(connection, other, other_kid)
        photo_upload.record_request(connection, owner, parent, key, old.photo_id, duplicate=False)
        worksheet_review.dispose(connection, owner, old.document_id, old.photo_id, "discarded", now)
        replay = photo_upload.UploadReplay(old, digest, False)

        def assert_history(db: Connection) -> None:
            assert photo_upload.find_replay(db, owner, parent, key) == replay
            retired = photo_extraction.lock_photo(db, owner, old.photo_id)
            assert retired is not None and retired.status == "discarded" and retired.purged
            assert retired.document_id == old.document_id and retired.expires_at == now + timedelta(hours=1)
            assert photo_upload.find_duplicate(db, other, digest) == isolated

        command.upgrade(config, "head")
        assert_history(connection)
        assert photo_upload.find_duplicate(connection, owner, digest) is None
        command.downgrade(config, PRIOR)
        assert_history(connection)
        with raises(IntegrityError, match="photos_family_id_received_sha256_key"), connection.begin_nested():
            create(connection)

        command.upgrade(config, "head")
        replacement = create(connection)
        assert photo_upload.find_duplicate(connection, owner, digest) == replacement
        with raises(IntegrityError, match="photos_reserved_family_digest"), connection.begin_nested():
            create(connection)
        with raises(IntegrityError, match="photos_reserved_family_digest"), connection.begin_nested():
            photo_extraction.set_status(connection, old.photo_id, "extraction_queued")

    with raises(RuntimeError, match="Cannot restore permanent photo uniqueness: retry history exists"):
        with engine.begin() as connection:
            lock_migrations(connection)
            config.attributes["connection"] = connection
            command.downgrade(config, PRIOR)

    with engine.begin() as connection:
        assert connection.scalar(select(VERSION.c.version_num)) == RETRY
        assert_history(connection)
        assert photo_upload.find_duplicate(connection, owner, digest) == replacement
        with raises(IntegrityError, match="photos_reserved_family_digest"), connection.begin_nested():
            create(connection)
    print("PASS: F-001 retry migration preserves historical IDs and family scope; unsafe rollback refused")
