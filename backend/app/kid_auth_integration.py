from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from secrets import randbelow, token_hex, token_urlsafe
from threading import Barrier
from uuid import uuid4

from fastapi.testclient import TestClient
from pytest import MonkeyPatch
from sqlalchemy import Engine, column, select, table

from app.api import create_app
from app.kid_routes import KID_COOKIE, TABLET_COOKIE
from app.onboarding_integration import PATH, PAYLOAD
from app.services.parent_auth import provision_local_parent
from app.test_api import bearer, family_path, login

ROOT = "/api/v1"
GUARD = {"X-Knowdom-Tablet": "1"}
COOKIE_ORIGIN = "https://tablet.test"


def verify_kid_auth_postgres(engine: Engine) -> None:
    url = engine.url.render_as_string(hide_password=False)
    key = token_hex(32)
    with MonkeyPatch.context() as config:
        config.setenv("KNOWDOM_DATABASE_URL", url)
        config.setenv("KNOWDOM_PARENT_AUTH_KEY", key)
        config.setenv("KNOWDOM_SYNTHETIC_ONBOARDING", "1")
        _verify_flow(engine, url)
    print("PASS: F-010 atomic pairing, PIN backoff, idle lock, next day, and role/family isolation")


def _verify_flow(engine: Engine, url: str) -> None:
    first, second = "tablet-one@example.test", "tablet-two@example.test"
    password = token_urlsafe()
    family = provision_local_parent(url, first, password)
    other_family = provision_local_parent(url, second, password)
    actual_pin = randbelow(10_000)
    pin = f"{actual_pin:04d}"
    wrong = f"{(actual_pin + 1) % 10_000:04d}"
    now = datetime(2026, 12, 14, tzinfo=UTC)

    def clock() -> datetime:
        return now

    app = create_app(auth_clock=clock)
    with (
        TestClient(app, base_url=COOKIE_ORIGIN) as parent,
        TestClient(app, base_url=COOKIE_ORIGIN) as tablet,
        TestClient(app, base_url=COOKIE_ORIGIN) as sibling,
    ):
        own, kid_id = _onboard(parent, first, password, pin)
        other, other_kid = _onboard(parent, second, password, pin)
        auth = table("kid_pin_auth", column("pin_hash"))
        with engine.connect() as connection:
            verifiers = connection.execute(select(auth.c.pin_hash)).scalars().all()
            assert len(verifiers) == 2 and verifiers[0] != verifiers[1]
            assert all(len(value) == 97 and value != pin for value in verifiers)
        stale = _code(parent, own)
        now += timedelta(minutes=10)
        assert _pair(tablet, stale) == 401
        replaced = _code(parent, bearer(login(parent, first, password).access_token))
        own = bearer(login(parent, first, password).access_token)
        valid = _code(parent, own)
        assert _pair(tablet, replaced) == _pair(tablet, token_urlsafe()) == 401
        assert tablet.post(f"{ROOT}/kid/tablet", json={"code": valid}).status_code == 403
        race = Barrier(2, timeout=5)

        def claim(client: TestClient) -> int:
            race.wait()
            return _pair(client, valid)

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = [pool.submit(claim, client) for client in (tablet, sibling)]
            outcomes = [result.result(timeout=10) for result in results]
        assert sorted(outcomes) == [204, 401]
        if outcomes[0] == 401:
            tablet, sibling = sibling, tablet
        assert _pair(sibling, valid) == 401
        assert _pair(sibling, _code(parent, own)) == 204
        assert _pair(parent, _code(parent, other)) == 204
        assert _unlock(parent, pin) == 200
        assert parent.get(f"{ROOT}/kid/session").json()["kid_id"] == other_kid

        for _ in range(4):
            assert _unlock(tablet, wrong) == 401
        assert _unlock(sibling, wrong) == 429
        assert _unlock(tablet, pin) == 429
        now += timedelta(seconds=30)
        assert _unlock(tablet, wrong) == 429
        now += timedelta(seconds=59)
        assert _unlock(tablet, pin) == 429
        now += timedelta(seconds=1)
        assert _unlock(tablet, pin) == 200
        assert tablet.get(f"{ROOT}/kid/session").json()["kid_id"] == kid_id
        for target in (family_path(family), family_path(other_family), PATH):
            assert tablet.get(target).status_code == 403
        assert tablet.post(f"{ROOT}/parent/tablet-pairing").status_code == 403
        tablet_digest = tablet.cookies[TABLET_COOKIE]
        kid_token = tablet.cookies[KID_COOKIE]
        sibling.cookies.set(KID_COOKIE, kid_token)
        assert sibling.get(f"{ROOT}/kid/session").json()["status"] == "locked"
        assert parent.post(f"{ROOT}/auth/refresh", json={"refresh_token": kid_token}).status_code == 401

        activity = f"{ROOT}/kid/activity"
        session = tablet.get(f"{ROOT}/kid/session").json()
        payload = {"session_id": session["session_id"]}
        assert tablet.post(activity, json=payload).status_code == 403
        assert sibling.post(activity, headers=GUARD, json=payload).json()["status"] == "locked"
        for _ in range(9):
            now += timedelta(minutes=25)
            active = tablet.post(activity, headers=GUARD, json=payload).json()
            assert active["status"] == "unlocked" and active["session_id"] == session["session_id"]
        now += timedelta(minutes=15)
        assert tablet.post(activity, headers=GUARD, json=payload).json()["status"] == "locked"
        assert tablet.get(f"{ROOT}/kid/session").json()["status"] == "locked"

        assert _unlock(tablet, wrong) == 401
        assert _unlock(tablet, pin) == 200
        now += timedelta(minutes=29)
        assert tablet.get(f"{ROOT}/kid/session").json()["status"] == "unlocked"
        assert tablet.post(activity, headers=GUARD, json=payload).json()["status"] == "locked"
        now += timedelta(minutes=1)
        assert tablet.get(f"{ROOT}/kid/session").json()["status"] == "locked"
        now += timedelta(days=1)
        assert _unlock(tablet, pin) == 200
        token = tablet.cookies[KID_COOKIE]
        with TestClient(create_app(auth_clock=clock), base_url=COOKIE_ORIGIN) as restarted:
            restarted.cookies.set(TABLET_COOKIE, tablet_digest)
            restarted.cookies.set(KID_COOKIE, token)
            assert restarted.get(f"{ROOT}/kid/session").json()["status"] == "unlocked"
            assert tablet.post(f"{ROOT}/kid/lock", headers=GUARD).status_code == 204
            assert restarted.get(f"{ROOT}/kid/session").json()["status"] == "locked"
        assert tablet.get(f"{ROOT}/kid/session").json()["status"] == "locked"
        now += timedelta(days=30)
        assert tablet.get(f"{ROOT}/kid/session").json()["status"] == "unpaired"


def _onboard(client: TestClient, email: str, password: str, pin: str) -> tuple[dict[str, str], str]:
    headers = bearer(login(client, email, password).access_token)
    saved = client.post(PATH, headers={**headers, "Idempotency-Key": str(uuid4())}, json=PAYLOAD)
    assert saved.status_code == 200
    assert client.put(f"{ROOT}/parent/kid-pin", headers=headers, json={"pin": "１２３４"}).status_code == 422
    assert client.put(f"{ROOT}/parent/kid-pin", headers=headers, json={"pin": pin}).status_code == 204
    assert client.put(f"{ROOT}/parent/kid-pin", headers=headers, json={"pin": pin}).status_code == 409
    return headers, str(saved.json()["kid_id"])


def _code(client: TestClient, auth: dict[str, str]) -> str:
    response = client.post(f"{ROOT}/parent/tablet-pairing", headers=auth)
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    return str(response.json()["code"])


def _pair(client: TestClient, code: str) -> int:
    return client.post(f"{ROOT}/kid/tablet", headers=GUARD, json={"code": code}).status_code


def _unlock(client: TestClient, pin: str) -> int:
    return client.post(f"{ROOT}/kid/unlock", headers=GUARD, json={"pin": pin}).status_code
