"""Verify parent focus with a synthetic worksheet, real API, tablet session and PostgreSQL."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from secrets import token_hex
from threading import Barrier
from uuid import UUID

from alembic import command
from fastapi.testclient import TestClient
from pytest import MonkeyPatch, raises
from sqlalchemy import Engine, column, inspect, select, table
from sqlalchemy.exc import IntegrityError

from app.api import create_app
from app.family_data_integration import ERASE, EXPORT
from app.kid_auth_integration import COOKIE_ORIGIN, _code, _onboard, _pair, _unlock
from app.migrations import migration_config
from app.photo_extraction_integration import ScriptedAdapter
from app.progress_integration import _seed_receipt
from app.repeat_practice_integration import _drafts, _finish, _key, _prompt, _start
from app.repositories import (
    onboarding,
    photo_extraction,
    photo_upload,
    practice_focus,
    worksheet_review,
)
from app.repositories.database import lock_migrations
from app.services.curriculum import SKILLS, skill_for
from app.services.extraction import extraction_scope
from app.services.llm.provider import ModelProvider
from app.services.llm.worksheet_rows import Row, Transcription
from app.services.parent_auth import provision_local_parent
from app.services.photo_extraction import PhotoExtraction
from app.services.test_photo_sanitization import synthetic_photo
from app.test_api import LOGOUT, bearer, login

_TIMES = Row(
    kind="arithmetic", layout="inline", printed_operator="×", blank_position="result",
    operands=(7, 8), answer="55", mark="correct",
)
_DIVISION = Row(
    kind="arithmetic", layout="inline", printed_operator="÷", blank_position="result",
    operands=(42, 7), answer=None, mark="uncertain",
)
_MIXED = Transcription(rows=(_TIMES, _DIVISION), issues=("missing_item",)).draft(
    extraction_scope("DE-BB", "taxonomy/v0.1"),
)
_EMPTY = _MIXED.model_copy(update={"items": ()})
_BYTES = table("temporary_photo_bytes", column("photo_id"), schema="public")
_DRAFTS = table("temporary_photo_drafts", column("document_id"), schema="public")
_FOCUS = table("practice_focus", column("kid_id"), column("document_id"), column("draft_revision"), column("topics"),
               schema="public")
_RECEIPTS = table("worksheet_receipts", column("id"), column("family_id"), schema="public")


def _assert_mix(counts: Counter[str | None], focus: str | None = None) -> None:
    assert counts.total() == 12
    if focus is None:
        assert set(counts) == set(SKILLS)
        assert max(counts.values()) - min(counts.values()) <= 1
    else:
        assert counts[focus] == 8
        assert sorted(count for skill, count in counts.items() if skill != focus) == [1, 1, 1, 1]


def verify_practice_focus(engine: Engine) -> None:
    url = engine.url.render_as_string(hide_password=False)
    password = "synthetic-password"
    email, other_email = "focus@example.test", "focus-neighbour@example.test"
    family = provision_local_parent(url, email, password)
    provision_local_parent(url, other_email, password)
    now = datetime(2026, 9, 2, 12, tzinfo=UTC)
    extraction = PhotoExtraction(engine, lambda: now)

    with MonkeyPatch.context() as config:
        config.setenv("KNOWDOM_DATABASE_URL", url)
        config.setenv("KNOWDOM_PARENT_AUTH_KEY", token_hex(32))
        config.setenv("KNOWDOM_SYNTHETIC_ONBOARDING", "1")
        app = create_app(auth_clock=lambda: now)
        with TestClient(app) as parent, TestClient(app, base_url=COOKIE_ORIGIN) as tablet:
            owner, kid = _onboard(parent, email, password, "2473")
            other, other_kid = _onboard(parent, other_email, password, "9371")
            focus = f"/api/v1/kids/{kid}/practice-focus"
            pages = f"/api/v1/documents/confirmed?kid_id={kid}"
            result = f"/api/v1/documents/kids/{kid}/daily-result"
            no_focus: dict[str, list[str]] = {"topics": []}
            division = {"topics": ["division"]}
            times = {"topics": ["multiplication"]}
            assert _pair(tablet, _code(parent, owner)) == 204
            assert _unlock(tablet, "2473") == 200
            assert parent.get(focus, headers=owner).json() == no_focus

            def finish_daily(focused: str | None = None) -> None:
                lesson = _start(tablet, _key(), 201, "daily")
                _assert_mix(Counter(skill_for(draft) for draft in _drafts(engine, lesson)), focused)
                _finish(tablet, lesson)

            def next_day() -> None:
                nonlocal now, owner
                now += timedelta(days=1)
                owner = bearer(login(parent, email, password).access_token)
                assert _unlock(tablet, "2473") == 200

            def upload(color: int, payload: bytes | None) -> tuple[str, str, UUID]:
                created = parent.post(f"/api/v1/kids/{kid}/documents", content=synthetic_photo((20, 33, color)),
                                      headers={**owner, **_key(), "Content-Type": "image/png",
                                               "X-Photo-Attestation": "1"})
                assert created.status_code == 202
                document = str(created.json()["document_id"])
                photo = UUID(created.json()["photo_id"])
                if payload is not None:
                    extraction.process(family, photo, ModelProvider(ScriptedAdapter(lambda: payload)))
                return document, f"/api/v1/documents/{document}", photo

            def set_focus(document: str, topics: dict[str, list[str]]) -> dict[str, object]:
                return {"document_id": document, "draft_revision": 1, **topics}

            baseline = _start(tablet, _key(), 201, "daily")
            prompt = _prompt(tablet, baseline)
            mixed = _MIXED.model_dump_json().encode()
            document, path, photo = upload(1, None)
            selected = set_focus(document, division)

            for client, headers, expected in ((parent, {}, 401), (tablet, {}, 403), (parent, other, 404)):
                assert client.get(focus, headers=headers).status_code == expected
                assert client.put(focus, headers=headers, json=selected).status_code == expected
                assert client.put(focus, headers=headers, json={}).status_code == expected
            foreign = f"/api/v1/kids/{other_kid}/practice-focus"
            assert parent.put(foreign, headers=other, json=selected).status_code == 404
            assert parent.get(path, headers=owner).json()["topics"] == []
            assert parent.put(focus, headers=owner, json=selected).json() == {"code": "draft_not_confirmable"}
            extraction.process(family, photo, ModelProvider(ScriptedAdapter(lambda: mixed)))
            preview = parent.get(path, headers=owner).json()
            assert preview["topics"] == ["multiplication", "division"]
            assert preview["usable"] == [1] and preview["conflicts"] == [1]
            assert preview["draft"]["coverage"] == "incomplete"
            invalid_payloads: tuple[dict[str, object], ...] = (
                {"topics": []}, {"topics": ["rounding"]}, {"topics": ["division", "division"]},
                {"draft_revision": True}, {"extra": True},
            )
            for invalid in invalid_payloads:
                assert parent.put(focus, headers=owner, json={**selected, **invalid}).status_code == 422
            assert parent.put(focus, headers=owner, json={"topics": ["division"]}).status_code == 422
            assert parent.put(focus, headers=owner, json={**selected, "draft_revision": 2}).json() == {
                "code": "stale_draft",
            }
            barrier = Barrier(2, timeout=5)

            def submit() -> None:
                barrier.wait()
                saved = parent.put(focus, headers=owner, json=selected)
                assert saved.status_code == 200 and saved.json() == division
                assert saved.headers["cache-control"] == "no-store"

            with ThreadPoolExecutor(max_workers=2) as pool:
                requests = [pool.submit(submit) for _ in range(2)]
                for request in requests:
                    request.result(timeout=10)
            assert parent.put(focus, headers=owner, json={**selected, **times}).json() == {
                "code": "idempotency_conflict",
            }
            assert parent.get(focus, headers=owner).json() == division
            assert parent.get(pages, headers=owner).json() == []
            assert parent.get(f"{path}/result", headers=owner).status_code == 404
            saved_preview = parent.get(path, headers=owner).json()
            assert (saved_preview["draft"], saved_preview["receipt"], saved_preview["topics"]) == (None, None, [])
            assert parent.post(f"{path}/confirm", headers={**owner, **_key()},
                               json={"draft_revision": 1}).status_code == 409
            with engine.begin() as connection:
                work = photo_extraction.lock_photo(connection, family, photo)
                assert work is not None and work.purged
                assert connection.scalar(select(_BYTES.c.photo_id).where(_BYTES.c.photo_id == photo)) is None
                assert connection.scalar(
                    select(_DRAFTS.c.document_id).where(_DRAFTS.c.document_id == UUID(document)),
                ) is None
            saved = parent.post(EXPORT, headers=owner, json={"password": password}).json()
            assert saved["kids"][0]["practice_focus"] == ["division"]
            assert saved["documents"][0]["receipt"] is None
            assert _start(tablet, _key(), 200, "daily") == baseline
            assert _prompt(tablet, baseline) == prompt
            _assert_mix(Counter(skill_for(draft) for draft in _drafts(engine, baseline)))
            _finish(tablet, baseline)
            baseline_result = parent.get(result, headers=owner).json()
            assert baseline_result["mission_id"] == str(baseline.mission_id)
            assert baseline_result["independent"] == 12

            # A second page can replace the focus, but not a lesson underway.
            next_day()
            started = _start(tablet, _key(), 201, "daily")
            replacement, replacement_path, _ = upload(2, _EMPTY.model_dump_json().encode())
            assert parent.get(replacement_path, headers=owner).json()["topics"] == []
            assert parent.put(focus, headers=owner, json=set_focus(replacement, times)).status_code == 409
            assert parent.post(f"{replacement_path}/discard", headers={**owner, **_key()}).status_code == 200
            times_only = Transcription(rows=(_TIMES,), issues=()).draft(extraction_scope("DE-BB", "taxonomy/v0.1"))
            replacement, replacement_path, _ = upload(2, times_only.model_dump_json().encode())
            assert parent.put(focus, headers=owner, json=set_focus(replacement, division)).status_code == 409
            assert parent.put(focus, headers=owner, json=set_focus(replacement, times)).json() == times
            assert parent.put(focus, headers=owner, json=selected).status_code in (409, 410)
            assert parent.get(result, headers=owner).json() == baseline_result
            _assert_mix(Counter(skill_for(draft) for draft in _drafts(engine, started)), "division")
            _finish(tablet, started)

            next_day()
            finish_daily("multiplication")
            current_result = parent.get(result, headers=owner).json()
            expired, expired_path, _ = upload(3, mixed)
            now += timedelta(hours=1)
            expired_headers = owner
            owner = bearer(login(parent, email, password).access_token)
            assert parent.put(focus, headers=expired_headers, json={}).status_code == 401
            assert parent.get(expired_path, headers=owner).json()["topics"] == []
            assert parent.put(focus, headers=owner, json=set_focus(expired, division)).json() == {"code": "photo_expired"}
            assert parent.put(focus, headers=owner, json={}).json() == no_focus
            assert parent.put(focus, headers=owner, json={}).json() == no_focus
            assert parent.put(focus, headers=owner, json=set_focus(replacement, times)).status_code in (409, 410)
            assert parent.get(result, headers=owner).json() == current_result

            next_day()
            finish_daily()
            detailed, detailed_path, _ = upload(4, mixed)
            receipt = parent.post(f"{detailed_path}/confirm", headers={**owner, **_key()}, json={"draft_revision": 1})
            assert receipt.status_code == 200
            row, = receipt.json()["confirmed_items"]
            assert row["answer"] == "55" and row["verdict"] == "incorrect"
            assert parent.get(f"{detailed_path}/result", headers=owner).json() == {"status": "pending"}
            assert parent.put(focus, headers=owner, json=set_focus(detailed, times)).json() == {"code": "already_confirmed"}
            assert parent.get(focus, headers=owner).json() == no_focus

            both_document, _, _ = upload(5, mixed)
            both = set_focus(both_document, {"topics": ["division", "multiplication"]})
            assert parent.put(focus, headers=owner, json=both).json() == {"topics": ["multiplication", "division"]}
            assert parent.post(LOGOUT, headers=owner).status_code == 204
            assert parent.get(focus, headers=owner).status_code == 401
            assert parent.put(focus, headers=owner, json=both).status_code == 401
            owner = bearer(login(parent, email, password).access_token)
            assert parent.post(ERASE, headers=owner, json={"password": password}).status_code == 204
            assert parent.put(focus, headers=owner, json=both).status_code == 401
            with engine.connect() as connection:
                assert connection.scalar(select(_FOCUS.c.kid_id).where(_FOCUS.c.kid_id == UUID(kid))) is None
    print("PASS: #224 mixed worksheet topic-only confirmation, future daily mix, detailed review, export and erasure")


def verify_practice_focus_migration(engine: Engine) -> None:
    config = migration_config()
    url = engine.url.render_as_string(hide_password=False)
    family = provision_local_parent(url, "pre-focus@example.test", "synthetic-password")
    now = datetime(2026, 9, 2, 12, tzinfo=UTC)
    with engine.connect() as connection, connection.begin() as transaction:
        lock_migrations(connection)
        config.attributes["connection"] = connection
        command.downgrade(config, "0021_optional_rounds")
        kid = onboarding.create(connection, family, "amber-castle", 1, now).kid_id
        receipt = _seed_receipt(connection, family, kid, now)
        ready = photo_upload.create_upload(
            connection, family, kid, "b" * 64, now, now + timedelta(hours=1), "image/png", b"fixture",
        )
        photo_extraction.publish_draft(connection, ready.photo_id, ready.document_id, _MIXED.model_dump_json(), now)
        command.upgrade(config, "head")
        assert practice_focus.load(connection, family, kid) == (True, None)
        with raises(IntegrityError, match="practice_focus_supported_topics"), connection.begin_nested():
            connection.execute(_FOCUS.insert().values(
                kid_id=kid, document_id=ready.document_id, draft_revision=1, topics=["rounding"],
            ))
        focus = practice_focus.StoredFocus(ready.document_id, 1, ("division",))
        practice_focus.save(connection, kid, focus)
        worksheet_review.dispose(connection, family, ready.document_id, ready.photo_id, "discarded", now)
        assert practice_focus.load(connection, family, kid) == (True, focus)
        command.downgrade(config, "0021_optional_rounds")
        assert not inspect(connection).has_table("practice_focus", schema="public")
        retired = photo_extraction.lock_photo(connection, family, ready.photo_id)
        assert retired is not None and retired.status == "discarded" and retired.purged
        assert receipt == connection.scalar(select(_RECEIPTS.c.id).where(_RECEIPTS.c.family_id == family))
        command.upgrade(config, "head")
        assert practice_focus.load(connection, family, kid) == (True, None)
        transaction.rollback()
    print("PASS: #224 migration roundtrip preserves legacy detailed evidence and does not restore purged drafts")
