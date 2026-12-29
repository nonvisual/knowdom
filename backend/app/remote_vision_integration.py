import asyncio
import json
from base64 import b64decode
from datetime import UTC, datetime
from secrets import token_hex, token_urlsafe
from typing import Unpack
from unittest.mock import MagicMock
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator
from procrastinate import App
from procrastinate.app import WorkerOptions
from pytest import MonkeyPatch, raises
from sqlalchemy import Engine, MetaData, Table, select

from app.api import create_app
from app.photo_upload_integration import _onboard
from app.repositories import photo_extraction
from app.services.llm import ollama, remote_vision
from app.services.llm.provider import MAX_ATTEMPTS, ProviderUnavailable
from app.services.llm.worksheet_rows import Transcription
from app.services.parent_auth import provision_local_parent
from app.services.photo_extraction import PhotoExtraction
from app.services.photo_sanitization import sanitize_photo
from app.services.test_photo_sanitization import synthetic_photo
from app.test_api import bearer, login
from app.worker import run_worker

_ADDITION = {
    "kind": "arithmetic", "layout": "column", "printed_operator": "+", "blank_position": "result", "operands": [47, 28],
    "answer": "65", "mark": "incorrect",
}
_COMPARISON = {
    "kind": "compare_natural", "left": "23", "right": "24", "observed_sign": "<",
    "sign_status": "visible", "mark": "correct",
}
_FIRST = json.dumps({"rows": [
    _ADDITION, _COMPARISON,
    {**_ADDITION, "operands": [10, 23], "answer": "32"},
    {**_ADDITION, "operands": [16, 44]},
    {"kind": "excluded", "reason": "unsupported_layout"},
], "issues": []})
_SECOND = json.dumps({"rows": [
    _ADDITION, {**_COMPARISON, "mark": "incorrect"},
    {**_ADDITION, "operands": [10, 23], "answer": "33"},
    {"kind": "excluded", "reason": "unsupported_layout"},
], "issues": []})


def _wire_validator(schema: dict[str, object]) -> Draft202012Validator:
    def check(node: dict[str, object]) -> None:
        assert node.keys() <= {
            "type", "properties", "required", "additionalProperties", "$defs", "$ref",
            "items", "anyOf", "enum", "description", "title",
        }
        if node.get("type") == "object":
            properties = node["properties"]
            required = node["required"]
            assert isinstance(properties, dict) and isinstance(required, list)
            assert set(properties) == set(required) and node["additionalProperties"] is False
        for key in ("properties", "$defs"):
            children = node.get(key, {})
            assert isinstance(children, dict)
            for child in children.values():
                check(child)
        if "items" in node:
            items = node["items"]
            assert isinstance(items, dict)
            check(items)
        choices = node.get("anyOf", [])
        assert isinstance(choices, list)
        for choice in choices:
            check(choice)

    check(schema)
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def _completion(content: str | None) -> bytes:
    message = {"role": "assistant", "content": content}
    if content is None:
        message["refusal"] = "synthetic refusal"
    return json.dumps({
        "object": "chat.completion", "choices": [{"index": 0, "finish_reason": "stop", "message": message}],
    }).encode()


def _record_remote(
    config: MonkeyPatch, host: str, prefix: str, model: str, secret: str, image: bytes,
    outcomes: list[str | None | Exception | int],
) -> list[bool]:
    calls: list[bool] = []
    credential = f"{prefix.upper()}_TEST_VISION_KEY"
    for key, value in {
        "KNOWDOM_VISION_PROVIDER": "remote",
        "KNOWDOM_REMOTE_VISION_ENDPOINT": f"https://{host}/{prefix}/chat/completions",
        "KNOWDOM_REMOTE_VISION_MODEL": model,
        "KNOWDOM_REMOTE_VISION_SECRET_REF": credential,
        credential: secret,
    }.items():
        config.setenv(key, value)

    def connect(actual_host: str, *, timeout: float) -> MagicMock:
        assert actual_host == host and timeout > 0
        connection = MagicMock()

        def request(method: str, path: str, body: bytes, headers: dict[str, str]) -> None:
            assert method == "POST" and path == f"/{prefix}/chat/completions"
            assert headers["Authorization"] == f"Bearer {secret}"
            payload = json.loads(body)
            assert payload["model"] == model and payload["store"] is False
            parts = payload["messages"][1]["content"]
            data_url = parts[1]["image_url"]["url"]
            assert data_url.startswith("data:image/png;base64,")
            assert b64decode(data_url.split(",", 1)[1], validate=True) == image
            format_spec = payload["response_format"]["json_schema"]
            assert format_spec["strict"] is True
            validator = _wire_validator(format_spec["schema"])
            for sample in (_FIRST, _SECOND):
                validator.validate(json.loads(sample))
            calls.append("Recheck the extraction" in payload["messages"][0]["content"])
            outcome = outcomes.pop(0)
            if isinstance(outcome, Exception):
                raise outcome
            response = connection.getresponse.return_value.__enter__.return_value
            response.status = outcome if isinstance(outcome, int) else 200
            response.length = 0
            response.getheader.return_value = "identity"
            if not isinstance(outcome, int):
                response.read.return_value = _completion(outcome)

        connection.request.side_effect = request
        connection.close.side_effect = OSError("private close details")
        return connection

    config.setattr(remote_vision, "HTTPSConnection", connect)
    return calls


def _local_response(method: str, path: str, body: bytes | None = None, *, timeout: float = 5) -> bytes:
    model = "qwen3-vl:8b-instruct"
    if path == "/api/tags":
        return json.dumps({"models": [{"name": model, "digest": "a" * 64}]}).encode()
    if path == "/api/version":
        return b'{"version":"0.40.23"}'
    assert method == "POST" and path == "/api/chat" and body is not None
    return json.dumps({
        "model": model, "done": True, "done_reason": "stop",
        "message": {"role": "assistant", "content": _SECOND},
    }).encode()


def _replace_saved_draft(engine: Engine, document: str, payload: str) -> None:
    with engine.begin() as connection:
        drafts = Table("temporary_photo_drafts", MetaData(), autoload_with=connection, schema="public")
        connection.execute(drafts.update().where(drafts.c.document_id == UUID(document)).values(payload=json.loads(payload)))


def verify_remote_vision_postgres(engine: Engine) -> None:
    url = engine.url.set(drivername="postgresql").render_as_string(hide_password=False)
    email, password = "remote-vision@example.test", token_urlsafe()
    family = provision_local_parent(url, email, password)
    other_email = "remote-other@example.test"
    provision_local_parent(url, other_email, password)
    run = App.run_worker_async

    async def drain(app: App, **kwargs: Unpack[WorkerOptions]) -> None:
        kwargs["wait"] = False
        kwargs["install_signal_handlers"] = False
        await run(app, **kwargs)

    def work() -> None:
        asyncio.run(asyncio.wait_for(run_worker(url), timeout=20))

    with MonkeyPatch.context() as config:
        config.setattr(App, "run_worker_async", drain)
        for key, value in {
            "KNOWDOM_DATABASE_URL": url, "KNOWDOM_PARENT_AUTH_KEY": token_hex(32),
            "KNOWDOM_SYNTHETIC_ONBOARDING": "1", "KNOWDOM_OLLAMA_MODEL": "qwen3-vl:8b-instruct",
        }.items():
            config.setenv(key, value)
        now = datetime.now(UTC)
        with TestClient(create_app(auth_clock=lambda: now)) as client:
            owner, path = _onboard(client, email, password)

            def submit(content: bytes) -> dict[str, str]:
                result = client.post(path, headers={**owner, "Idempotency-Key": str(uuid4())}, content=content)
                assert result.status_code == 202
                return dict(result.json())

            def status(identity: dict[str, str]) -> str:
                with engine.begin() as connection:
                    job = photo_extraction.lock_photo(connection, family, UUID(identity["photo_id"]))
                    assert job is not None
                    return job.status

            def record(
                number: int, outcomes: list[str | None | Exception | int], *, secondary: bool = False,
            ) -> tuple[bytes, list[bool]]:
                received = synthetic_photo((number, 0, 0))
                sanitized = sanitize_photo(received, "image/png")
                assert received != sanitized
                calls = _record_remote(
                    config, "second.example" if secondary else "first.example",
                    "alt" if secondary else "v1", "vendor/second" if secondary else "vendor/first",
                    "second-key" if secondary else "first-key", sanitized, outcomes,
                )
                return received, calls

            def confirm(identity: dict[str, str]) -> None:
                document = f"/api/v1/documents/{identity['document_id']}"
                draft = client.get(document, headers=owner).json()["draft"]
                assert draft["coverage"] == "incomplete"
                assert [item.get("observed_answer") for item in draft["items"]] == ["65", None, None]
                assert draft["items"][1]["observed_mark"] == "uncertain"
                assert draft["items"][2]["kind"] == "excluded"
                response = client.post(f"{document}/confirm", headers={
                    **owner, "Idempotency-Key": str(uuid4()), "Content-Type": "application/json",
                }, json={"draft_revision": 1})
                assert response.status_code == 200, response.text
                ordinals = [item["ordinal"] for item in response.json()["confirmed_items"]]
                assert ordinals in ([1], [1, 2])

            upload, calls = record(1, [_FIRST, _SECOND])
            with raises(AssertionError):
                _wire_validator(Transcription.model_json_schema())
            config.setenv("KNOWDOM_REMOTE_VISION_ENDPOINT", "http://first.example/v1/chat/completions")
            with raises(ProviderUnavailable):
                work()
            rejected = client.post(path, headers={**owner, "Idempotency-Key": str(uuid4())}, content=b"invalid")
            assert rejected.status_code == 422
            assert not calls
            config.setenv("KNOWDOM_REMOTE_VISION_ENDPOINT", "https://first.example/v1/chat/completions")
            first = submit(upload)
            work()
            assert calls == [False, False]
            confirm(first)

            upload, calls = record(2, [None, "bad JSON", _FIRST, _SECOND], secondary=True)
            second = submit(upload)
            work()
            assert calls == [False, True, True, True]
            confirm(second)

            upload, calls = record(3, [TimeoutError("private timeout details")] * MAX_ATTEMPTS)
            timed_out = submit(upload)
            work()
            assert calls == [False] * MAX_ATTEMPTS and status(timed_out) == "extraction_failed"
            retry = f"/api/v1/documents/{timed_out['document_id']}/retry"
            _, calls = record(3, [_FIRST, _SECOND])
            assert client.post(retry).status_code == 401
            other = bearer(login(client, other_email, password).access_token)
            assert client.post(retry, headers=other).status_code == 404
            assert client.post(retry, headers=owner).status_code == 202
            assert client.post(retry, headers=owner).status_code == 409
            work()
            assert calls == [False, False]
            confirm(timed_out)
            assert client.post(retry, headers=owner).status_code == 409

            upload, calls = record(4, [400], secondary=True)
            rejected_contract = submit(upload)
            work()
            assert calls == [False] and status(rejected_contract) == "extraction_failed"
            rejected_path = f"/api/v1/documents/{rejected_contract['document_id']}"
            failed = client.get(rejected_path, headers=owner)
            assert failed.status_code == 200 and client.get(rejected_path, headers=other).status_code == 404
            assert (failed.json()["status"], failed.json()["photo_status"], failed.json()["draft"]) == (
                "pending", "extraction_failed", None,
            )

            config.setenv("KNOWDOM_VISION_PROVIDER", "local")
            local = MagicMock(side_effect=_local_response)
            config.setattr(ollama.LocalOllama, "_request", local)
            rollback = submit(synthetic_photo((5, 0, 0)))
            work()
            assert status(rollback) == "awaiting_parent_review"
            assert calls == [False]
            assert [call.args[1] for call in local.call_args_list] == [
                "/api/tags", "/api/version", "/api/chat", "/api/chat",
            ]
            rollback_path = f"/api/v1/documents/{rollback['document_id']}"
            saved = client.get(rollback_path, headers=owner).json()
            assert saved["draft"] is not None and saved["draft_revision"] == 1
            for bad_draft in (
                {**saved["draft"], "schema_version": "vision-extraction.future"},
                {**saved["draft"], "curriculum_id": "DE-BE"},
            ):
                _replace_saved_draft(engine, rollback["document_id"], json.dumps(bad_draft))
                read = client.get(rollback_path, headers=owner)
                assert read.status_code == 200 and client.get(rollback_path, headers=other).status_code == 404
                assert read.json()["draft"] is None and read.json()["draft_revision"] is None
                assert read.json()["topics"] == read.json()["usable"] == []
                assert read.json()["expires_at"] == saved["expires_at"]
                headers = {**owner, "Idempotency-Key": str(uuid4()), "Content-Type": "application/json"}
                confirm_bad = client.post(f"{rollback_path}/confirm", headers=headers, json={"draft_revision": 1})
                assert confirm_bad.status_code == 409 and confirm_bad.json() == {"code": "draft_not_confirmable"}, (
                    confirm_bad.status_code, confirm_bad.json().get("code"),
                )
                assert status(rollback) == "awaiting_parent_review"
            _replace_saved_draft(engine, rollback["document_id"], json.dumps(saved["draft"]))
            unreadable = submit(synthetic_photo((6, 0, 0)))
            work()
            unreadable_path = f"/api/v1/documents/{unreadable['document_id']}"
            _replace_saved_draft(engine, unreadable["document_id"], "{}")
            assert client.get(unreadable_path, headers=owner).json()["draft"] is None
            discard_headers = {**owner, "Idempotency-Key": str(uuid4())}
            assert client.post(f"{unreadable_path}/discard", headers=discard_headers).status_code == 200
            assert status(unreadable) == "discarded"

            now = datetime.fromisoformat(failed.json()["expires_at"])
            fresh_owner = bearer(login(client, email, password).access_token)
            assert client.post(f"{rejected_path}/retry", headers=fresh_owner).json() == {"code": "photo_expired"}
            assert status(rejected_contract) == "extraction_failed"
            unavailable = client.get(rejected_path, headers=fresh_owner).json()
            assert (unavailable["status"], unavailable["photo_status"], unavailable["draft"]) == (
                "discarded", "discarded", None,
            )
            expired_draft = client.get(rollback_path, headers=fresh_owner).json()
            assert (expired_draft["status"], expired_draft["draft"], expired_draft["draft_revision"]) == (
                "discarded", None, None,
            )
            assert status(rollback) == "awaiting_parent_review"
            with engine.connect() as connection:
                # The read must hide even valid payload that the worker has not swept yet.
                drafts = Table("temporary_photo_drafts", MetaData(), autoload_with=connection, schema="public")
                assert connection.scalar(select(drafts.c.payload).where(
                    drafts.c.document_id == UUID(rollback["document_id"]),
                )) == saved["draft"]
            first_path = f"/api/v1/documents/{first['document_id']}"
            retained_receipt = client.get(first_path, headers=fresh_owner).json()
            assert retained_receipt["status"] == "confirmed" and retained_receipt["receipt"] is not None
            # Reading an expired draft does not advance cleanup or make the photo reusable.
            assert status(rejected_contract) == "extraction_failed"
            PhotoExtraction(engine, lambda: now).sweep()
            assert status(rejected_contract) == "discarded"
            assert client.get(rejected_path, headers=fresh_owner).json()["status"] == "discarded"
    print("PASS: F-027 queued remote cutover, corroboration, bounded repair, egress and local rollback")
