from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from secrets import token_hex, token_urlsafe
from threading import Barrier
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from hypothesis import assume, given
from hypothesis import strategies as st
from pytest import MonkeyPatch
from sqlalchemy import update

from app.api import SessionTokens, create_app, current_principal
from app.repositories.database import make_engine
from app.repositories.parent_auth import Parent
from app.services.parent_auth import Principal, Role, provision_local_parent

LOGIN = "/api/v1/auth/login"
REFRESH = "/api/v1/auth/refresh"
LOGOUT = "/api/v1/auth/logout"


def family_path(family_id: UUID) -> str:
    return f"/api/v1/families/{family_id}"


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@given(st.uuids(), st.uuids(), st.uuids(), st.uuids(), st.sampled_from(list(Role)))
def test_pbt_010_role_and_two_family_scope(
    own: UUID, other: UUID, subject: UUID, session: UUID, role: Role
) -> None:
    assume(own != other)
    with MonkeyPatch.context() as config:
        config.delenv("KNOWDOM_PARENT_AUTH_KEY", raising=False)
        app = create_app()
        app.dependency_overrides[current_principal] = lambda: Principal(subject, own, role, session)
        with TestClient(app) as client:
            own_response = client.get(family_path(own))
            foreign_response = client.get(family_path(other))
        if role is Role.PARENT:
            assert own_response.status_code == 200
            assert own_response.json() == {"family_id": str(own)}
            assert foreign_response.status_code == 404
            assert foreign_response.json() == {"code": "not_found"}
        else:
            assert own_response.status_code == foreign_response.status_code == 403
            assert own_response.json() == foreign_response.json() == {"code": "forbidden"}


def login(client: TestClient, email: str, password: str) -> SessionTokens:
    response = client.post(LOGIN, json={"email": email, "password": password})
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    return SessionTokens.model_validate(response.json())


def test_auth_without_key_fails_closed(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.delenv("KNOWDOM_PARENT_AUTH_KEY", raising=False)
    with TestClient(create_app()) as client:
        response = client.post(LOGIN, json={"email": "parent@example.test", "password": token_urlsafe()})
        assert response.status_code == 401
        assert response.json() == {"code": "unauthorized"}


def test_f005_onboarding_disabled_by_default(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.delenv("KNOWDOM_SYNTHETIC_ONBOARDING", raising=False)
    with TestClient(create_app()) as client:
        response = client.get("/api/v1/parent/onboarding")
        assert response.status_code == 404 and response.json() == {"code": "not_found"}
        assert client.get("/api/v1/kid/session").status_code == 404


def verify_parent_auth_postgres(url: str) -> None:
    with MonkeyPatch.context() as config:
        config.setenv("KNOWDOM_DATABASE_URL", url)
        config.setenv("KNOWDOM_PARENT_AUTH_KEY", token_hex(32))
        _verify_parent_auth(url)
    print("PASS: parent auth API, two families, expiry, logout, restart and concurrent refresh")


def _verify_parent_auth(url: str) -> None:
    email = "parent-one@example.test"
    password = token_urlsafe()
    other_email = "parent-two@example.test"
    other_password = token_urlsafe()
    own = family_path(provision_local_parent(url, email, password))
    foreign = family_path(provision_local_parent(url, other_email, other_password))
    now = datetime(2026, 12, 13, tzinfo=UTC)
    started_at = now

    def clock() -> datetime:
        return now

    with TestClient(create_app(auth_clock=clock)) as client:
        unauthenticated = client.get(own)
        assert unauthenticated.status_code == 401
        assert unauthenticated.json() == {"code": "unauthorized"}
        wrong_password = client.post(LOGIN, json={"email": email, "password": other_password})
        unknown_parent = client.post(LOGIN, json={"email": "absent@example.test", "password": password})
        assert wrong_password.status_code == unknown_parent.status_code == 401
        assert wrong_password.json() == unknown_parent.json() == unauthenticated.json()
        malformed = client.post(LOGIN, json={"email": email, "password": [password]})
        assert malformed.status_code == 422 and malformed.json() == {"code": "invalid_request"}

        tokens = login(client, email.upper(), password)
        assert client.get(own, headers=bearer(tokens.access_token)).status_code == 200
        denied = client.get(foreign, headers=bearer(tokens.access_token))
        absent = client.get(family_path(uuid4()), headers=bearer(tokens.access_token))
        assert denied.status_code == absent.status_code == 404
        assert denied.json() == absent.json() == {"code": "not_found"}
        other = login(client, other_email, other_password)
        assert client.get(foreign, headers=bearer(other.access_token)).status_code == 200
        assert client.get(own, headers=bearer(other.access_token)).status_code == 404

    with TestClient(create_app(auth_clock=clock)) as client:
        assert client.get(own, headers=bearer(tokens.access_token)).status_code == 200
        prefix, payload, signature = tokens.access_token.split(".")
        flipped_signature = ("B" if signature[0] == "A" else "A") + signature[1:]
        tampered = f"{prefix}.{payload}.{flipped_signature}"
        assert client.get(own, headers=bearer(tampered)).status_code == 401
        assert client.get(own, headers=bearer(tokens.refresh_token)).status_code == 401
        assert client.post(REFRESH, json={"refresh_token": tokens.access_token}).status_code == 401

        now += timedelta(minutes=15)
        assert client.get(own, headers=bearer(tokens.access_token)).status_code == 401
        rotated = client.post(REFRESH, json={"refresh_token": tokens.refresh_token})
        assert rotated.status_code == 200
        updated = SessionTokens.model_validate(rotated.json())
        assert client.get(own, headers=bearer(updated.access_token)).status_code == 200
        assert client.post(REFRESH, json={"refresh_token": tokens.refresh_token}).status_code == 401
        assert client.get(own, headers=bearer(updated.access_token)).status_code == 401
        assert client.post(REFRESH, json={"refresh_token": updated.refresh_token}).status_code == 401

        logout = login(client, email, password)
        assert client.post(LOGOUT, headers=bearer(logout.access_token)).status_code == 204
        assert client.get(own, headers=bearer(logout.access_token)).status_code == 401
        assert client.post(REFRESH, json={"refresh_token": logout.refresh_token}).status_code == 401

        race = login(client, email, password)
        _verify_refresh_race(client, own, race.refresh_token)

        now = started_at + timedelta(days=7) - timedelta(seconds=1)
        rotated = client.post(REFRESH, json={"refresh_token": other.refresh_token})
        assert rotated.status_code == 200
        last = SessionTokens.model_validate(rotated.json())
        assert client.get(foreign, headers=bearer(last.access_token)).status_code == 200
        now += timedelta(seconds=1)
        assert client.get(foreign, headers=bearer(last.access_token)).status_code == 401
        assert client.post(REFRESH, json={"refresh_token": last.refresh_token}).status_code == 401

        _corrupt_password_hash(url, other_email)
        invalid_hash = client.post(LOGIN, json={"email": other_email, "password": other_password})
        assert invalid_hash.status_code == wrong_password.status_code
        assert invalid_hash.json() == wrong_password.json()


def _corrupt_password_hash(url: str, email: str) -> None:
    engine = make_engine(url)
    try:
        with engine.begin() as connection:
            connection.execute(
                update(Parent).where(Parent.email == email).values(password_hash="not-a-hash")
            )
    finally:
        engine.dispose()


def _verify_refresh_race(client: TestClient, own: str, token: str) -> None:
    barrier = Barrier(2, timeout=5)

    def rotate() -> tuple[int, SessionTokens | None]:
        barrier.wait()
        response = client.post(REFRESH, json={"refresh_token": token})
        result = SessionTokens.model_validate(response.json()) if response.status_code == 200 else None
        return response.status_code, result

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(rotate) for _ in range(2)]
        outcomes = [future.result(timeout=15) for future in futures]
    assert sorted(status for status, _ in outcomes) == [200, 401]
    winner = next(tokens for _, tokens in outcomes if tokens is not None)
    assert client.get(own, headers=bearer(winner.access_token)).status_code == 401
    assert client.post(REFRESH, json={"refresh_token": winner.refresh_token}).status_code == 401
