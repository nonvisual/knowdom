"""Synthetic tablet and parent, with no processed uploads or background workers."""

from datetime import UTC, datetime, timedelta
from secrets import token_hex
from uuid import UUID

from alembic import command
from fastapi.testclient import TestClient
from pytest import MonkeyPatch, raises
from sqlalchemy import Engine

from app.api import create_app
from app.family_data_integration import ERASE, EXPORT
from app.kid_auth_integration import (
    COOKIE_ORIGIN,
    GUARD,
    _code,
    _onboard,
    _pair,
    _unlock,
)
from app.migrations import migration_config
from app.numeric_attempt_routes import NumericPrompt
from app.onboarding_integration import PATH, PAYLOAD
from app.repeat_practice_integration import (
    MISSIONS,
    PRACTICE,
    _answer,
    _duplicate_starts,
    _finish,
    _key,
    _prompt,
    _start,
)
from app.repositories.database import lock_migrations
from app.repositories.economy import BERLIN
from app.repositories.first_mission import recent_curriculum_outcomes
from app.services.curriculum import skill_for
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.parent_auth import provision_local_parent
from app.services.test_photo_sanitization import synthetic_photo
from app.test_api import bearer, login


def _assert_help(body: dict[str, object], prompt: NumericPrompt, *, example: bool = False) -> None:
    if isinstance(prompt.parameters, ArithmeticDraft) and prompt.parameters.operation in ("multiplication", "division"):
        assert isinstance(facts := body["facts"], list)
        assert len(facts) == (3 if example else 1) and body["guide"] is None
    else:
        assert body["facts"] == []
        assert isinstance(guide := body["guide"], dict)
        assert guide["skill"] == skill_for(prompt.parameters)
        if example:
            assert isinstance(guide["example"], list) and len(guide["example"]) == 3
        else:
            assert guide["example"] is None


def verify_daily_practice(engine: Engine) -> None:
    url = engine.url.render_as_string(hide_password=False)
    email, password = "daily@example.test", "synthetic-password"
    family = provision_local_parent(url, email, password)
    other = "daily-other@example.test"
    provision_local_parent(url, other, password)
    now = datetime(2026, 7, 1, 21, 59, tzinfo=UTC)
    with MonkeyPatch.context() as config:
        config.setenv("KNOWDOM_DATABASE_URL", url)
        config.setenv("KNOWDOM_PARENT_AUTH_KEY", token_hex(32))
        config.setenv("KNOWDOM_SYNTHETIC_ONBOARDING", "1")
        app = create_app(auth_clock=lambda: now)
        with TestClient(app) as parent, TestClient(app, base_url=COOKIE_ORIGIN) as tablet:
            owner = bearer(login(parent, email, password).access_token)
            profile = parent.post(PATH, json=PAYLOAD, headers={**owner, **_key()})
            kid = profile.json()["kid_id"]
            result = f"/api/v1/documents/kids/{kid}/daily-result"
            assert parent.get(result, headers=owner).json() is None
            assert parent.put("/api/v1/parent/kid-pin", headers=owner, json={"pin": "2473"}).status_code == 204
            assert _pair(tablet, _code(parent, owner)) == 204
            assert _unlock(tablet, "2473") == 200
            ready = {"status": "ready", "mission": None, "available_mission_types": ["daily"], "daily_completed": False}
            assert tablet.get(PRACTICE).json() == {
                **ready, "practice_date": now.astimezone(BERLIN).date().isoformat(),
                "estimated_minutes": 10, "remaining_exercises": None,
            }
            lesson, keys = _duplicate_starts(tablet, "daily")
            assert lesson.source_receipt_id is None and lesson.sequence == 1
            prompt = _prompt(tablet, lesson)
            assert prompt.remaining == 12 and prompt.assistance is None
            path = f"{MISSIONS}/{lesson.mission_id}/exercises/{prompt.exercise_id}/help"
            headers = {**GUARD, **_key()}
            hint = {"kind": "hint"}
            assert tablet.post(path, headers={**_key(), "X-Knowdom-Tablet": "0"}, json=hint).status_code == 403
            assert parent.post(path, headers={**owner, **headers}, json=hint).status_code == 403
            response = tablet.post(path, headers=headers, json=hint)
            assert response.status_code == 200
            with TestClient(app, base_url=COOKIE_ORIGIN) as outsider:
                other_owner, _ = _onboard(parent, other, password, "3691")
                assert _pair(outsider, _code(parent, other_owner)) == 204
                assert _unlock(outsider, "3691") == 200
                assert outsider.post(path, headers=headers, json=hint).status_code == 404
            assert tablet.post(path, headers=headers, json=hint).json() == response.json()
            assert tablet.post(path, headers=headers, json={"kind": "example"}).status_code == 409
            _assert_help(response.json(), prompt)
            assert _prompt(tablet, lesson).assistance == "hint"
            assert tablet.get(PRACTICE).json()["status"] == "started"
            assert _start(tablet, keys[1], 200, "daily") == lesson
            advance = _answer(tablet, lesson, prompt, _key())
            assert advance.status_code == 201
            replay = tablet.post(path, headers=headers, json=hint)
            assert replay.status_code == 200
            assert replay.json() == {**response.json(), "progress": advance.json()["progress"]}
            assert tablet.post(path, headers={**GUARD, **_key()}, json=hint).status_code == 409
            prompt = _prompt(tablet, lesson)
            assert prompt.assistance is None
            example_path = f"{MISSIONS}/{lesson.mission_id}/exercises/{prompt.exercise_id}/help"
            conflict = tablet.post(example_path, headers=headers, json=hint)
            assert conflict.status_code == 409 and conflict.json() == {"code": "idempotency_conflict"}
            assert _answer(tablet, lesson, prompt, _key(), wrong=True).status_code == 201
            retry = _prompt(tablet, lesson)
            assert retry.phase == 2 and retry.exercise_id == prompt.exercise_id
            example_headers = {**GUARD, **_key()}
            example = tablet.post(example_path, headers=example_headers, json={"kind": "example"}).json()
            _assert_help(example, retry, example=True)
            assert _prompt(tablet, lesson).assistance == "example"
            assert _answer(tablet, lesson, retry, _key()).status_code == 201
            for remaining in range(10, 0, -1):
                prompt = _prompt(tablet, lesson)
                assert prompt.remaining == remaining and prompt.assistance is None
                key = _key()
                saved = _answer(tablet, lesson, prompt, key)
                assert saved.status_code == 201
            assert _answer(tablet, lesson, prompt, key).json() == saved.json()
            for url, original, request_headers in ((path, response.json(), headers),
                                                   (example_path, example, example_headers)):
                replay = tablet.post(url, headers=request_headers, json={"kind": original["kind"]})
                assert replay.status_code == 200
                assert replay.json() == {**original, "progress": saved.json()["progress"]}
            conflict = tablet.post(path, headers=headers, json={"kind": "example"})
            assert conflict.status_code == 409 and conflict.json() == {"code": "idempotency_conflict"}
            assert tablet.post(path, headers={**GUARD, **_key()}, json=hint).json() == {"code": "mission_closed"}
            assert tablet.get(PRACTICE).json()["status"] == "completed"
            assert _start(tablet, _key(), 200, "daily").mission_id == lesson.mission_id
            assert parent.get(result, headers=owner).json() == {
                "mission_id": str(lesson.mission_id), "practice_date": "2026-07-01",
                "independent": 10, "assisted": 1, "revealed": 1,
            }
            assert parent.get(result, headers=bearer(login(parent, other, password).access_token)).json() is None
            exported = parent.post(EXPORT, headers=owner, json={"password": password}).json()
            mission, = exported["missions"]
            assert mission["source_receipt_ids"] == [] and mission["source_receipt_id"] is None
            assert [h["kind"] for e in mission["exercises"] for h in e["help"]] == ["hint", "example"]
            assert sum(len(item["attempts"]) for item in mission["exercises"]) == 13
            assert tablet.get("/api/v1/kid/treasury").json() == {"balance": 111}
            with raises(RuntimeError, match="without losing lesson history"), engine.begin() as connection:
                lock_migrations(connection)
                migration = migration_config()
                migration.attributes["connection"] = connection
                command.downgrade(migration, "0019_discarded_photo_retry")

            now += timedelta(minutes=2)
            assert tablet.get(PRACTICE).json() == {
                **ready, "practice_date": now.astimezone(BERLIN).date().isoformat(),
                "estimated_minutes": 10, "remaining_exercises": None,
            }
            assert _start(tablet, keys[0], 200, "daily").mission_id == lesson.mission_id
            interrupted = _start(tablet, _key(), 201, "daily")
            late = _prompt(tablet, interrupted)
            assert _answer(tablet, interrupted, late, _key(), wrong=True).status_code == 201
            late = _prompt(tablet, interrupted)
            late_path = f"{MISSIONS}/{interrupted.mission_id}/exercises/{late.exercise_id}/help"
            late_headers = {**GUARD, **_key()}
            late_hint = tablet.post(late_path, headers=late_headers, json=hint)
            assert late_hint.status_code == 200
            now += timedelta(days=1)
            assert _unlock(tablet, "2473") == 200
            with engine.connect() as connection:
                # The worked example counts as a reveal even when the retry
                # was correct. Yesterday's unfinished encounter is not used.
                outcomes = recent_curriculum_outcomes(
                    connection, family, UUID(kid), interrupted.practice_date + timedelta(days=1),
                )
                assert [outcome for _, outcome in outcomes] == ["independent"] * 10 + ["reveal", "hint"]
            replay = tablet.post(late_path, headers=late_headers, json=hint)
            assert replay.status_code == 200
            assert replay.json() == {
                **late_hint.json(), "progress": {"status": "expired", "prompt": None, "reward": None},
            }
            assert tablet.post(late_path, headers={**GUARD, **_key()}, json=hint).json() == {"code": "mission_closed"}
            assert _answer(tablet, interrupted, late, _key()).json() == {"code": "mission_closed"}
            assert tablet.get(PRACTICE).json() == {
                **ready, "practice_date": now.astimezone(BERLIN).date().isoformat(),
                "estimated_minutes": 10, "remaining_exercises": None,
            }
            assert tablet.get("/api/v1/kid/treasury").json() == {"balance": 111}
            for day in range(3, 15):
                if day > 3:
                    now += timedelta(days=1)
                    assert _unlock(tablet, "2473") == 200
                assert tablet.get(PRACTICE).json() == {
                    **ready, "practice_date": now.astimezone(BERLIN).date().isoformat(),
                    "estimated_minutes": 10, "remaining_exercises": None,
                }
                current = _start(tablet, _key(), 201, "daily")
                assert current.practice_date.day == day
                _finish(tablet, current)
            owner = bearer(login(parent, email, password).access_token)
            queued = parent.post(f"/api/v1/kids/{kid}/documents", content=synthetic_photo((31, 32, 33)), headers={
                **owner, **_key(), "Content-Type": "image/png", "X-Photo-Attestation": "1",
            })
            assert queued.status_code == 202
            now += timedelta(days=1)
            assert _unlock(tablet, "2473") == 200
            assert tablet.get(PRACTICE).json() == {
                **ready, "practice_date": now.astimezone(BERLIN).date().isoformat(),
                "estimated_minutes": 10, "remaining_exercises": None,
            }
            assert _start(tablet, _key(), 201, "daily").source_receipt_id is None
            owner = bearer(login(parent, email, password).access_token)
            assert parent.post(ERASE, headers=owner, json={"password": password}).status_code == 204
