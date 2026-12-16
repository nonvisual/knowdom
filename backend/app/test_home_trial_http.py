import asyncio
import http.client
import os
import socket
import ssl
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api import create_app
from app.home_trial_http import make_server, trial_http
from app.home_trial_tls import (
    PHONE_BUNDLE,
    PHONE_CA,
    SERVER_CA,
    SERVER_CERT,
    SERVER_KEY,
    issue_trial_identity,
)

_HOST = "127.0.0.1:41234"
_UUID = "738d00d5-f050-4adf-9763-4f4a754a575d"
_MISSION = f"/api/v1/kid/missions/{_UUID}"
_CHILD_REQUESTS = [
    ("GET", "/api/v1/kid/session"),
    ("POST", "/api/v1/kid/tablet"),
    ("POST", "/api/v1/kid/unlock"),
    ("POST", "/api/v1/kid/lock"),
    ("GET", "/api/v1/kid/practice"),
    ("GET", "/api/v1/kid/treasury"),
    ("POST", "/api/v1/kid/missions"),
    ("GET", f"{_MISSION}/progress"),
    ("POST", f"{_MISSION}/exercises/{_UUID}/attempts"),
    ("POST", f"{_MISSION}/attempts/{_UUID}/dispute"),
]


@pytest.fixture
def trial_builds(tmp_path: Path) -> Path:
    for role in ("parent", "kid"):
        build = tmp_path / role
        (build / "assets").mkdir(parents=True)
        (build / "index.html").write_text(f"{role} app")
        (build / "assets" / f"{role}-chunk.js").write_text(f"{role} bundle")
        (build / "assets" / f"{role}-chunk.js.map").write_text("private source map")
    (tmp_path / "kid" / "assets" / "linked.js").symlink_to(tmp_path / "parent" / "assets" / "parent-chunk.js")
    return tmp_path


@pytest.fixture
def kid_http(trial_builds: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.delenv("KNOWDOM_PARENT_AUTH_KEY", raising=False)
    monkeypatch.delenv("KNOWDOM_SYNTHETIC_ONBOARDING", raising=False)
    return TestClient(
        trial_http(create_app(), host=_HOST, build=trial_builds / "kid", kid=True),
        base_url=f"https://{_HOST}",
    )


def test_f005_f010_f012_kid_only_exact_operation_pairs(kid_http: TestClient) -> None:
    for method, path in _CHILD_REQUESTS:
        allowed = kid_http.request(method, path, headers={"X-Knowdom-Tablet": "1"}, json={})
        assert allowed.status_code in {401, 404, 422}, (method, path)
        assert allowed.json()["code"] in {"not_found", "unauthorized", "invalid_request"}
        for wrong_method in {"GET", "HEAD", "OPTIONS", "POST", "PUT", "DELETE"} - {method}:
            denied = kid_http.request(wrong_method, path)
            assert denied.status_code == 404 and not denied.content, (wrong_method, path)
        for near_miss in (f"{path}/", f"{path}?unexpected=1", path.replace("/kid/", "/%6bid/")):
            denied = kid_http.request(method, near_miss, follow_redirects=False)
            assert denied.status_code == 404 and not denied.content, (method, near_miss)


def test_kid_listener_denies_parent_internal_and_unlisted_resources(kid_http: TestClient) -> None:
    for method, path in (
        ("GET", "/"), ("GET", "/kid/"), ("HEAD", "/kid"),
        ("GET", "/assets/parent-chunk.js"), ("GET", "/assets/kid-chunk.js.map"),
        ("GET", "/assets/linked.js"), ("GET", "/index.html"), ("GET", "/src/main.tsx"),
        ("GET", "/@vite/client"), ("GET", "/health"), ("GET", "/ready"),
        ("GET", "/docs"), ("GET", "/openapi.json"),
        ("POST", "/api/v1/auth/login"), ("POST", "/api/v1/auth/refresh"),
        ("GET", "/api/v1/parent/onboarding"), ("PUT", "/api/v1/parent/kid-pin"),
        ("POST", "/api/v1/parent/tablet-pairing"), ("POST", f"/api/v1/kids/{_UUID}/documents"),
        ("GET", f"/api/v1/families/{_UUID}"), ("GET", "/api/v1/kid/new-route"),
        ("GET", "/api/v1/kid/missions/not-a-uuid/progress"),
        ("POST", f"{_MISSION}/exercises/not-a-uuid/attempts"),
        ("POST", f"{_MISSION}/attempts/not-a-uuid/dispute"),
        ("GET", "/api/v1/kid%2fsession"), ("GET", "/api/v1//kid/session"),
    ):
        denied = kid_http.request(method, path, follow_redirects=False)
        assert denied.status_code == 404 and not denied.content, (method, path)
    assert kid_http.get("/kid?lang=en").text == "kid app"
    assert kid_http.get("/assets/kid-chunk.js").text == "kid bundle"


def test_trial_checks_host_origin_and_uses_cookie_only_child_auth(
    kid_http: TestClient, trial_builds: Path,
) -> None:
    for headers in (
        {"Host": "other.test"}, {"Origin": "http://127.0.0.1:41234"},
        {"Origin": "null"}, {"Authorization": "Bearer synthetic"},
    ):
        assert kid_http.get("/kid", headers=headers).status_code == 403
    assert kid_http.get("/kid", headers={"Origin": f"https://{_HOST}"}).status_code == 200
    with TestClient(
        trial_http(create_app(), host=_HOST, build=trial_builds / "parent", kid=False),
        base_url=f"http://{_HOST}",
    ) as parent:
        assert parent.get("/").text == "parent app"
        assert parent.get("/assets/parent-chunk.js").text == "parent bundle"
        assert parent.get("/assets/kid-chunk.js").status_code == 404
        assert parent.get("/", headers={"Host": "other.test"}).status_code == 403
        assert parent.post("/api/v1/auth/login", headers={"Origin": "https://other.test"}).status_code == 403
        assert parent.post("/api/v1/auth/login", json={}).json() == {"code": "unauthorized"}


def test_trial_real_mtls_rejects_missing_or_foreign_phone_identity(trial_builds: Path) -> None:
    second_trial = trial_builds / "other-trial"
    second_trial.mkdir()
    trusted = issue_trial_identity(trial_builds, "127.0.0.1")
    untrusted = issue_trial_identity(second_trial, "127.0.0.1")
    assert {path.name for path in second_trial.iterdir()} == {
        SERVER_CERT, SERVER_KEY, SERVER_CA, PHONE_CA, PHONE_BUNDLE,
    }

    def phone(root: Path, password: str) -> ssl.SSLContext:
        pem = root / "synthetic-identity.pem"
        subprocess.run(
            ["openssl", "pkcs12", "-in", str(root / PHONE_BUNDLE), "-nodes",
             "-passin", "env:TEST_PHONE_PASSWORD", "-out", str(pem)],
            env={**os.environ, "TEST_PHONE_PASSWORD": password}, check=True, capture_output=True,
        )
        context = ssl.create_default_context(cafile=str(trial_builds / SERVER_CA))
        context.load_cert_chain(pem)
        return context

    no_cert = ssl.create_default_context(cafile=str(trial_builds / SERVER_CA))
    server_only = ssl.create_default_context(cafile=str(trial_builds / SERVER_CA))
    server_only.load_cert_chain(trial_builds / SERVER_CERT, trial_builds / SERVER_KEY)
    authorized = phone(trial_builds, trusted)
    foreign = phone(second_trial, untrusted)
    no_server_trust = ssl.create_default_context(cafile=str(second_trial / SERVER_CA))

    def request(port: int, context: ssl.SSLContext) -> tuple[int, bytes]:
        conn = http.client.HTTPSConnection("127.0.0.1", port, context=context, timeout=5)
        try:
            conn.request("GET", "/kid")
            response = conn.getresponse()
            return response.status, response.read()
        finally:
            conn.close()

    async def verify() -> None:
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = int(listener.getsockname()[1])
            server = make_server(create_app(), listener, trial_builds / "kid", trial_builds, kid=True)
            task = asyncio.create_task(server.serve(sockets=[listener]))
            try:
                async with asyncio.timeout(5):
                    while not server.started:
                        if task.done():
                            await task
                            pytest.fail("TLS listener stopped before serving")
                        await asyncio.sleep(0.01)
                assert await asyncio.to_thread(request, port, authorized) == (200, b"kid app")
                for context in (no_cert, foreign, server_only, no_server_trust):
                    with pytest.raises((ssl.SSLError, ConnectionError)):
                        await asyncio.to_thread(request, port, context)
            finally:
                server.should_exit = True
                await task
            with pytest.raises(ConnectionRefusedError):
                socket.create_connection(("127.0.0.1", port), timeout=1)

    asyncio.run(verify())
