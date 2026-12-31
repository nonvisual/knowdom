from concurrent.futures import ThreadPoolExecutor
from secrets import token_hex, token_urlsafe
from threading import Barrier
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from pytest import MonkeyPatch
from sqlalchemy import Connection, Engine, column, select, table

from app.api import create_app, current_principal
from app.core.economy.ledger import LedgerCommand, LedgerEntry, TreasuryScope
from app.determinism import Clock
from app.repositories import economy
from app.services.parent_auth import Principal, Role, provision_local_parent
from app.test_api import bearer, login

PATH = "/api/v1/parent/onboarding"
PAYLOAD = {"kingdom_name": "cloudwood", "consent": True, "consent_version": 1}


def verify_onboarding_postgres(engine: Engine) -> None:
    url = engine.url.render_as_string(hide_password=False)
    with MonkeyPatch.context() as config:
        config.setenv("KNOWDOM_DATABASE_URL", url)
        config.setenv("KNOWDOM_PARENT_AUTH_KEY", token_hex(32))
        config.setenv("KNOWDOM_SYNTHETIC_ONBOARDING", "1")
        _verify_flow(engine, url)
    print("PASS: F-005 onboarding rejection, rollback, concurrent replay, restart and family scope")


def _verify_flow(engine: Engine, url: str) -> None:
    email, other_email = "onboard-one@example.test", "onboard-two@example.test"
    password = token_urlsafe()
    family = provision_local_parent(url, email, password)
    provision_local_parent(url, other_email, password)
    request_key = str(uuid4())

    with TestClient(create_app(), raise_server_exceptions=False) as client:
        assert client.get(PATH).status_code == 401
        own = {**bearer(login(client, email, password).access_token), "Idempotency-Key": request_key}
        other = {
            **bearer(login(client, other_email, password).access_token),
            "Idempotency-Key": request_key,
        }
        for invalid in (
            {"kingdom_name": "cloudwood", "consent_version": 1},
            {**PAYLOAD, "consent": False},
            {**PAYLOAD, "consent": "true"},
            {**PAYLOAD, "consent_version": 2},
            {**PAYLOAD, "kingdom_name": "unlisted"},
            {**PAYLOAD, "family_id": str(family)},
        ):
            rejected = client.post(PATH, headers=own, json=invalid)
            assert rejected.status_code == 422 and rejected.json() == {"code": "invalid_request"}
        assert client.post(PATH, headers=bearer(login(client, email, password).access_token),
                           json=PAYLOAD).status_code == 422
        assert client.get(PATH, headers=own).json() == {"status": "pending"}
        assert _persisted_onboarding(engine, family) == []

        apply = economy.apply

        def fail_after_grant(
            connection: Connection, scope: TreasuryScope, command: LedgerCommand,
            key: str, clock: Clock,
        ) -> LedgerEntry:
            apply(connection, scope, command, key, clock)
            raise RuntimeError("Simulated failure before commit")

        with MonkeyPatch.context() as inject:
            inject.setattr(economy, "apply", fail_after_grant)
            assert client.post(PATH, headers=own, json=PAYLOAD).status_code == 500
        assert client.get(PATH, headers=own).json() == {"status": "pending"}
        assert _persisted_onboarding(engine, family) == []
        ledger = table("economy_entry", column("family_id"))
        with engine.connect() as connection:
            assert connection.execute(select(ledger).where(ledger.c.family_id == family)).first() is None

        barrier = Barrier(2, timeout=5)

        def submit(key: str) -> dict[str, object]:
            barrier.wait()
            response = client.post(PATH, headers={**own, "Idempotency-Key": key}, json=PAYLOAD)
            assert response.status_code == 200
            result: dict[str, object] = response.json()
            return result

        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(submit, request_key)
            second = pool.submit(submit, str(uuid4()))
            committed = first.result(timeout=15)
            assert committed == second.result(timeout=15)
        assert committed["status"] == "photo_prompt" and committed["kingdom_name"] == "cloudwood"
        assert committed["consent_version"] == 1
        assert client.post(PATH, headers=own, json=PAYLOAD).json() == committed
        changed = client.post(PATH, headers=own, json={**PAYLOAD, "kingdom_name": "amber-castle"})
        assert changed.status_code == 409 and changed.json() == {"code": "idempotency_conflict"}

        assert client.get(PATH, headers=other).json() == {"status": "pending"}
        independent = client.post(PATH, headers=other, json={**PAYLOAD, "kingdom_name": "silver-grove"})
        assert independent.status_code == 200
        assert independent.json()["kid_id"] != committed["kid_id"]

    with TestClient(create_app()) as restarted:
        assert restarted.get(PATH, headers=own).json() == committed
        assert restarted.get(PATH, headers=other).json() == independent.json()
    app = create_app()
    app.dependency_overrides[current_principal] = lambda: Principal(uuid4(), family, Role.KID, uuid4())
    with TestClient(app) as kid:
        assert kid.get(PATH).status_code == 403
        assert kid.post(PATH, headers={"Idempotency-Key": request_key}, json=PAYLOAD).status_code == 403
    assert _persisted_onboarding(engine, family) == [
        ("cloudwood", 1, "parent_checkbox", "starter", 5, 5, 5),
    ]


def _persisted_onboarding(engine: Engine, family: UUID) -> list[tuple[object, ...]]:
    kids = table("kids", column("family_id"), column("id"), column("kingdom_name"))
    consents = table("consent_records", column("kid_id"), column("version"), column("method"))
    ledger = table(
        "economy_entry", column("family_id"), column("kid_id"), column("cause_type"),
        column("amount"), column("balance_after"), column("reward_policy_version"),
    )
    with engine.connect() as connection:
        rows = connection.execute(
            select(kids.c.kingdom_name, consents.c.version, consents.c.method, ledger.c.cause_type,
                   ledger.c.amount, ledger.c.balance_after, ledger.c.reward_policy_version)
            .select_from(kids.outerjoin(consents, consents.c.kid_id == kids.c.id).outerjoin(
                ledger, (ledger.c.family_id == kids.c.family_id) & (ledger.c.kid_id == kids.c.id),
            ))
            .where(kids.c.family_id == family)
        )
        return [tuple(row) for row in rows]
