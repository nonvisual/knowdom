"""Saved valley contract on native Postgres with synthetic child accounts."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from secrets import token_hex, token_urlsafe
from threading import Barrier
from uuid import UUID, uuid4

from alembic import command
from fastapi.testclient import TestClient
from httpx2 import Response
from pytest import MonkeyPatch, raises
from sqlalchemy import Engine

from app.api import create_app
from app.core.economy.ledger import MissionGrant, StarterGrant, TreasuryScope
from app.family_data_integration import ERASE, EXPORT
from app.kid_auth_integration import (
    COOKIE_ORIGIN,
    GUARD,
    _code,
    _onboard,
    _pair,
    _unlock,
)
from app.kingdom_schema import RESTORATIONS, Color, Companion, Item
from app.migrations import migration_config
from app.recovery_integration import _reveal
from app.repeat_practice_integration import _finish, _key, _prompt, _start
from app.repositories import (
    economy,
    economy_test_support,
    kingdom,
    onboarding,
    valley,
    valley_test_support,
)
from app.repositories.database import lock_migrations
from app.services.parent_auth import provision_local_parent
from app.test_api import bearer, login
from app.valley_schema import Action, Discovery, Picture, ValleyCommand, ValleySnapshot

PATH = "/api/v1/kid/kingdom/valley"
PRIOR = "0033_starter_budget"
REVISION = "0034_saved_valley"
NOW = datetime(2026, 12, 31, 10, tzinfo=UTC)


def verify_valley_migration(engine: Engine) -> None:
    config = migration_config()
    url = engine.url.render_as_string(hide_password=False)
    family = provision_local_parent(url, "pre-valley@example.test", token_urlsafe())
    fresh_family = provision_local_parent(url, "new-valley@example.test", token_urlsafe())
    with engine.connect() as connection, connection.begin() as transaction:
        lock_migrations(connection)
        config.attributes["connection"] = connection
        command.downgrade(config, PRIOR)
        scope = TreasuryScope(family, onboarding.create(connection, family, "amber-castle", 1, NOW).kid_id)
        economy.apply(connection, scope, StarterGrant(), str(uuid4()), lambda: NOW)
        economy.apply(connection, scope, MissionGrant(uuid4(), 1, 0), str(uuid4()), lambda: NOW)
        remaining = economy.balance(connection, scope)
        for item in (Item.GARDEN, Item.POND, Item.BRIDGE, Item.TREEHOUSE):
            restoration = RESTORATIONS[item]
            remaining -= restoration.price
            kingdom.record_purchase(connection, scope, restoration, uuid4(), remaining, NOW)
        base = kingdom.snapshot(connection, scope)
        kingdom.save_choices(connection, scope, base.model_copy(update={
            "color": Color.BERRY, "companion": Companion.TURTLE, "goal": Item.CASTLE,
        }))
        before = economy_test_support.ledger_snapshot(connection, family)
        legacy_choices = kingdom.snapshot(connection, scope)
        for _ in range(2):
            command.upgrade(config, REVISION)
            saved, new_sites = valley.load(connection, scope)
            assert new_sites == () and saved.encounters == ()
            # Fox and owl were never selected, but the old rule granted both.
            assert set(saved.beds) == set(Companion)
            assert all(pet.growth == 1 for pet in saved.beds.values())
            assert kingdom.snapshot(connection, scope) == legacy_choices
            assert economy_test_support.ledger_snapshot(connection, family) == before
            command.downgrade(config, PRIOR)
            assert kingdom.snapshot(connection, scope) == legacy_choices
            assert economy_test_support.ledger_snapshot(connection, family) == before
        command.upgrade(config, REVISION)
        fresh = TreasuryScope(fresh_family, onboarding.create(connection, fresh_family, "silver-grove", 1, NOW).kid_id)
        assert valley.load(connection, fresh)[0].encounters == ()
        assert valley.load(connection, fresh)[0].beds == {}
        valley_test_support.seed_prior_valley(connection, scope.kid_id)
        prior_save = valley.load(connection, scope)
        for revision in ("0035_campaign", REVISION, "0035_campaign"):
            migrate = command.downgrade if revision == REVISION else command.upgrade
            migrate(config, revision)
            assert valley.load(connection, scope) == prior_save
            assert economy_test_support.ledger_snapshot(connection, family) == before
        transaction.rollback()
    print("PASS: saved valley round trip preserves silent legacy companions, selected pet, sites, balances and keys")


def _read(tablet: TestClient) -> ValleySnapshot:
    response = tablet.get(PATH)
    assert response.status_code == 200 and response.headers["Cache-Control"] == "no-store"
    return ValleySnapshot.model_validate_json(response.content)


def _post(tablet: TestClient, payload: ValleyCommand, key: UUID) -> Response:
    return tablet.post(PATH, json=payload.model_dump(mode="json"), headers={**GUARD, "Idempotency-Key": str(key)})


def _blocked(response: Response, code: str, status: int = 409) -> None:
    assert (response.status_code, response.json()) == (status, {"code": code})


def _offer(tablet: TestClient, action: Action, target: str, choice: str = "") -> ValleyCommand:
    return next(offer.command for offer in _read(tablet).offers if
                (offer.command.action, offer.command.target, offer.command.choice) == (action, target, choice))


def _send(tablet: TestClient, action: Action, target: str, choice: str = "") -> ValleySnapshot:
    response = _post(tablet, _offer(tablet, action, target, choice), uuid4())
    assert response.status_code == 200, response.text
    return ValleySnapshot.model_validate_json(response.content)


def _race(first: TestClient, second: TestClient, payload: ValleyCommand, *, same_key: bool = False) -> UUID:
    barrier = Barrier(2, timeout=5)

    def run(tablet: TestClient, key: UUID) -> Response:
        barrier.wait()
        return _post(tablet, payload, key)

    keys = (uuid4(), uuid4())
    with ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(run, first, keys[0])
        b = pool.submit(run, second, keys[0] if same_key else keys[1])
        responses = a.result(timeout=10), b.result(timeout=10)
    accepted = responses[0].status_code == 200
    if same_key:
        assert all(response.status_code == 200 for response in responses)
        assert responses[0].json() == responses[1].json()
    else:
        assert sorted(response.status_code for response in responses) == [200, 409]
        _blocked(responses[int(accepted)], "stale_cycle")
    return keys[int(not accepted)]


def _first_lesson(first: TestClient, second: TestClient) -> ValleySnapshot:
    assert _read(first).encounters == ()
    _blocked(_post(first, _offer(first, Action.SEARCH, "dragon"), uuid4()), "item_locked")
    welcome = ValleyCommand(action=Action.WELCOME, target="dragon", choice="spark")
    _blocked(_post(first, welcome, uuid4()), "already_owned")
    key = uuid4()
    garden = _offer(first, Action.RESTORE, "garden")
    _blocked(first.post(PATH, headers={**GUARD, "Idempotency-Key": str(key)},
                        json={**garden.model_dump(mode="json"), "price": 0}), "invalid_request", 422)
    assert _post(first, garden, key).json()["balance"] == 0
    assert first.post("/api/v1/kid/kingdom", headers={"Idempotency-Key": str(key)},
                      json={"action": "buy", "value": "garden"}).status_code == 200
    _blocked(first.post("/api/v1/kid/kingdom", json={"action": "buy", "value": "garden"}), "invalid_request", 422)
    planted = _send(first, Action.PLANT, "berries")
    mission = _start(first, _key(), 201, "daily")
    _reveal(first, mission, _prompt(first, mission))
    assert _read(second) == planted
    result, _ = _finish(first, mission, count=_prompt(first, mission).remaining)
    assert result.progress.reward is not None and result.progress.reward.amount == 10
    assert _read(second).turn == 1
    harvest = _offer(first, Action.HARVEST, "berries")
    harvested = _race(first, second, harvest)
    _blocked(_post(first, garden, harvested), "idempotency_conflict")
    search = _offer(first, Action.SEARCH, "fox")
    _race(first, second, search)
    assert _send(first, Action.RESTORE, "lab").balance == 2
    _send(first, Action.RESEARCH, "luminous_plants")
    state = _send(first, Action.PLANT, "berries")
    assert [(project.kind, project.due_turn) for project in state.forecast] == [
        ("harvest", 2), ("encounter", 2), ("discovery", 3),
    ]
    assert _post(second, harvest, harvested).json() == state.model_dump(mode="json")
    _blocked(_post(second, harvest, uuid4()), "stale_cycle")
    return state


def _after_return(first: TestClient, second: TestClient) -> None:
    mission = _start(first, _key(), 201, "daily")
    _finish(first, mission, count=_prompt(first, mission).remaining)
    found = _send(first, Action.COLLECT, "fox")
    assert found.turn == 2 and found.discoveries == {} and found.encounters == ("fox",)
    assert found.study is not None and found.study.due_turn == 3
    assert "fox" not in found.beds
    assert _read(second) == found
    _send(second, Action.WELCOME, "fox", "moss")
    _send(first, Action.HARVEST, "berries")
    state = _send(first, Action.FEED, "fox", "berries")
    assert state.berries == 1 and state.beds[Companion.FOX].growth == 1
    _send(first, Action.BUY_TOY, "fox", "ball")
    _send(first, Action.RESTORE, "ranger_lodge")


def _picture_boundary(first: TestClient, second: TestClient) -> None:
    assert _read(first).turn == 5
    key = uuid4()
    original = _offer(first, Action.CAMPAIGN, "picture", "gold")
    assert _post(first, original, key).status_code == 200
    # Capture both offers after the last write. Only the lesson changes the page.
    delayed = [_offer(second, Action.CAMPAIGN, "picture", choice) for choice in ("garden", "berry")]
    mission = _start(first, _key(), 201, "daily")
    _finish(first, mission, count=_prompt(first, mission).remaining)
    current = _read(first)
    assert current.turn == 6 and current.pictures == {1: Picture(color=Color.GOLD)}
    for edit in delayed:
        _blocked(_post(second, edit, uuid4()), "stale_cycle")
    assert _post(second, original, key).json() == current.model_dump(mode="json")
    _send(second, Action.CAMPAIGN, "picture", "garden")
    edited = _send(first, Action.CAMPAIGN, "picture", "berry")
    assert edited.pictures == {1: Picture(color=Color.GOLD), 2: Picture(site=Item.GARDEN, color=Color.BERRY)}


def _failed_paid_outing(engine: Engine, first: TestClient, second: TestClient, payload: ValleyCommand) -> UUID:
    before = _read(first)
    key = uuid4()
    with valley_test_support.reject_valley_request(engine):
        assert _post(first, payload, key).status_code == 500
        assert _read(second) == before
        with engine.connect() as connection:
            assert not economy_test_support.request_exists(connection, key)
    return key


def verify_valley_postgres(engine: Engine) -> None:
    url = engine.url.render_as_string(hide_password=False)
    email, password, pin = "saved-valley@example.test", token_urlsafe(), "2473"
    family = provision_local_parent(url, email, password)
    now = NOW
    with MonkeyPatch.context() as settings:
        settings.setenv("KNOWDOM_DATABASE_URL", url)
        settings.setenv("KNOWDOM_PARENT_AUTH_KEY", token_hex(32))
        settings.setenv("KNOWDOM_SYNTHETIC_ONBOARDING", "1")
        app = create_app(auth_clock=lambda: now)
        with (
            TestClient(app, base_url=COOKIE_ORIGIN) as parent,
            TestClient(app, base_url=COOKIE_ORIGIN, raise_server_exceptions=False) as first,
            TestClient(app, base_url=COOKIE_ORIGIN) as second,
        ):
            own, kid_id = _onboard(parent, email, password, pin)
            scope = TreasuryScope(family, UUID(kid_id))
            _blocked(first.get(PATH), "unauthorized", 401)
            _blocked(parent.get(PATH, headers=own), "forbidden", 403)
            for tablet in (first, second):
                assert _pair(tablet, _code(parent, own)) == 204 and _unlock(tablet, pin) == 200
            state = _first_lesson(first, second)
            now += timedelta(days=8)
            for tablet in (first, second):
                assert _unlock(tablet, pin) == 200
                assert _read(tablet) == state
            _after_return(first, second)
            outing = _offer(first, Action.OUTING, "fox", "leaf")
            key = _failed_paid_outing(engine, first, second, outing)
            assert _post(first, outing, key).status_code == 200
            now += timedelta(days=1)
            for tablet in (first, second):
                assert _unlock(tablet, pin) == 200
            third = _start(first, _key(), 201, "daily")
            _finish(first, third, count=_prompt(first, third).remaining)
            state = _send(first, Action.COLLECT, "fox")
            assert state.discoveries == {Discovery.LUMINOUS_PLANTS: 3}
            assert state.keepsakes[Companion.FOX].count == 1
            assert _post(second, outing, key).json() == state.model_dump(mode="json")
            _blocked(_post(second, outing, uuid4()), "stale_cycle")
            upgrade = _offer(first, Action.UPGRADE, "garden")
            upgrade_key = uuid4()
            upgraded = _post(first, upgrade, upgrade_key)
            assert upgraded.json()["balance"] == state.balance - 3
            assert upgraded.json()["styles"]["garden"]["level"] == 2
            assert _post(second, upgrade, upgrade_key).json() == upgraded.json()
            _blocked(_post(second, upgrade, uuid4()), "already_owned")
            _send(first, Action.RESTORE, "workshop")
            assert _send(first, Action.BUY_FINISH, "garden", "grove").styles[Item.GARDEN].level == 2
            assert _send(second, Action.FINISH, "garden", "original").styles[Item.GARDEN].finish == "original"

            for _ in range(2):
                now += timedelta(days=1)
                assert _unlock(first, pin) == 200
                mission = _start(first, _key(), 201, "daily")
                _finish(first, mission, count=_prompt(first, mission).remaining)
            now += timedelta(days=1)
            for tablet in (first, second):
                assert _unlock(tablet, pin) == 200
            repaired = _send(first, Action.RESTORE, "nest")
            searching = _send(first, Action.SEARCH, "dragon")
            assert searching.balance == repaired.balance and searching.encounters == ()
            collect = _offer(second, Action.COLLECT, "dragon")
            _blocked(_post(second, collect, uuid4()), "project_not_ready")
            _picture_boundary(first, second)
            assert _read(second).encounters == ()
            _race(first, second, collect)
            assert _read(first).encounters == ("dragon",)
            welcomed = _send(second, Action.WELCOME, "dragon", "spark")
            assert welcomed.encounters == () and _read(first).beds[Companion.DRAGON].name == "spark"

            now += timedelta(days=1)
            for tablet in (first, second):
                assert _unlock(tablet, pin) == 200
            # Pre-seed only the cap using the real ledger and synthetic historical
            # grants; the zero-Ember turn below comes from a real lesson completion.
            with engine.begin() as connection:
                seeded = [economy.apply(
                    connection, scope, MissionGrant(uuid4(), 1, 0), str(uuid4()), lambda: now,
                ).amount for _ in range(10)]
            assert sum(seeded) == 40
            _send(first, Action.PLANT, "luminous")
            second_outing = _offer(first, Action.OUTING, "fox", "leaf")
            before = _read(first)
            _race(first, second, second_outing, same_key=True)
            capped = _start(first, _key(), 201, "daily")
            reward, _ = _finish(first, capped, count=_prompt(first, capped).remaining)
            assert reward.progress.reward is not None and reward.progress.reward.amount == 0
            returned = _send(first, Action.COLLECT, "fox")
            assert returned.balance == before.balance - 2 and returned.turn == before.turn + 1
            assert returned.keepsakes[Companion.FOX].count == 2
            assert returned.crop is not None and returned.crop.due_turn == returned.turn + 1

            # A real campaign debit uses the expanded purchase constraint. A lost
            # response can be replayed, and a fresh key cannot buy the scene twice.
            _send(first, Action.RESTORE, "bridge")
            _send(first, Action.RESTORE, "mill")
            used = _send(first, Action.MAKE_TREAT, "treat")
            scene = _offer(first, Action.CAMPAIGN, "puppet_stage")
            scene_key = _race(first, second, scene, same_key=True)
            _blocked(_post(second, scene, uuid4()), "stale_cycle")
            edited = _send(second, Action.CAMPAIGN, "puppet_stage", "second")
            assert edited.balance == used.balance - 14 and edited.designs["puppet_stage"] == "second"
            assert _post(first, scene, scene_key).json() == edited.model_dump(mode="json")

            config = migration_config()
            with raises(RuntimeError, match="Cannot downgrade after saved valley commands"), engine.begin() as connection:
                lock_migrations(connection)
                config.attributes["connection"] = connection
                command.downgrade(config, PRIOR)
            assert _read(second) == edited

            own = bearer(login(parent, email, password).access_token)
            exported = parent.post(EXPORT, headers=own, json={"password": password})
            saved = exported.json()["kids"][0]["valley"]
            assert saved["beds"]["fox"]["name"] == "moss"
            assert saved["styles"]["garden"] == {"level": 2, "finish": "original", "finishes": ["original", "grove"]}
            assert saved["keepsakes"]["fox"] == {"kind": "leaf", "count": 2}
            assert saved["crop"]["due_turn"] == returned.turn + 1
            purchases = [
                entry for entry in exported.json()["ledger_entries"] if entry["valley_action"] == "outing:fox:leaf"
            ]
            assert [entry["amount"] for entry in purchases] == [-2, -2]
            assert [entry["amount"] for entry in exported.json()["ledger_entries"]
                    if entry["valley_action"] == "campaign:puppet_stage"] == [-14]
            assert parent.post(ERASE, headers=own, json={"password": password}).status_code == 204
            _blocked(second.get(PATH), "unauthorized", 401)
            _blocked(_post(first, second_outing, uuid4()), "unauthorized", 401)
            with engine.connect() as connection:
                assert economy_test_support.family_record_counts(connection, family) == (0, 0, 0)
                assert not valley_test_support.has_requests(connection, family)
    print("PASS: saved valley real lesson completion/replay, cap, races, restart, export and erasure")
