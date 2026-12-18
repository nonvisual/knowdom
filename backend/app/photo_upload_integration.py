import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from secrets import token_hex, token_urlsafe
from threading import Barrier
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from httpx2 import Response
from hypothesis import example, given, seed, settings
from hypothesis import strategies as st
from PIL import Image
from pytest import MonkeyPatch
from sqlalchemy import Connection, Engine, MetaData, Table, column, func, select, table

from app.api import create_app, current_principal
from app.cli import compose_command
from app.onboarding_integration import PATH as ONBOARDING
from app.onboarding_integration import PAYLOAD
from app.repositories import photo_upload, teacher_pool
from app.repositories.database import QUEUE_SCHEMA, make_engine
from app.services.parent_auth import Principal, Role, provision_local_parent
from app.services.test_photo_sanitization import synthetic_photo
from app.test_api import bearer, login
from app.verification import DEFAULT_PROPERTY_SEED

FIXTURE = Path("docs/fixtures/m1-a4-single-error/worksheet.png")
PHOTO = table(
    "photos", column("id"), column("family_id"), column("received_sha256"),
    column("uploaded_at"), column("expires_at"), schema="public",
)
BYTES = table(
    "temporary_photo_bytes", column("photo_id"), column("content"), schema="public",
)
JOB = table(
    "procrastinate_jobs", column("queue_name"), column("task_name"), column("args"),
    schema=QUEUE_SCHEMA,
)


def verify_photo_upload_postgres(engine: Engine) -> None:
    url = engine.url.render_as_string(hide_password=False)
    parent_email, other_email, password = "upload@example.test", "other-upload@example.test", token_urlsafe()
    family = provision_local_parent(url, parent_email, password)
    provision_local_parent(url, other_email, password)
    now = datetime(2026, 12, 14, tzinfo=UTC)
    with MonkeyPatch.context() as config:
        config.setenv("KNOWDOM_DATABASE_URL", url)
        config.setenv("KNOWDOM_PARENT_AUTH_KEY", token_hex(32))
        config.setenv("KNOWDOM_SYNTHETIC_ONBOARDING", "1")
        app = create_app(auth_clock=lambda: now)
        with TestClient(app, raise_server_exceptions=False) as client:
            owner, path = _onboard(client, parent_email, password)
            other, other_path = _onboard(client, other_email, password)
            upload_key = str(uuid4())
            received = FIXTURE.read_bytes()

            def submit(key: str = upload_key, content: bytes = received) -> Response:
                return client.post(path, headers={**owner, "Idempotency-Key": key}, content=content)

            rejected = client.post(path, content=received)
            assert rejected.status_code == 401
            wrong_family = client.post(path, headers={**other, "Idempotency-Key": upload_key}, content=received)
            absent = client.post(
                f"/api/v1/kids/{uuid4()}/documents",
                headers={**other, "Idempotency-Key": upload_key}, content=received,
            )
            assert wrong_family.status_code == absent.status_code == 404
            assert wrong_family.json() == absent.json() == {"code": "not_found"}
            missing = client.post(
                path, headers={**bearer(login(client, parent_email, password).access_token),
                               "Content-Type": "image/png", "Idempotency-Key": upload_key},
                content=received,
            )
            for invalid in (missing, submit(content=b"not an image")):
                assert invalid.status_code == 422 and invalid.json() == {"code": "unsafe_or_invalid_photo"}
            app.dependency_overrides[current_principal] = lambda: Principal(uuid4(), family, Role.KID, uuid4())
            try:
                assert submit().status_code == 403
            finally:
                app.dependency_overrides.clear()

            enqueue = photo_upload.enqueue_extraction

            def fail_after_enqueue(connection: Connection, scope: UUID, photo_id: UUID) -> None:
                enqueue(connection, scope, photo_id)
                raise RuntimeError("Simulated failure before upload commit")

            with MonkeyPatch.context() as inject:
                inject.setattr(photo_upload, "enqueue_extraction", fail_after_enqueue)
                assert submit().status_code == 500
            _assert_empty(engine)

            barrier = Barrier(2, timeout=5)

            def race(key: str) -> Response:
                barrier.wait()
                return submit(key)

            other_key = str(uuid4())
            with ThreadPoolExecutor(max_workers=2) as pool:
                first = pool.submit(race, upload_key)
                second = pool.submit(race, other_key)
                results = {upload_key: first.result(timeout=15), other_key: second.result(timeout=15)}
            assert sorted(result.status_code for result in results.values()) == [202, 409]
            accepted_key = next(key for key, result in results.items() if result.status_code == 202)
            accepted = results[accepted_key].json()
            assert accepted["status"] == "extraction_queued"
            accepted_id = UUID(accepted["photo_id"])
            original_time = now
            now += timedelta(minutes=3)
            assert submit(accepted_key).json() == accepted
            duplicate = submit(str(uuid4()))
            assert duplicate.status_code == 409 and duplicate.json() == {
                "code": "duplicate_photo", "document_id": accepted["document_id"],
                "photo_id": accepted["photo_id"],
            }
            conflict = submit(accepted_key, synthetic_photo((0, 0, 0)))
            assert conflict.status_code == 409 and conflict.json() == {"code": "idempotency_conflict"}
            _assert_photo(engine, family, accepted_id, received, original_time)
            with engine.connect() as connection:
                assert connection.scalar(select(func.count()).select_from(PHOTO)) == 1
                assert connection.scalar(select(func.count()).select_from(BYTES)) == 1
                assert connection.scalar(select(func.count()).select_from(JOB)) == 1

            independent = client.post(
                other_path, headers={**other, "Idempotency-Key": accepted_key}, content=received,
            )
            assert independent.status_code == 202 and independent.json()["photo_id"] != str(accepted_id)
            _verify_pbt_007(client, engine, family, path, owner, now)
    print("PASS: F-001/F-026 Postgres scope, rollback, concurrent duplicate, PBT-007 and sanitized bytes")


def _onboard(client: TestClient, email: str, password: str) -> tuple[dict[str, str], str]:
    auth = bearer(login(client, email, password).access_token)
    onboarding = client.post(ONBOARDING, headers={**auth, "Idempotency-Key": str(uuid4())}, json=PAYLOAD)
    assert onboarding.status_code == 200
    path = f"/api/v1/kids/{onboarding.json()['kid_id']}/documents"
    return {**auth, "X-Photo-Attestation": "1", "Content-Type": "image/png"}, path


def _assert_empty(engine: Engine) -> None:
    with engine.connect() as connection:
        for relation in (PHOTO, BYTES, JOB, table("documents"), table("photo_upload_requests")):
            assert connection.scalar(select(func.count()).select_from(relation)) == 0


def _assert_photo(
    engine: Engine, family: UUID, photo_id: UUID, received: bytes, uploaded_at: datetime,
) -> None:
    with engine.connect() as connection:
        row = connection.execute(select(PHOTO).where(PHOTO.c.id == photo_id)).one()
        assert row.family_id == family and row.received_sha256 == sha256(received).hexdigest()
        assert row.uploaded_at == uploaded_at and row.expires_at == uploaded_at + timedelta(hours=1)
        content = connection.execute(
            select(BYTES.c.content).where(BYTES.c.photo_id == photo_id)
        ).scalar_one()
        with Image.open(BytesIO(content)) as stored:
            assert not stored.getexif()
        jobs = connection.execute(select(JOB).where(JOB.c.queue_name == photo_upload.EXTRACTION_QUEUE))
        assert [job.task_name for job in jobs if job.args.get("photo_id") == str(photo_id)] == [
            photo_upload.EXTRACTION_TASK
        ]


def _verify_pbt_007(
    client: TestClient, engine: Engine, family: UUID, path: str, headers: dict[str, str],
    uploaded_at: datetime,
) -> None:
    example_number = 0

    @seed(DEFAULT_PROPERTY_SEED)
    @settings(max_examples=8, deadline=None)
    @given(st.lists(st.sampled_from(("replay", "fresh", "discard")), min_size=1, max_size=8))
    @example(["fresh", "discard", "replay", "fresh", "discard", "fresh", "replay"])
    def replay_or_duplicate(operations: list[str]) -> None:
        nonlocal example_number
        example_number += 1
        content = synthetic_photo((example_number % 256, example_number // 256, 0))
        def post(request_key: str) -> Response:
            return client.post(path, headers={**headers, "Idempotency-Key": request_key}, content=content)

        history: dict[str, Response] = {}
        current: Response | None = None
        identities: set[str] = set()
        for operation in ["fresh", *operations]:
            if operation == "replay":
                for key, original in history.items():
                    replay = post(key)
                    assert (replay.status_code, replay.json()) == (original.status_code, original.json())
            elif operation == "discard":
                if current is None:
                    continue
                document = current.json()["document_id"]
                result = client.post(f"/api/v1/documents/{document}/discard", headers={
                    **headers, "Idempotency-Key": str(uuid4()),
                })
                assert result.status_code == 200 and result.json()["status"] == "discarded"
                current = None
            else:
                key = str(uuid4())
                result = post(key)
                history[key] = result
                photo_id = result.json()["photo_id"]
                if current is None:
                    assert result.status_code == 202 and photo_id not in identities
                    identities.add(photo_id)
                    current = result
                    _assert_photo(engine, family, UUID(photo_id), content, uploaded_at)
                else:
                    assert result.status_code == 409 and photo_id == current.json()["photo_id"]

    replay_or_duplicate()


def verify_photo_backup(
    source: Engine, source_env: dict[str, str], target: Engine, target_env: dict[str, str],
) -> None:
    with source.begin() as connection:
        kids = Table("kids", MetaData(), autoload_with=connection, schema="public")
        kid = connection.execute(select(kids.c.id).limit(1)).scalar_one()
        now = datetime.now(UTC)
        lease = uuid4()
        assert teacher_pool.claim(connection, kid, "fresh", "a" * 64, lease, now)
        assert teacher_pool.finish(connection, kid, lease, now, "a" * 32, '{"synthetic_backup_marker":true}')
    dump = subprocess.run(
        [sys.executable, "-m", "app.cli", "db", "backup"], env=source_env,
        stdout=subprocess.PIPE, check=True, timeout=30,
    ).stdout
    postgres = [*compose_command(), "exec", "-T", "postgres"]
    subprocess.run(
        [*postgres, "createdb", "--username=knowdom", "backup_restore"],
        env=target_env, check=True, timeout=30,
    )
    subprocess.run(
        [*postgres, "pg_restore", "--exit-on-error", "--username=knowdom", "--dbname=backup_restore"],
        input=dump, env=target_env, check=True, timeout=30,
    )
    restored = make_engine(target.url.set(database="backup_restore").render_as_string(hide_password=False))
    try:
        with restored.connect() as connection:
            assert connection.execute(select(PHOTO.c.id)).first() is not None
            assert connection.execute(select(JOB.c.task_name)).first() is not None
            assert connection.execute(select(BYTES.c.photo_id)).first() is None
            drafts = table("temporary_photo_drafts", column("document_id"), schema="public")
            assert connection.execute(select(drafts.c.document_id)).first() is None
            pool = table("teacher_pool", column("kid_id"), schema="public")
            assert connection.execute(select(pool.c.kid_id)).first() is None
    finally:
        restored.dispose()
    print("PASS: logical backup restored photo metadata and queue without temporary bytes, drafts, or prepared missions")
