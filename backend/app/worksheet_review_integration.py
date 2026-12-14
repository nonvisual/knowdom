from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from secrets import token_hex, token_urlsafe
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from pytest import MonkeyPatch
from sqlalchemy import Engine

from app.api import create_app
from app.family_data_integration import ERASE, EXPORT
from app.onboarding_integration import PATH as ONBOARDING
from app.onboarding_integration import PAYLOAD
from app.photo_extraction_integration import ScriptedAdapter
from app.photo_upload_integration import FIXTURE
from app.services.llm.provider import ModelProvider
from app.services.parent_auth import provision_local_parent
from app.services.photo_extraction import PhotoExtraction
from app.services.test_photo_sanitization import synthetic_photo
from app.test_api import bearer, login
from app.worksheet_review_routes import WorksheetReceipt


def verify_worksheet_review_postgres(engine: Engine) -> None:
    url = engine.url.render_as_string(hide_password=False)
    password = token_urlsafe()
    email, other_email = "review@example.test", "review-other@example.test"
    family = provision_local_parent(url, email, password)
    provision_local_parent(url, other_email, password)
    now = datetime.now(UTC)
    fixture = Path("docs/fixtures/m1-a4-single-error/extraction.v1.json").read_bytes()
    incomplete = b"""{
        "schema_version":"vision-extraction.v1","curriculum_id":"DE-BB",
        "taxonomy_version":"taxonomy/v0.1","coverage":"incomplete",
        "items":[],"issues":["missing_item"]
    }"""
    extraction = PhotoExtraction(engine, lambda: now)

    with MonkeyPatch.context() as config:
        config.setenv("KNOWDOM_DATABASE_URL", url)
        config.setenv("KNOWDOM_PARENT_AUTH_KEY", token_hex(32))
        config.setenv("KNOWDOM_SYNTHETIC_ONBOARDING", "1")
        with TestClient(create_app(auth_clock=lambda: now)) as client:
            owner = bearer(login(client, email, password).access_token)
            other = bearer(login(client, other_email, password).access_token)
            profile = client.post(ONBOARDING, json=PAYLOAD,
                                  headers={**owner, "Idempotency-Key": str(uuid4())})
            assert profile.status_code == 200
            kid = profile.json()["kid_id"]

            def upload(content: bytes) -> tuple[str, UUID]:
                result = client.post(f"/api/v1/kids/{kid}/documents", content=content, headers={
                    **owner, "Idempotency-Key": str(uuid4()), "Content-Type": "image/png",
                    "X-Photo-Attestation": "1",
                })
                assert result.status_code == 202
                result = result.json()
                return f"/api/v1/documents/{result['document_id']}", UUID(result["photo_id"])

            old_path, old_photo = upload(synthetic_photo((7, 8, 9)))
            key = {"Idempotency-Key": str(uuid4())}
            confirmation = {"draft_revision": 1}
            pending = client.get(old_path, headers=owner).json()
            assert pending["receipt"] is None and pending["draft"] is None
            assert client.get(old_path, headers=other).status_code == 404
            assert client.post(f"{old_path}/confirm", headers={**owner, **key},
                               json=confirmation).json() == {"code": "draft_not_confirmable"}
            extraction.process(family, old_photo, ModelProvider(ScriptedAdapter(lambda: incomplete)))
            assert client.get(old_path, headers=owner).json()["draft"]["coverage"] == "incomplete"
            assert client.post(f"{old_path}/confirm", headers={**owner, **key},
                               json=confirmation).json() == {"code": "draft_not_confirmable"}
            assert client.post(f"{old_path}/discard", headers={**owner, **key}).status_code == 200
            assert client.get(old_path, headers=owner).json()["receipt"] is None

            path, photo = upload(FIXTURE.read_bytes())
            extraction.process(family, photo, ModelProvider(ScriptedAdapter(lambda: fixture)))
            assert client.post(f"{path}/confirm", headers={**owner, **key},
                               json={"draft_revision": 2}).json() == {"code": "stale_draft"}

            def confirm(request_key: str) -> WorksheetReceipt:
                response = client.post(f"{path}/confirm", json=confirmation,
                                       headers={**owner, "Idempotency-Key": request_key})
                assert response.status_code == 200, response.text
                return WorksheetReceipt.model_validate_json(response.content)

            with ThreadPoolExecutor(max_workers=2) as pool:
                first = pool.submit(confirm, key["Idempotency-Key"])
                second = pool.submit(confirm, str(uuid4()))
                receipt = first.result(timeout=10)
                assert receipt == second.result(timeout=10)
            assert confirm(key["Idempotency-Key"]) == receipt
            assert client.post(f"{path}/confirm", headers={**owner, **key},
                               json={"draft_revision": 2}).json() == {"code": "idempotency_conflict"}
            assert client.post(f"{path}/discard", headers={**owner, "Idempotency-Key": str(uuid4())}
                               ).json() == {"code": "already_confirmed"}
            assert client.get(path, headers=owner).json()["receipt"] == receipt.model_dump(mode="json")
            assert client.get(path, headers=owner).json()["draft"] is None
            assert client.get(old_path, headers=owner).json()["receipt"] is None
            exported = client.post(EXPORT, headers=owner, json={"password": password}).json()
            assert [doc["receipt"]["id"] for doc in exported["documents"]
                    if doc["receipt"] is not None] == [str(receipt.receipt_id)]
            assert [entry["cause_type"] for entry in exported["ledger_entries"]] == ["starter"]

            expired_path, expired_photo = upload(synthetic_photo((42, 24, 2)))
            extraction.process(family, expired_photo, ModelProvider(ScriptedAdapter(lambda: fixture)))
            now += timedelta(hours=1)
            fresh_owner = bearer(login(client, email, password).access_token)
            assert client.get(expired_path, headers=fresh_owner).json()["draft"] is None
            assert client.post(f"{expired_path}/confirm", json=confirmation,
                               headers={**fresh_owner, "Idempotency-Key": str(uuid4())}).status_code == 410
            assert client.get(path, headers=fresh_owner).json()["receipt"] == receipt.model_dump(mode="json")
            assert client.post(ERASE, headers=fresh_owner, json={"password": password}).status_code == 204
            assert client.get(path, headers=fresh_owner).status_code == 401
            assert client.post(ERASE, headers=other, json={"password": password}).status_code == 401
    print("PASS: F-002 Postgres confirmation, scoped replay, retake, expiry and family erasure")
