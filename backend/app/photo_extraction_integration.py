import subprocess
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import UUID, uuid4

from alembic import command
from hypothesis import example, given, seed, settings
from hypothesis import strategies as st
from sqlalchemy import Engine, column, func, select, table

from app.migrations import migrate, migration_config
from app.photo_upload_integration import BYTES, FIXTURE
from app.repositories import onboarding, photo_extraction, photo_upload
from app.repositories.database import lock_migrations
from app.services.llm.fake import FakeVisionAdapter
from app.services.llm.provider import (
    MAX_ATTEMPTS,
    ExtractionScope,
    ModelProvider,
    SanitizedPage,
    TransientProviderError,
)
from app.services.llm.schemas import ExtractedItem
from app.services.parent_auth import provision_local_parent
from app.services.photo_extraction import PhotoExtraction
from app.services.photo_sanitization import sanitize_photo
from app.test_cli import COMMAND, service, wait_for
from app.verification import DEFAULT_PROPERTY_SEED

DRAFTS = table("temporary_photo_drafts", column("document_id"), schema="public")
PHOTOS = table("photos", column("id"), column("status"), column("purge_at"), schema="public")
DOCUMENTS = table("documents", column("id"), column("status"), schema="public")


class ScriptedAdapter:
    def __init__(self, respond: Callable[[], bytes]) -> None:
        self.respond = respond
        self.repairs: list[bool] = []

    def extract(
        self, page: SanitizedPage, *, received_sha256: str, scope: ExtractionScope, repair: bool,
    ) -> bytes:
        self.repairs.append(repair)
        return self.respond()


def verify_photo_extraction_postgres(engine: Engine, env: dict[str, str]) -> None:
    url = engine.url.render_as_string(hide_password=False)
    family = provision_local_parent(url, "extraction@example.test", "synthetic-password")
    now = datetime.now(UTC)
    with engine.begin() as connection:
        profile = onboarding.create(connection, family, "amber-castle", 1, now)

    def upload(instant: datetime, *, enqueue: bool = False) -> photo_upload.UploadIdentity:
        received = FIXTURE.read_bytes()
        digest = sha256(received).hexdigest() if enqueue else sha256(uuid4().bytes).hexdigest()
        with engine.begin() as connection:
            identity = photo_upload.create_upload(
                connection, family, profile.kid_id, digest, instant, instant + timedelta(hours=1),
                "image/png", sanitize_photo(received, "image/png"),
            )
            if enqueue:
                photo_upload.enqueue_extraction(connection, family, identity.photo_id)
        return identity

    def read_work(photo: UUID) -> photo_extraction.PhotoWork:
        with engine.begin() as connection:
            work = photo_extraction.lock_photo(connection, family, photo)
            assert work is not None
            return work

    def notices(document: UUID) -> list[str]:
        with engine.connect() as connection:
            return [code for notice_document, code, _ in photo_extraction.list_notices(connection)
                    if notice_document == document]

    def counts(identity: photo_upload.UploadIdentity) -> tuple[int, int]:
        with engine.connect() as connection:
            row = connection.execute(select(
                select(func.count()).select_from(BYTES)
                .where(BYTES.c.photo_id == identity.photo_id).scalar_subquery(),
                select(func.count()).select_from(DRAFTS)
                .where(DRAFTS.c.document_id == identity.document_id).scalar_subquery(),
            )).one()
            return row[0], row[1]

    # Real queue worker and configured fake, with a temporary draft left live for the backup test.
    live = upload(now, enqueue=True)
    expired = upload(now - timedelta(hours=2), enqueue=False)
    worker = PhotoExtraction(engine, lambda: now)
    with service("worker", {**env, "KNOWDOM_VISION_PROVIDER": "fake"}):
        wait_for("the queued synthetic draft", lambda: worker.read_draft(family, live.photo_id)
                 is not None)
        wait_for("the retention sweep", lambda: notices(expired.document_id) == ["photo_expired"])
    assert counts(expired) == (0, 0)
    draft = worker.read_draft(family, live.photo_id)
    assert draft is not None
    item = draft.items[0]
    assert isinstance(item, ExtractedItem) and item.topic_id == "A4"
    assert notices(live.document_id) == ["photo_ready"]
    assert worker.read_draft(uuid4(), live.photo_id) is None

    started = now - timedelta(hours=4)
    golden_adapter = FakeVisionAdapter()
    golden = golden_adapter.extract(
        SanitizedPage("image/png", b"fixture"),
        received_sha256=sha256(FIXTURE.read_bytes()).hexdigest(),
        scope=ExtractionScope("DE-BB", "taxonomy/v0.1", {"A4": "A4"}), repair=False,
    )
    instant = started
    def clock() -> datetime:
        return instant

    worker = PhotoExtraction(engine, clock)

    @seed(DEFAULT_PROPERTY_SEED)
    @settings(max_examples=10, deadline=None)
    @given(st.integers(min_value=0, max_value=3600), st.integers(min_value=1, max_value=5))
    @example(elapsed_seconds=3600, replays=2)
    def expiry_pbt_007_024(elapsed_seconds: int, replays: int) -> None:
        nonlocal instant
        instant = started + timedelta(seconds=elapsed_seconds)
        identity = upload(started)
        deadline = started + timedelta(hours=1)
        adapter = ScriptedAdapter(lambda: golden)
        provider = ModelProvider(adapter)
        for _ in range(replays):
            worker.process(family, identity.photo_id, provider)
        assert adapter.repairs == ([False] if instant < deadline else [])
        assert read_work(identity.photo_id).expires_at == deadline
        assert counts(identity) == (1, int(instant < deadline))
        instant = deadline
        assert worker.read_draft(family, identity.photo_id) is None
        worker.process(family, identity.photo_id, provider)
        with ThreadPoolExecutor(max_workers=2) as pool:
            sweeps = [pool.submit(worker.sweep) for _ in range(2)]
            for sweep in sweeps:
                sweep.result(timeout=10)
        worker.process(family, identity.photo_id, provider)
        assert len(adapter.repairs) <= 1
        assert counts(identity) == (0, 0)
        assert read_work(identity.photo_id).status == "discarded"
        assert notices(identity.document_id).count("photo_expired") == 1

    expiry_pbt_007_024()

    for transient in (True, False):
        instant = started
        identity = upload(instant)

        def fail() -> bytes:
            if transient:
                raise TransientProviderError("synthetic transport failure")
            return b"malformed draft"

        bad = ScriptedAdapter(fail)
        worker.process(family, identity.photo_id, ModelProvider(bad))
        worker.process(family, identity.photo_id, ModelProvider(bad))
        assert bad.repairs == ([False] * MAX_ATTEMPTS if transient else [False, True, True])
        assert read_work(identity.photo_id).status == "extraction_failed"
        assert read_work(identity.photo_id).expires_at == started + timedelta(hours=1)
        assert counts(identity) == (1, 0)

    for retry in (True, False):
        instant = started
        identity = upload(instant)

        def stall() -> bytes:
            nonlocal instant
            instant = started + timedelta(hours=1)
            if retry:
                raise TransientProviderError("synthetic transport missed the deadline")
            return golden

        stalled = ScriptedAdapter(stall)
        worker.process(family, identity.photo_id, ModelProvider(stalled))
        worker.process(family, identity.photo_id, ModelProvider(stalled))
        assert stalled.repairs == [False]
        assert counts(identity) == (1, 0)
        worker.sweep()
        assert counts(identity) == (0, 0)
        assert notices(identity.document_id) == ["photo_expired"]

    for terminal, delay in (("confirmed", timedelta(hours=24)), ("discarded", timedelta(minutes=10))):
        instant = started
        identity = upload(instant)
        worker.process(family, identity.photo_id, ModelProvider(ScriptedAdapter(lambda: golden)))
        with engine.begin() as connection:
            # #37 owns the terminal transaction; simulate its recorded disposition.
            connection.execute(PHOTOS.update().where(PHOTOS.c.id == identity.photo_id)
                               .values(status=terminal, purge_at=started + delay))
            connection.execute(DOCUMENTS.update().where(DOCUMENTS.c.id == identity.document_id)
                               .values(status=terminal))
        instant = started + min(delay, timedelta(hours=1))
        worker.sweep()
        assert counts(identity) == (0, 0)
        assert read_work(identity.photo_id).status == terminal
        assert notices(identity.document_id) == ["photo_ready"]

    result = subprocess.run(
        [*COMMAND, "local-photo-inbox"], env=env, capture_output=True, text=True, check=True,
        timeout=15,
    )
    assert f"photo_ready {live.document_id}" in result.stdout
    assert "photo_expired" in result.stdout
    print("PASS: real fake worker, local inbox, PBT-007/024, fenced retries and terminal purge")


def verify_photo_retention_upgrade(engine: Engine) -> None:
    config = migration_config()
    url = engine.url.render_as_string(hide_password=False)
    family = provision_local_parent(url, "pre-upgrade@example.test", "synthetic-password")
    now = datetime.now(UTC)
    with engine.begin() as connection:
        lock_migrations(connection)
        config.attributes["connection"] = connection
        command.downgrade(config, "0007_photo_upload")
        kid = onboarding.create(connection, family, "amber-castle", 1, now).kid_id
        uploaded = now - timedelta(hours=2)
        identity = photo_upload.create_upload(
            connection, family, kid, sha256(FIXTURE.read_bytes()).hexdigest(),
            uploaded, uploaded + timedelta(days=7), "image/png",
            sanitize_photo(FIXTURE.read_bytes(), "image/png"),
        )
    migrate(url, "upgrade")
    with engine.begin() as connection:
        work = photo_extraction.lock_photo(connection, family, identity.photo_id)
        assert work is not None and work.expires_at == uploaded + timedelta(hours=1)
        assert not work.readable(now)
    PhotoExtraction(engine, lambda: now).sweep()
    with engine.begin() as connection:
        work = photo_extraction.lock_photo(connection, family, identity.photo_id)
        assert work is not None and work.status == "discarded" and work.purged
        assert connection.scalar(select(BYTES.c.photo_id)) is None
    print("PASS: migrating an existing seven-day upload enforces its original upload plus one hour")
