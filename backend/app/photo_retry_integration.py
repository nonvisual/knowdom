from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from secrets import token_hex, token_urlsafe
from threading import Barrier
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from httpx2 import Response
from pytest import MonkeyPatch
from sqlalchemy import Engine, MetaData, Table, select

from app.api import create_app
from app.photo_extraction_integration import DRAFTS, ScriptedAdapter
from app.photo_upload_integration import BYTES, FIXTURE, _assert_photo, _onboard
from app.repositories import photo_extraction, photo_upload
from app.repositories.database import QUEUE_SCHEMA
from app.services.llm.provider import ModelProvider
from app.services.parent_auth import provision_local_parent
from app.services.photo_extraction import PhotoExtraction
from app.services.test_photo_sanitization import synthetic_photo
from app.test_api import bearer, login


def _upload_state(engine: Engine, family: UUID) -> dict[str, tuple[tuple[object, ...], ...]]:
    with engine.connect() as connection:
        metadata = MetaData()
        documents = Table("documents", metadata, autoload_with=connection, schema="public")
        photos = Table("photos", metadata, autoload_with=connection, schema="public")
        payloads = Table("temporary_photo_bytes", metadata, autoload_with=connection, schema="public")
        drafts = Table("temporary_photo_drafts", metadata, autoload_with=connection, schema="public")
        keys = Table("photo_upload_requests", metadata, autoload_with=connection, schema="public")
        jobs = Table("procrastinate_jobs", metadata, autoload_with=connection, schema=QUEUE_SCHEMA)
        document_scope = documents.c.family_id == family
        photo_scope = photos.c.family_id == family
        document_ids = select(documents.c.id).where(document_scope)
        photo_ids = select(photos.c.id).where(photo_scope)
        queries = {
            "documents": select(documents).where(document_scope).order_by(documents.c.id),
            "photos": select(photos).where(photo_scope).order_by(photos.c.id),
            "temporary bytes": select(payloads).where(payloads.c.photo_id.in_(photo_ids)).order_by(
                payloads.c.photo_id,
            ),
            "temporary drafts": select(drafts).where(drafts.c.document_id.in_(document_ids)).order_by(drafts.c.id),
            "upload requests": select(keys).where(keys.c.family_id == family).order_by(
                keys.c.parent_id, keys.c.request_key,
            ),
            "extraction queue": select(jobs).where(
                jobs.c.queue_name == photo_upload.EXTRACTION_QUEUE,
                jobs.c.args["family_id"].astext == str(family),
            ).order_by(jobs.c.id),
        }
        return {name: tuple(tuple(row) for row in connection.execute(query)) for name, query in queries.items()}


def verify_expired_photo_retry(engine: Engine) -> None:
    url = engine.url.render_as_string(hide_password=False)
    email, password = "expired-retry@example.test", token_urlsafe()
    family = provision_local_parent(url, email, password)
    instant = datetime(2026, 12, 14, tzinfo=UTC)
    deadline = instant + timedelta(hours=1)
    extraction = PhotoExtraction(engine, lambda: instant)
    received = FIXTURE.read_bytes()
    draft = Path("docs/fixtures/m1-a4-single-error/extraction.v1.json").read_bytes()
    with MonkeyPatch.context() as config:
        config.setenv("KNOWDOM_DATABASE_URL", url)
        config.setenv("KNOWDOM_PARENT_AUTH_KEY", token_hex(32))
        config.setenv("KNOWDOM_SYNTHETIC_ONBOARDING", "1")
        with TestClient(create_app(auth_clock=lambda: instant)) as client:
            owner, path = _onboard(client, email, password)

            def submit(key: str, content: bytes = received) -> Response:
                return client.post(path, headers={**owner, "Idempotency-Key": key}, content=content)

            original_key, duplicate_key = str(uuid4()), str(uuid4())
            original_response, duplicate_response = submit(original_key), submit(duplicate_key)
            assert (original_response.status_code, duplicate_response.status_code) == (202, 409)
            original = original_response.json()
            old_photo = UUID(original["photo_id"])
            old_path = f"/api/v1/documents/{original['document_id']}"
            replacement_response: Response | None = None

            def finish_late() -> bytes:
                nonlocal instant, owner, replacement_response
                instant = deadline
                owner = {**owner, **bearer(login(client, email, password).access_token)}
                too_early = submit(str(uuid4()))
                assert too_early.status_code == 409 and too_early.json() == duplicate_response.json()
                extraction.sweep()

                barrier = Barrier(2, timeout=5)

                def race() -> Response:
                    barrier.wait()
                    return submit(str(uuid4()))

                with ThreadPoolExecutor(max_workers=2) as pool:
                    contenders = [pool.submit(race) for _ in range(2)]
                    accepted, duplicate = sorted(
                        (contender.result(timeout=15) for contender in contenders),
                        key=lambda result: result.status_code,
                    )
                assert (accepted.status_code, duplicate.status_code) == (202, 409)
                replacement_response = accepted
                replacement = accepted.json()
                assert duplicate.json()["photo_id"] == replacement["photo_id"]
                assert replacement["document_id"] != original["document_id"]
                assert replacement["photo_id"] != original["photo_id"]
                return draft

            stale = ScriptedAdapter(finish_late)
            extraction.process(family, old_photo, ModelProvider(stale))
            extraction.process(family, old_photo, ModelProvider(stale))
            assert stale.repairs == [False]
            assert replacement_response is not None
            replacement = replacement_response.json()
            new_photo = UUID(replacement["photo_id"])
            _assert_photo(engine, family, new_photo, received, deadline)
            with engine.begin() as connection:
                old = photo_extraction.lock_photo(connection, family, old_photo)
                new = photo_extraction.lock_photo(connection, family, new_photo)
                assert old is not None and old.status == "discarded" and old.purged
                assert old.expires_at == deadline
                assert new is not None and new.status == "extraction_queued" and new.attempt == 0
                assert connection.scalar(select(BYTES.c.photo_id).where(BYTES.c.photo_id == old_photo)) is None
                assert connection.scalar(
                    select(DRAFTS.c.document_id).where(DRAFTS.c.document_id == old.document_id),
                ) is None
                assert [code for document, code, _ in photo_extraction.list_notices(connection)
                        if document == old.document_id] == ["photo_expired"]
            status = client.get(old_path, headers=owner).json()
            assert status["draft"] is None and status["receipt"] is None
            before = _upload_state(engine, family)
            for key, historical in ((original_key, original_response), (duplicate_key, duplicate_response)):
                replay = submit(key)
                assert (replay.status_code, replay.json()) == (historical.status_code, historical.json())
                for name, rows in _upload_state(engine, family).items():
                    assert rows == before[name], f"Replay of historical {historical.status_code} changed {name}"
                conflict = submit(key, synthetic_photo((0, 0, 0)))
                assert conflict.status_code == 409 and conflict.json() == {"code": "idempotency_conflict"}
                for name, rows in _upload_state(engine, family).items():
                    assert rows == before[name], f"Conflicting historical {historical.status_code} key changed {name}"
            print("PASS: F-001/F-026 historical 202 and 409 replays and key conflicts preserve scoped upload state")

            extraction.process(family, new_photo, ModelProvider(ScriptedAdapter(lambda: draft)))
            new_path = f"/api/v1/documents/{replacement['document_id']}"
            confirmed = client.post(f"{new_path}/confirm", headers={
                "Authorization": owner["Authorization"], "Idempotency-Key": str(uuid4()),
            }, json={"draft_revision": 1})
            assert confirmed.status_code == 200, confirmed.text
            assert confirmed.json()["document_id"] == replacement["document_id"]
            duplicate = submit(str(uuid4()))
            assert duplicate.status_code == 409 and duplicate.json()["photo_id"] == str(new_photo)
            instant = deadline + timedelta(hours=1)
            extraction.sweep()
            with engine.begin() as connection:
                work = photo_extraction.lock_photo(connection, family, new_photo)
                assert work is not None and work.status == "confirmed" and work.purged
                assert connection.scalar(select(BYTES.c.photo_id).where(BYTES.c.photo_id == new_photo)) is None
            owner = {**owner, **bearer(login(client, email, password).access_token)}
            after_purge = submit(str(uuid4()))
            assert (after_purge.status_code, after_purge.json()) == (409, duplicate.json())
    print("PASS: F-001/F-026 expiry sweep releases the hash; stale jobs and old keys retain original scope")
