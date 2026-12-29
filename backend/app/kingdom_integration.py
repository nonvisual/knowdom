from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from secrets import randbelow, token_hex, token_urlsafe
from threading import Barrier, Event
from time import monotonic
from uuid import UUID, uuid4

from alembic import command
from fastapi.testclient import TestClient
from httpx2 import Response
from pytest import MonkeyPatch, raises
from sqlalchemy import Engine
from sqlalchemy.exc import IntegrityError

from app.api import create_app
from app.core.economy.ledger import (
    Compensation,
    MissionGrant,
    StarterGrant,
    TreasuryScope,
)
from app.family_data_integration import ERASE, EXPORT
from app.integration_support import isolated_stack
from app.kid_auth_integration import (
    COOKIE_ORIGIN,
    GUARD,
    _code,
    _onboard,
    _pair,
    _unlock,
)
from app.kid_routes import KID_COOKIE, TABLET_COOKIE
from app.kingdom_schema import KingdomMutation
from app.migrations import migrate, migration_config
from app.repositories import economy, economy_test_support, kingdom, onboarding
from app.repositories.database import lock_migrations, make_engine
from app.services.kid_auth import KidAuth
from app.services.kingdom import Kingdom, KingdomRejected
from app.services.parent_auth import provision_local_parent
from app.test_api import bearer, login

PATH = "/api/v1/kid/kingdom"
PRIOR = "0031_ember_rewards"


def _action(client: TestClient, action: str, value: str, key: UUID | None = None) -> Response:
    headers = {"Idempotency-Key": str(key)} if key is not None else {}
    return client.post(PATH, json={"action": action, "value": value}, headers=headers)


def _reject(response: Response, status: int, code: str) -> None:
    assert response.status_code == status and response.json() == {"code": code}


def verify_kingdom_migration(engine: Engine) -> None:
    config = migration_config()
    url = engine.url.render_as_string(hide_password=False)
    family = provision_local_parent(url, "pre-kingdom@example.test", token_urlsafe())
    now = datetime(2026, 12, 29, tzinfo=UTC)
    with engine.connect() as connection, connection.begin() as transaction:
        lock_migrations(connection)
        config.attributes["connection"] = connection
        command.downgrade(config, PRIOR)
        kid = onboarding.create(connection, family, "amber-castle", 1, now).kid_id
        scope = TreasuryScope(family, kid)
        for grant in (StarterGrant(), MissionGrant(uuid4(), 1, 0), Compensation(uuid4(), 9)):
            economy.apply(connection, scope, grant, str(uuid4()), lambda: now)
        before = economy_test_support.ledger_snapshot(connection, family)
        for _ in range(2):
            command.upgrade(config, "0032_kingdom")
            state = kingdom.snapshot(connection, scope)
            assert (state.balance, state.lessons, state.owned) == (106, 1, ())
            assert (state.color, state.introduced, state.goal, state.companion) == ("gold", False, None, "dragon")
            assert economy_test_support.ledger_snapshot(connection, family) == before
            command.downgrade(config, PRIOR)
            assert economy_test_support.ledger_snapshot(connection, family) == before
        transaction.rollback()
    print("PASS: kingdom schema round trip preserves pre-upgrade grants, requests and balances")


def verify_kingdom_postgres(engine: Engine) -> None:
    url = engine.url.render_as_string(hide_password=False)
    password = token_urlsafe()
    a, b = "kingdom-a@example.test", "kingdom-b@example.test"
    family = provision_local_parent(url, a, password)
    other_family = provision_local_parent(url, b, password)
    pin = f"{randbelow(10_000):04d}"
    signing_key = token_hex(32)
    now = datetime(2026, 12, 29, 10, tzinfo=UTC)

    def clock() -> datetime:
        return now

    with MonkeyPatch.context() as settings:
        settings.setenv("KNOWDOM_DATABASE_URL", url)
        settings.setenv("KNOWDOM_PARENT_AUTH_KEY", signing_key)
        settings.setenv("KNOWDOM_SYNTHETIC_ONBOARDING", "1")
        app = create_app(auth_clock=clock)
        with (
            TestClient(app, base_url=COOKIE_ORIGIN, raise_server_exceptions=False) as parent,
            TestClient(app, base_url=COOKIE_ORIGIN, raise_server_exceptions=False) as first,
            TestClient(app, base_url=COOKIE_ORIGIN) as second_device,
            TestClient(app, base_url=COOKIE_ORIGIN) as other,
        ):
            own, kid_id = _onboard(parent, a, password, pin)
            other_owner, other_kid = _onboard(parent, b, password, pin)
            _reject(first.get(PATH), 401, "unauthorized")
            _reject(_action(first, "color", "berry"), 401, "unauthorized")
            _reject(parent.get(PATH, headers=own), 403, "forbidden")
            _reject(parent.post(PATH, headers=own, json={"action": "color", "value": "berry"}), 403, "forbidden")
            for tablet, account in ((first, own), (second_device, own), (other, other_owner)):
                assert _pair(tablet, _code(parent, account)) == 204
                assert _unlock(tablet, pin) == 200

            initial = first.get(PATH)
            assert initial.headers["Cache-Control"] == "no-store"
            assert {k: v for k, v in initial.json().items() if k != "catalogue"} == {
                "balance": 100, "lessons": 0, "color": "gold", "introduced": False,
                "goal": None, "companion": "dragon", "owned": [],
            }
            assert [(item["item"], item["price"], item["requires"]) for item in initial.json()["catalogue"]] == [
                ("flowers", 5, None), ("banner", 10, None), ("bridge", 20, None), ("garden", 20, None),
                ("nest", 30, None), ("pond", 30, None), ("treehouse", 40, "bridge"), ("mill", 45, "bridge"),
                ("sanctuary", 55, "nest"), ("tower", 60, None), ("market", 65, None), ("castle", 120, "tower"),
            ]
            purchase_key = _verify_restorations(engine, first, second_device, other)
            _verify_committed_lessons(engine, second_device, TreasuryScope(family, UUID(kid_id)), now)
            _verify_competing_purchases(other)
            _verify_downgrade_refuses_loss(engine)
            assert _action(other, "color", "violet").json()["color"] == "violet"

            auth = KidAuth(url, bytes.fromhex(signing_key), clock)
            service = Kingdom(url, clock)
            try:
                tablet_token, session_token = first.cookies[TABLET_COOKIE], first.cookies[KID_COOKIE]
                principal = auth.status(tablet_token, session_token).principal
                assert principal is not None
                with raises(KingdomRejected, match="unauthorized"):
                    service.load(replace(principal, family_id=other_family))
                # The request authenticated before the tablet was locked; the
                # service must still reject the now-obsolete principal.
                assert first.post("/api/v1/kid/lock", headers=GUARD).status_code == 204
                with raises(KingdomRejected, match="unauthorized"):
                    service.load(principal)
                with raises(KingdomRejected, match="unauthorized"):
                    service.change(principal, KingdomMutation(action="buy", value="flowers"), uuid4())
            finally:
                service.close()
                auth.close()
            _reject(_action(first, "buy", "garden", purchase_key), 401, "unauthorized")
            now += timedelta(days=8)
            assert _unlock(first, pin) == 200
            replay = _action(first, "buy", "garden", purchase_key)
            assert replay.status_code == 200 and replay.json()["lessons"] == 1
            assert replay.json()["companion"] == "owl"
            assert _unlock(other, pin) == 200
            own = bearer(login(parent, a, password).access_token)
            other_owner = bearer(login(parent, b, password).access_token)
            _verify_privacy(engine, parent, first, other, own, other_owner, password, family, other_kid)
    print("PASS: real kingdom reads, retries, choices, races, rollback, session fencing, export and erasure")


def _verify_restorations(engine: Engine, first: TestClient, second: TestClient, other: TestClient) -> UUID:
    key = uuid4()
    assert _action(first, "goal", "treehouse").json()["goal"] == "treehouse"
    assert _action(first, "color", "ocean").json()["color"] == "ocean"
    assert _action(first, "introduce", "").json()["introduced"]
    _reject(_action(first, "buy", "garden"), 422, "invalid_request")
    _reject(_action(first, "color", "free text"), 422, "invalid_request")
    _reject(_action(first, "introduce", "dragon"), 422, "invalid_request")
    _reject(_action(first, "buy", "treehouse", key), 409, "item_locked")
    _reject(_action(first, "companion", "fox"), 409, "companion_locked")
    _reject(first.post(PATH, json={"action": "buy", "value": "garden", "price": 0}), 422, "invalid_request")
    _verify_atomic_rollback(engine, first, second)
    # Pretend the first response was lost. Retry on the second, independently paired tablet.
    assert _action(first, "buy", "garden", key).status_code == 200
    rested = _action(second, "buy", "garden", key)
    assert rested.headers["Cache-Control"] == "no-store"
    assert rested.json()["balance"] == 80 and rested.json()["owned"] == ["garden"]
    assert rested.json()["goal"] == "treehouse" and rested.json()["introduced"] and rested.json()["color"] == "ocean"
    assert other.get(PATH).json()["balance"] == 100 and other.get(PATH).json()["owned"] == []
    _reject(_action(second, "buy", "garden", uuid4()), 409, "already_owned")
    _reject(_action(second, "buy", "bridge", key), 409, "idempotency_conflict")
    assert _action(second, "companion", "fox").json()["companion"] == "fox"
    _reject(_action(second, "companion", "owl"), 409, "companion_locked")
    assert _action(second, "buy", "bridge", uuid4()).json()["balance"] == 60
    assert _action(second, "buy", "treehouse", uuid4()).json()["goal"] is None
    assert _action(second, "companion", "owl").json()["companion"] == "owl"
    assert _action(second, "goal", "castle").json()["goal"] == "castle"
    assert _action(first, "buy", "garden", key).json()["goal"] == "castle"
    assert _action(second, "goal", "").json()["goal"] is None
    return key


def _verify_atomic_rollback(engine: Engine, first: TestClient, second: TestClient) -> None:
    assert _action(first, "goal", "flowers").json()["goal"] == "flowers"
    before = second.get(PATH).json()
    key = uuid4()
    with economy_test_support.reject_flower_goal_clear(engine):
        assert _action(first, "buy", "flowers", key).status_code == 500
        assert second.get(PATH).json() == before
        with engine.connect() as connection:
            assert not economy_test_support.request_exists(connection, key)
    assert _action(first, "goal", "treehouse").json()["goal"] == "treehouse"


def _verify_committed_lessons(engine: Engine, tablet: TestClient, scope: TreasuryScope, now: datetime) -> None:
    key = uuid4()
    with ThreadPoolExecutor(max_workers=1) as pool:
        with engine.begin() as connection:
            economy.apply(connection, scope, MissionGrant(uuid4(), 1, 1), str(key), lambda: now)
            blocker = economy_test_support.backend_pid(connection)
            # The pond costs 30, and only the uncommitted grant makes the
            # running balance sufficient. This writer took the treasury lock,
            # not the family lock.
            purchase = pool.submit(_action, tablet, "buy", "pond", uuid4())
            _await_blocked_purchase(engine, blocker)
        bought = purchase.result(timeout=5)
    assert bought.status_code == 200 and bought.json()["balance"] == 1
    state = tablet.get(PATH).json()
    assert state["balance"] == 1 and state["lessons"] == 1
    _reject(_action(tablet, "buy", "flowers", key), 409, "idempotency_conflict")
    assert _action(tablet, "companion", "turtle").json()["companion"] == "turtle"
    assert _action(tablet, "companion", "owl").json()["companion"] == "owl"


def _await_blocked_purchase(engine: Engine, blocker: int) -> None:
    deadline = monotonic() + 5
    wait = Event()
    with engine.connect() as observer:
        observer.execution_options(isolation_level="AUTOCOMMIT")
        while monotonic() < deadline:
            if economy_test_support.is_blocking(observer, blocker):
                return
            wait.wait(0.01)
    raise AssertionError("The purchase never blocked behind the pending reward.")


def _verify_competing_purchases(tablet: TestClient) -> None:
    assert _action(tablet, "buy", "tower", uuid4()).json()["balance"] == 40
    assert _action(tablet, "buy", "banner", uuid4()).json()["balance"] == 30
    barrier = Barrier(2, timeout=5)

    def compete(item: str) -> Response:
        barrier.wait()
        return _action(tablet, "buy", item, uuid4())

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = sorted(pool.map(compete, ("nest", "pond")), key=lambda response: response.status_code)
    assert outcomes[0].status_code == 200 and outcomes[0].json()["balance"] == 0
    _reject(outcomes[1], 409, "insufficient_embers")
    state = tablet.get(PATH).json()
    assert state["balance"] == 0 and len(state["owned"]) == 3 and state["lessons"] == 0


def _verify_downgrade_refuses_loss(engine: Engine) -> None:
    config = migration_config()
    with raises(IntegrityError, match="economy_cause_amount"), engine.begin() as connection:
        lock_migrations(connection)
        config.attributes["connection"] = connection
        command.downgrade(config, PRIOR)


def _verify_privacy(
    engine: Engine, parent: TestClient, tablet: TestClient, other: TestClient, own: dict[str, str],
    other_owner: dict[str, str], password: str, family: UUID, other_kid: str,
) -> None:
    exported = parent.post(EXPORT, headers=own, json={"password": password})
    assert exported.status_code == 200 and other_kid not in exported.text
    assert exported.json()["kids"][0]["kingdom"] == {
        "color": "ocean", "introduced": True, "goal": None, "companion": "owl",
    }
    purchases = [entry for entry in exported.json()["ledger_entries"] if entry["cause_type"] == "purchase"]
    assert [(entry["item"], entry["amount"]) for entry in purchases] == [
        ("garden", -20), ("bridge", -20), ("treehouse", -40), ("pond", -30),
    ]
    assert parent.post(ERASE, headers=own, json={"password": password}).status_code == 204
    _reject(tablet.get(PATH), 401, "unauthorized")
    _reject(_action(tablet, "goal", "garden"), 401, "unauthorized")
    with engine.connect() as connection:
        assert economy_test_support.family_record_counts(connection, family) == (0, 0, 0)
    assert other.get(PATH).json()["color"] == "violet"
    assert parent.post(ERASE, headers=other_owner, json={"password": password}).status_code == 204


def verify_kingdom_local() -> None:
    with isolated_stack(native_postgres=True) as env:
        url = env["KNOWDOM_DATABASE_URL"]
        migrate(url, "upgrade")
        engine = make_engine(url, hide_parameters=True)
        try:
            verify_kingdom_migration(engine)
            verify_kingdom_postgres(engine)
        finally:
            engine.dispose()
