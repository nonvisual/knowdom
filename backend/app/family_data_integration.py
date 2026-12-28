from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from secrets import token_hex, token_urlsafe
from threading import Event
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from pytest import MonkeyPatch
from sqlalchemy import ARRAY, Engine, MetaData, String, Table, cast, func, select

from app.api import create_app, current_principal
from app.onboarding_integration import PATH as ONBOARDING
from app.onboarding_integration import PAYLOAD
from app.photo_extraction_integration import ScriptedAdapter
from app.photo_upload_integration import FIXTURE
from app.repositories.database import QUEUE_SCHEMA
from app.services.llm.fake import FakeVisionAdapter
from app.services.llm.provider import ExtractionScope, ModelProvider, SanitizedPage
from app.services.parent_auth import Principal, Role, provision_local_parent
from app.services.photo_extraction import PhotoExtraction
from app.services.test_photo_sanitization import synthetic_photo
from app.test_api import bearer, login

EXPORT = "/api/v1/data/export"
ERASE = "/api/v1/data/delete"


def verify_family_data_postgres(engine: Engine) -> None:
    url = engine.url.render_as_string(hide_password=False)
    password, other_password = token_urlsafe(), token_urlsafe()
    email, other_email = "export@example.test", "retained@example.test"
    family = provision_local_parent(url, email, password)
    other_family = provision_local_parent(url, other_email, other_password)
    now = datetime.now(UTC)
    received = FIXTURE.read_bytes()
    digest = sha256(received).hexdigest()
    golden = FakeVisionAdapter().extract(
        SanitizedPage("image/png", received), received_sha256=digest, repair=False,
        scope=ExtractionScope("DE-BB", "taxonomy/v0.1", {"A4": "A4"}),
    )
    metadata = MetaData()
    jobs = Table("procrastinate_jobs", metadata, schema=QUEUE_SCHEMA, autoload_with=engine)
    workers = Table("procrastinate_workers", metadata, schema=QUEUE_SCHEMA, autoload_with=engine)
    extraction = PhotoExtraction(engine, lambda: now)

    with MonkeyPatch.context() as config:
        config.setenv("KNOWDOM_DATABASE_URL", url)
        config.setenv("KNOWDOM_PARENT_AUTH_KEY", token_hex(32))
        config.setenv("KNOWDOM_SYNTHETIC_ONBOARDING", "1")
        app = create_app(auth_clock=lambda: now)
        with TestClient(app) as client:
            owner_tokens = login(client, email, password)
            owner = bearer(owner_tokens.access_token)
            other = bearer(login(client, other_email, other_password).access_token)
            kid, document, photo = _seed(client, owner, received)
            other_kid, other_document, other_photo = _seed(client, other, received)
            extraction.process(other_family, other_photo, ModelProvider(ScriptedAdapter(lambda: golden)))
            assert extraction.read_draft(other_family, other_photo) is not None
            assert extraction.read_draft(family, other_photo) is None

            for path in (EXPORT, ERASE):
                assert client.post(path, json={"password": password}).status_code == 401
                assert client.post(path, headers=owner, json={"password": other_password}).status_code == 401
                assert client.post(path, headers=owner, json={
                    "password": password, "family_id": str(other_family),
                }).status_code == 422
            app.dependency_overrides[current_principal] = lambda: Principal(kid, family, Role.KID, uuid4())
            try:
                for path in (EXPORT, ERASE):
                    assert client.post(path, json={"password": password}).status_code == 403
            finally:
                app.dependency_overrides.clear()

            exported = client.post(EXPORT, headers=owner, json={"password": password})
            assert exported.status_code == 200 and exported.headers["cache-control"] == "no-store"
            payload = exported.json()
            assert payload["family_id"] == str(family)
            assert [parent["email"] for parent in payload["parents"]] == [email]
            assert [row["id"] for row in payload["kids"]] == [str(kid)]
            assert payload["kids"][0]["consent"][0]["version"] == 1
            assert payload["kids"][0]["practice_routine"] == {"weekdays": list(range(1, 8)), "minutes": 10}
            assert [row["id"] for row in payload["documents"]] == [str(document)]
            assert [row["amount"] for row in payload["ledger_entries"]] == [100]
            assert other_email not in exported.text and str(other_kid) not in exported.text

            other_export = client.post(EXPORT, headers=other, json={"password": other_password})
            assert other_export.status_code == 200 and str(other_document) in other_export.text
            assert str(document) not in other_export.text
            assert "photo_ready" in other_export.text and "observed_answer" not in other_export.text
            assert digest not in other_export.text and "password_hash" not in other_export.text
            queued_document, queued_photo = _upload(
                client, owner, kid, synthetic_photo((0, 0, 0)),
            )

            with engine.begin() as connection:
                connection.execute(select(func.set_config("search_path", QUEUE_SCHEMA, True)))
                worker_id = connection.execute(
                    workers.insert().values(last_heartbeat=now).returning(workers.c.id),
                ).scalar_one()
                claimed = func.procrastinate_fetch_job_v2(
                    cast(["photo_extraction"], ARRAY(String)), worker_id,
                ).table_valued("id", "args")
                job_id, job_args = connection.execute(select(claimed.c.id, claimed.c.args)).one()
                assert job_args["photo_id"] == str(photo)

            entered, released = Event(), Event()

            def paused_provider() -> bytes:
                entered.set()
                assert released.wait(15), "Erasure did not release the extraction barrier"
                return golden

            adapter = ScriptedAdapter(paused_provider)
            with ThreadPoolExecutor(max_workers=1) as pool:
                running = pool.submit(extraction.process, family, photo, ModelProvider(adapter))
                try:
                    assert entered.wait(10), "Extraction did not enter the provider"
                    deleted = client.post(ERASE, headers=owner, json={"password": password})
                    assert deleted.status_code == 204
                    extraction.sweep()
                    with engine.connect() as connection:
                        erased_job = connection.execute(
                            select(jobs.c.args, jobs.c.lock, jobs.c.status).where(jobs.c.id == job_id),
                        ).one()
                        assert connection.execute(select(jobs).where(
                            func.jsonb_extract_path_text(jobs.c.args, "family_id") == str(family),
                        )).first() is None
                    assert erased_job == ({}, None, "doing")
                finally:
                    released.set()
                running.result(timeout=10)

            with engine.begin() as connection:
                connection.execute(select(func.set_config("search_path", QUEUE_SCHEMA, True)))
                connection.execute(select(func.procrastinate_finish_job_v1(
                    job_id, cast("succeeded", jobs.c.status.type), False,
                )))
            extraction.process(family, photo, ModelProvider(adapter))
            assert adapter.repairs == [False]
            assert client.post(ERASE, headers=owner, json={"password": password}).status_code == 401
            assert client.post(EXPORT, headers=owner, json={"password": password}).status_code == 401
            assert client.post("/api/v1/auth/refresh", json={
                "refresh_token": owner_tokens.refresh_token,
            }).status_code == 401
            now += timedelta(hours=1)
            assert extraction.read_draft(other_family, other_photo) is None
            extraction.sweep()
            with engine.connect() as connection:
                for name, key, value in (
                    ("families", "id", family), ("parents", "family_id", family),
                    ("kids", "id", kid), ("consent_records", "kid_id", kid),
                    ("economy_treasury", "family_id", family), ("economy_entry", "family_id", family),
                    ("economy_request", "family_id", family), ("documents", "id", document),
                    ("documents", "id", queued_document), ("photos", "id", queued_photo),
                    ("photos", "id", photo), ("temporary_photo_bytes", "photo_id", photo),
                    ("temporary_photo_drafts", "document_id", document),
                    ("local_photo_notices", "document_id", document),
                    ("photo_upload_requests", "family_id", family),
                ):
                    owned = Table(name, metadata, schema="public", autoload_with=connection)
                    assert connection.execute(select(owned).where(owned.c[key] == value)).first() is None
                assert connection.execute(select(jobs).where(jobs.c.id == job_id)).first() is None
                assert connection.execute(select(jobs).where(
                    func.jsonb_extract_path_text(jobs.c.args, "family_id") == str(other_family),
                )).first() is not None
            other = bearer(login(client, other_email, other_password).access_token)
            assert client.post(ERASE, headers=other, json={"password": other_password}).status_code == 204
            with engine.begin() as connection:
                connection.execute(workers.delete().where(workers.c.id == worker_id))
    print("PASS: F-009 scoped export and erasure racing a running extraction (PBT-024)")


def _seed(client: TestClient, headers: dict[str, str], received: bytes) -> tuple[UUID, UUID, UUID]:
    onboard = client.post(
        ONBOARDING, headers={**headers, "Idempotency-Key": str(uuid4())}, json=PAYLOAD,
    )
    assert onboard.status_code == 200
    kid = UUID(onboard.json()["kid_id"])
    document, photo = _upload(client, headers, kid, received)
    return kid, document, photo


def _upload(
    client: TestClient, headers: dict[str, str], kid: UUID, received: bytes,
) -> tuple[UUID, UUID]:
    upload = client.post(f"/api/v1/kids/{kid}/documents", content=received, headers={
        **headers, "Idempotency-Key": str(uuid4()), "Content-Type": "image/png",
        "X-Photo-Attestation": "1",
    })
    assert upload.status_code == 202
    return UUID(upload.json()["document_id"]), UUID(upload.json()["photo_id"])
