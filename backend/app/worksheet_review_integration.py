import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from secrets import token_hex, token_urlsafe
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from pytest import MonkeyPatch
from sqlalchemy import Engine

from app.api import create_app
from app.core.arithmetic import answer_for
from app.core.practice_advice import recommend
from app.family_data_integration import ERASE, EXPORT
from app.kid_auth_integration import COOKIE_ORIGIN, GUARD, _code, _pair, _unlock
from app.numeric_attempt_integration import verify_numeric_attempts
from app.onboarding_integration import PATH as ONBOARDING
from app.onboarding_integration import PAYLOAD
from app.photo_extraction_integration import ScriptedAdapter
from app.photo_upload_integration import FIXTURE
from app.progress_integration import (
    finish_synthetic_session,
    progress_rows,
    verify_progress_reclaim,
)
from app.repositories import progress
from app.repositories.economy import BERLIN
from app.repositories.verdict_disputes import exercise_feedback
from app.services.extraction import extraction_scope
from app.services.llm.provider import ModelProvider
from app.services.llm.worksheet_rows import Transcription
from app.services.parent_auth import provision_local_parent
from app.services.photo_extraction import PhotoExtraction
from app.services.progress import refresh
from app.services.test_photo_sanitization import synthetic_photo
from app.test_api import bearer, login
from app.verdict_dispute_integration import (
    verify_unknown_rule_replay,
    verify_verdict_reports,
)
from app.worksheet_review_routes import WorksheetReceipt


def verify_worksheet_review_postgres(engine: Engine) -> None:
    url = engine.url.render_as_string(hide_password=False)
    password = token_urlsafe()
    email, other_email = "review@example.test", "review-other@example.test"
    family = provision_local_parent(url, email, password)
    other_family = provision_local_parent(url, other_email, password)
    now = datetime(2026, 1, 15, 12, tzinfo=UTC)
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
        app = create_app(auth_clock=lambda: now)
        with TestClient(app) as client, TestClient(app, base_url=COOKIE_ORIGIN) as tablet:
            owner = bearer(login(client, email, password).access_token)
            other = bearer(login(client, other_email, password).access_token)
            profile = client.post(ONBOARDING, json=PAYLOAD,
                                  headers={**owner, "Idempotency-Key": str(uuid4())})
            assert profile.status_code == 200
            kid = profile.json()["kid_id"]
            pin = f"{uuid4().int % 10_000:04d}"
            assert client.put("/api/v1/parent/kid-pin", headers=owner, json={"pin": pin}).status_code == 204
            assert _pair(tablet, _code(client, owner)) == 204
            assert _unlock(tablet, pin) == 200
            practice_path = "/api/v1/kid/practice"
            missions_path = "/api/v1/kid/missions"
            assert client.get(practice_path, headers=owner).status_code == 403
            ready = dict(status="ready", mission=None, daily_completed=False, practice_date="2026-01-15",
                         estimated_minutes=10, remaining_exercises=None)
            assert tablet.get(practice_path).json() == dict(ready, available_mission_types=["daily"])
            assert tablet.post(missions_path, headers={
                **GUARD, "Idempotency-Key": str(uuid4()),
            }, json={"mission_type": "fresh"}).status_code == 409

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
            assert client.get(f"{old_path}/result", headers=owner).json() == {"code": "not_found"}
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
            result_path = f"{path}/result"
            assert client.get(result_path, headers=owner).json() == {"status": "pending"}
            assert tablet.get(result_path).status_code == 403
            assert tablet.get(practice_path).json() == dict(ready, available_mission_types=["daily", "fresh"])

            def start() -> tuple[int, object]:
                result = tablet.post(
                    missions_path, headers={**GUARD, "Idempotency-Key": str(uuid4())},
                    json={"mission_type": "fresh"},
                )
                return result.status_code, result.json()

            with ThreadPoolExecutor(max_workers=2) as pool:
                first_start = pool.submit(start)
                second_start = pool.submit(start)
                first_result = first_start.result(timeout=10)
                second_result = second_start.result(timeout=10)
            assert sorted((first_result[0], second_result[0])) == [200, 201]
            assert first_result[1] == second_result[1] == tablet.get(practice_path).json()["mission"]
            assert tablet.get("/api/v1/kid/treasury").json() == {"balance": 100}
            exported = client.post(EXPORT, headers=owner, json={"password": password}).json()
            assert [doc["receipt"]["id"] for doc in exported["documents"]
                    if doc["receipt"] is not None] == [str(receipt.receipt_id)]
            assert [entry["cause_type"] for entry in exported["ledger_entries"]] == ["starter"]
            mission, = exported["missions"]
            assert mission["source_receipt_id"] == str(receipt.receipt_id)
            assert len({exercise["id"] for exercise in mission["exercises"]}) == 12
            operands = {tuple(sorted(exercise["parameters"]["operands"])) for exercise in mission["exercises"]}
            assert len(operands) == 12 and (28, 47) not in operands
            assert "answer_key" not in str(mission)
            history = f"/api/v1/documents/practice-history?kid_id={kid}"
            calendar = f"/api/v1/documents/practice-calendar?kid_id={kid}"
            started_at = now
            assert not any(d["sessions"] for d in client.get(calendar, headers=owner).json())
            pages = f"/api/v1/documents/confirmed?kid_id={kid}"
            started, = client.get(history, headers=owner).json()
            assert started["status"] == "started" and started["coins"] is None
            assert len(started["exercises"]) == 12
            assert all(e["solution"] is None and not e["answers"] for e in started["exercises"])
            verify_numeric_attempts(tablet, client, mission["id"], owner, password)
            summary = f"/api/v1/documents/progress?kid_id={kid}&locale="
            archive = f"/api/v1/documents/progress-archive?kid_id={kid}&locale="
            settings = {"KNOWDOM_SUMMARY_PROVIDER": "templates"}
            assert refresh(engine, lambda: now, settings)
            german = client.get(summary + "de", headers=owner).json()
            assert not german["updating"] and german["observations"][0]["total"] == 12
            assert german["through_practice_date"] == now.astimezone(BERLIN).date().isoformat()
            assert german["advice"]["target_date"] == german["tomorrow"]
            assert german["advice"]["reason"] == "sparse" and german["advice"]["measured_days"] == 1
            now += timedelta(microseconds=1)
            empty_summary = {
                "updating": False, "observations": [], "through_practice_date": None, "through_sequence": None,
                "through_mission_id": None, "advice": None, "tomorrow": german["tomorrow"],
            }
            empty_archive = {"entries": [], "has_older": False}
            completed_id = mission["id"]
            no_parent = client.get(summary + "en")
            assert no_parent.status_code == 401 and no_parent.json() == {"code": "unauthorized"}
            child_only = tablet.get(summary + "en")
            assert child_only.status_code == 403 and child_only.json() == {"code": "forbidden"}
            assert client.get(archive + "de").status_code == 401
            assert tablet.get(archive + "de").status_code == 403
            assert client.get(archive + "de", headers=other).json() == empty_archive
            for invalid in ("-1", "1.5", "1000001"):
                rejected = client.get(archive + f"de&page={invalid}", headers=owner)
                assert rejected.status_code == 422 and rejected.json() == {"code": "invalid_request"}
            assert client.get(archive + "de&page=1000000", headers=owner).json() == empty_archive
            foreign_page = client.get(archive + "de&page=1", headers=other)
            assert foreign_page.status_code == 200 and foreign_page.headers["cache-control"] == "no-store"
            assert foreign_page.json() == empty_archive
            print("PASS: F-003 archive HTTP validates page bounds and scopes explicit page reads")
            missing_kid = f"/api/v1/documents/progress-archive?kid_id={uuid4()}&locale=de"
            assert client.get(missing_kid, headers=owner).json() == empty_archive
            assert client.get(archive + "en", headers=owner).json() == empty_archive
            assert progress_rows(engine, completed_id) == {"de": True}

            pending_summary = client.get(summary + "en", headers=owner)
            assert pending_summary.status_code == 200 and pending_summary.headers["cache-control"] == "no-store"
            assert pending_summary.json() == {**empty_summary, "updating": True}
            assert client.get(archive + "en", headers=owner).json() == empty_archive
            now = verify_progress_reclaim(engine, completed_id, now)
            ready_summary = client.get(summary + "en", headers=owner)
            assert ready_summary.status_code == 200 and ready_summary.headers["cache-control"] == "no-store"
            assert ready_summary.json() == german
            saved_archive = client.get(archive + "en", headers=owner)
            assert saved_archive.headers["cache-control"] == "no-store"
            archived, = saved_archive.json()["entries"]
            assert archived["mission_id"] == completed_id
            assert (archived["observations"], archived["advice"]) == (german["observations"], german["advice"])
            assert not refresh(engine, lambda: now, settings)
            assert client.get(summary + "en", headers=other).json() == empty_summary

            snapshot = client.post(EXPORT, headers=owner, json={"password": password}).json()
            completed, = snapshot["missions"]
            assert {p["locale"] for p in snapshot["progress"]} == {"de", "en"}
            assert all(p["advice"] == archived["advice"] for p in snapshot["progress"])
            attempt_ids = [
                attempt["id"] for exercise in completed["exercises"] for attempt in exercise["attempts"]
            ]
            other_profile = client.post(ONBOARDING, json=PAYLOAD,
                                        headers={**other, "Idempotency-Key": str(uuid4())})
            assert other_profile.status_code == 200
            assert client.put("/api/v1/parent/kid-pin", headers=other, json={"pin": pin}).status_code == 204
            with TestClient(app, base_url=COOKIE_ORIGIN) as stranger:
                assert _pair(stranger, _code(client, other)) == 204
                assert _unlock(stranger, pin) == 200
                verify_verdict_reports(
                    engine, tablet, stranger, client, owner, completed["id"], attempt_ids,
                    completed["exercises"][0]["id"],
                )
            snapshot = client.post(EXPORT, headers=owner, json={"password": password}).json()
            reported, = snapshot["missions"]
            reports = [
                attempt["dispute"] for exercise in reported["exercises"] for attempt in exercise["attempts"]
                if attempt["dispute"] is not None
            ]
            assert len(reports) == 4
            assert reports[0]["attempt_id"] == attempt_ids[0] and reports[0]["reason"] == "answer"
            assert reports[0]["exercise"]["answer_key"] != "0"
            assert client.post(EXPORT, headers=other, json={"password": password}).json()["missions"] == []
            _, grant = snapshot["ledger_entries"]
            assert client.get(history, headers=other).json() == []
            assert client.get(pages, headers=other).json() == []
            assert client.get(pages, headers=owner).json()[0]["document_id"] == str(receipt.document_id)
            saved = client.get(history, headers=owner)
            assert saved.headers["cache-control"] == "no-store"
            session, = saved.json()
            assert session["active_ms"] == 70_000 and session["exercises"][0]["active_ms"] == 15_000
            days = client.get(calendar, headers=owner).json()
            assert len(days) == 30 and days[-1]["sessions"] == 1 and days[-1]["active_ms"] == 70_000
            assert not any(d["sessions"] for d in client.get(calendar, headers=other).json())
            assert session["coins"] == grant["amount"]
            for item, source in zip(session["exercises"], completed["exercises"], strict=True):
                attempts = source["attempts"]
                assert item["answers"] == [a["answer"] for a in attempts]
                expected = "first" if len(attempts) == 1 else "retry"
                assert item["outcome"] == (expected if attempts[-1]["verdict"] == "correct" else "revealed")
            result = client.get(result_path, headers=owner)
            assert result.headers["cache-control"] == "no-store"
            assert result.json() == {
                "status": "completed", "result_id": completed["id"], "mission_id": completed["id"],
                "source_receipt_id": str(receipt.receipt_id), "document_id": str(receipt.document_id),
                "kid_id": kid, "correct_exercise_count": 11,
                "attempt_ids": attempt_ids,
                "committed_reward_summary": {
                    "mission_completion_entry_id": grant["id"], "mission_completion_amount": grant["amount"],
                },
            }
            assert client.post(EXPORT, headers=owner, json={"password": password}).json() == snapshot
            assert client.get(f"{old_path}/result", headers=owner).json() == {"code": "not_found"}
            foreign = client.get(result_path, headers=other)
            assert foreign.status_code == 404 and foreign.json() == {"code": "not_found"}

            unrelated_path, unrelated_photo = upload(synthetic_photo((11, 12, 13)))
            extraction.process(family, unrelated_photo, ModelProvider(ScriptedAdapter(lambda: fixture)))
            assert client.post(f"{unrelated_path}/confirm", headers={
                **owner, "Idempotency-Key": str(uuid4()),
            }, json=confirmation).status_code == 200
            assert client.get(f"{unrelated_path}/result", headers=owner).json() == {"status": "pending"}
            mixed_path, mixed_photo = upload(synthetic_photo((7, 42, 31)))
            # Independent synthetic reads disagree on row 4, between two agreed printed tasks.
            first_read = Transcription.model_validate_json("""{"rows":[
                 {"kind":"arithmetic","layout":"inline","printed_operator":":","blank_position":"result","operands":[13,3],
                 "answer":"4R1","mark":"incorrect"},
                 {"kind":"arithmetic","layout":"inline","printed_operator":"+","blank_position":"result","operands":[3,4],
                 "answer":"9","mark":"unmarked"},
                 {"kind":"arithmetic","layout":"inline","printed_operator":"×","blank_position":"result","operands":[4,5],
                  "answer":null,"mark":"unmarked"},
                 {"kind":"arithmetic","layout":"inline","printed_operator":"+","blank_position":"first_addend",
                  "operands":[62,80],"answer":"18","mark":"unmarked"},
                 {"kind":"arithmetic","layout":"inline","printed_operator":"+","blank_position":"second_addend",
                  "operands":[34,50],"answer":"17","mark":"unmarked"}
            ],"issues":[]}""")
            reread = first_read.model_dump(mode="json")
            reread["rows"][3].update(blank_position="second_addend", answer="19")
            second_read = Transcription.model_validate_json(json.dumps(reread))
            mixed = first_read.reconcile(second_read).draft(extraction_scope("DE-BB", "taxonomy/v0.1"))
            extraction.process(family, mixed_photo, ModelProvider(ScriptedAdapter(lambda: mixed.model_dump_json().encode())))
            with TestClient(create_app(auth_clock=lambda: now)) as reopened:
                review = reopened.get(mixed_path, headers=owner).json()
            assert review["usable"] == [1, 2, 5] and review["conflicts"] == [1]
            assert review["draft"]["issues"] == ["unsupported_layout"] and review["coverage_allows_confirmation"]
            assert review["draft"]["items"][3] == {
                "kind": "excluded", "page": 1, "ordinal": 4, "reason": "unsupported_layout",
            }
            assert review["draft"]["items"][4]["observed_answer"] == "17"
            assert review["arithmetic_checks"] == [{"ordinal": 5, "expected_answer": 16, "verdict": "incorrect"}]
            refused = client.post(f"{mixed_path}/confirm", headers={**owner, "Idempotency-Key": str(uuid4())},
                                  json={**confirmation, "excluded": review["usable"]})
            assert refused.status_code == 409 and refused.json() == {"code": "draft_not_confirmable"}
            headers = {**owner, "Idempotency-Key": str(uuid4())}
            response = client.post(f"{mixed_path}/confirm", headers=headers,
                                   json={**confirmation, "excluded": [2]})
            assert response.status_code == 200, response.text
            mixed_receipt = response.json()
            selected, missing_addend = mixed_receipt["confirmed_items"]
            assert selected["verdict"] == "correct" and selected["answer"] == "4R1"
            assert missing_addend["ordinal"] == 5 and missing_addend["blank_position"] == "second_addend"
            assert missing_addend["operands"] == [34, 50] and missing_addend["answer"] == "17"
            assert missing_addend["verdict"] == "incorrect"
            assert client.post(f"{mixed_path}/confirm", headers=headers, json=confirmation).status_code == 409
            assert tablet.get(practice_path).json()["status"] == "completed"
            with TestClient(create_app(auth_clock=lambda: now)) as restarted:
                assert restarted.get(result_path, headers=owner).json() == result.json()

            expired_path, expired_photo = upload(synthetic_photo((42, 24, 2)))
            extraction.process(family, expired_photo, ModelProvider(ScriptedAdapter(lambda: fixture)))
            now += timedelta(hours=1)
            fresh_owner = bearer(login(client, email, password).access_token)
            assert client.get(expired_path, headers=fresh_owner).json()["draft"] is None
            assert client.post(f"{expired_path}/confirm", json=confirmation,
                               headers={**fresh_owner, "Idempotency-Key": str(uuid4())}).status_code == 410
            assert client.get(path, headers=fresh_owner).json()["receipt"] == receipt.model_dump(mode="json")
            now += timedelta(days=1)
            fresh_owner = bearer(login(client, email, password).access_token)
            assert _unlock(tablet, pin) == 200
            assert tablet.get(practice_path).json()["status"] == "ready"
            assert start()[0] == 201
            today = tablet.get(practice_path).json()["mission"]
            block_sizes = {b["topic_id"]: len(b["exercise_ids"]) for b in today["blocks"]}
            assert block_sizes == {"A4": 6, "A2": 3, "A3": 3}, block_sizes
            root = f"{missions_path}/{today['mission_id']}"
            retried_addend = None
            for index in range(12):
                prompt = tablet.get(f"{root}/progress").json()["prompt"]
                params = prompt["parameters"]
                endpoint = f"{root}/exercises/{prompt['exercise_id']}/attempts"
                if params.get("blank_position") == "second_addend":
                    assert params["operation"] == "addition" and params["layout"] == "inline"
                    first, total = params["operands"]
                    assert (first, total) != (34, 50)
                    answer = str(total - first)
                    if retried_addend is None:
                        wrong = str(total - first + 1)
                        rejected = tablet.post(endpoint, headers={**GUARD, "Idempotency-Key": str(uuid4())},
                                               json={"phase": 1, "answer": wrong})
                        assert rejected.status_code == 201
                        assert rejected.json()["verdict"] == "incorrect" and rejected.json()["reveal_answer"] is None
                        retry = {**prompt, "phase": 2}
                        with TestClient(create_app(auth_clock=lambda: now), base_url=COOKIE_ORIGIN,
                                        cookies=tablet.cookies) as reopened:
                            assert reopened.get(f"{root}/progress").json()["prompt"] == retry
                            assert reopened.get(mixed_path, headers=fresh_owner).json()["receipt"] == mixed_receipt
                            accepted = reopened.post(endpoint, headers={**GUARD, "Idempotency-Key": str(uuid4())},
                                                     json={"phase": 2, "answer": answer})
                            assert accepted.status_code == 201 and accepted.json()["verdict"] == "correct"
                        retried_addend = (index, wrong, answer, params)
                        continue
                else:
                    assert params["topic_id"] != "A2", "Only the confirmed missing-addend row supplies A2 practice"
                    answer = answer_for(params["operation"], tuple(params["operands"]))
                if params["operation"] == "division":
                    rejected = tablet.post(endpoint, headers={**GUARD, "Idempotency-Key": str(uuid4())},
                                           json={"phase": 1, "answer": "8R"})
                    assert rejected.json() == {"code": "invalid_answer"}
                for phase in range(1, 3 if index == 11 else 2):
                    attempt_key = str(uuid4())
                    submitted = tablet.post(endpoint, headers={**GUARD, "Idempotency-Key": attempt_key},
                                            json={"phase": phase, "answer": "0R0" if index == 11 else answer})
                    assert submitted.status_code == 201
                    assert submitted.json()["verdict"] == ("incorrect" if index == 11 else "correct")
                    if index == 11:
                        if phase == 1:
                            verify_unknown_rule_replay(engine, tablet, endpoint, attempt_key, submitted)
                        replayed = tablet.post(endpoint, headers={**GUARD, "Idempotency-Key": attempt_key},
                                               json={"phase": phase, "answer": "00"})
                        assert replayed.status_code == 200 and replayed.json() == submitted.json()
            for page in (mixed_path, unrelated_path):
                assert client.get(f"{page}/result", headers=fresh_owner).json()["mission_id"] == today["mission_id"]
            exported = client.post(EXPORT, headers=fresh_owner, json={"password": password}).json()
            latest = exported["missions"][-1]
            assert set(latest["source_receipt_ids"]) >= {
                client.get(f"{page}/result", headers=fresh_owner).json()["source_receipt_id"]
                for page in (mixed_path, unrelated_path)
            }
            with TestClient(create_app(auth_clock=lambda: now)) as reopened:
                multi, prior = reopened.get(history, headers=fresh_owner).json()
            assert prior == session and multi["mission_id"] == today["mission_id"]
            assert retried_addend is not None, "Confirmed missing addend must produce a frozen second-addend prompt"
            index, wrong, key_answer, parameters = retried_addend
            saved_addend = multi["exercises"][index]
            assert saved_addend["parameters"] == parameters and saved_addend["outcome"] == "retry"
            assert saved_addend["answers"] == [wrong, key_answer] and saved_addend["solution"] == key_answer
            print("PASS: #175 skipped ambiguous row, confirmed missing addend, persisted retry and completed history")
            assert multi["exercises"][-1]["solution"] == answer
            assert multi["exercises"][-1]["answers"] == ["0R0", "0R0"]
            assert multi["active_ms"] is None
            pending = client.get(summary + "en", headers=fresh_owner).json()
            next_target = (now.astimezone(BERLIN).date() + timedelta(days=1)).isoformat()
            assert pending == {**german, "updating": True, "tomorrow": next_target}
            assert pending["advice"]["target_date"] < pending["tomorrow"]
            days = client.get(calendar, headers=fresh_owner).json()
            assert sum(day["sessions"] for day in days) == 2 and days[-1]["active_ms"] is None
            assert sorted(a["review_rating"] for e in latest["exercises"] for a in e["attempts"]
                          if a["review_rating"]) == ["again", "good", "hard"]
            new_mission = today["mission_id"]
            assert progress_rows(engine, completed["id"]) == {"de": True, "en": True}
            assert progress_rows(engine, new_mission) == {"en": False}
            now = started_at + timedelta(days=30, microseconds=-1)
            extraction.sweep()
            assert progress_rows(engine, completed["id"]) == {"de": True, "en": True}
            assert progress_rows(engine, new_mission) == {"en": False}
            now += timedelta(microseconds=1)
            fresh_owner = bearer(login(client, email, password).access_token)
            assert client.get(history, headers=fresh_owner).json()[-1]["active_ms"] is None
            expired = client.post(EXPORT, headers=fresh_owner, json={"password": password}).json()
            assert expired["missions"][0]["exercises"][0]["attempts"][0]["active_ms"] is None
            assert [p["locale"] for p in expired["progress"]] == ["en"]
            assert client.get(archive + "de", headers=fresh_owner).json() == empty_archive
            extraction.sweep()
            assert progress_rows(engine, completed["id"]) == {"en": True}
            now += timedelta(microseconds=1)
            extraction.sweep()
            assert progress_rows(engine, completed["id"]) == {}
            assert progress_rows(engine, new_mission) == {"en": False}
            print("PASS: F-003 physical sweep keeps snapshots just before 720 hours and deletes at the boundary")

            assert refresh(engine, lambda: now, settings)
            assert progress_rows(engine, new_mission) == {"en": True}
            fresh_other = bearer(login(client, other_email, password).access_token)
            with TestClient(app, base_url=COOKIE_ORIGIN) as stranger:
                assert _pair(stranger, _code(client, fresh_other)) == 204
                assert _unlock(stranger, pin) == 200
                other_mission = finish_synthetic_session(
                    client, stranger, fresh_other, other_family, other_profile.json()["kid_id"], extraction,
                )
            assert refresh(engine, lambda: now, settings)
            assert not refresh(engine, lambda: now, settings)
            assert client.get(summary + "de", headers=fresh_owner).json()["updating"]
            with engine.begin() as worker:
                erased_job = progress.claim(worker, now)
                assert erased_job is not None
                assert (erased_job.mission, erased_job.locale) == (UUID(new_mission), "de")
            other_summary = f"/api/v1/documents/progress?kid_id={other_profile.json()['kid_id']}&locale=en"
            assert client.get(other_summary, headers=fresh_other).json()["updating"]
            with engine.begin() as worker:
                other_job = progress.claim(worker, now)
                assert other_job is not None
                assert (other_job.mission, other_job.locale) == (UUID(other_mission), "en")
                assert other_job.lease == erased_job.lease
            other_export = client.post(EXPORT, headers=fresh_other, json={"password": password}).json()["progress"]
            assert [(p["mission_id"], p["locale"]) for p in other_export] == [(other_mission, "de")]
            assert client.get(other_summary, headers=fresh_owner).json() == {
                **empty_summary, "tomorrow": (now.astimezone(BERLIN).date() + timedelta(days=1)).isoformat(),
            }
            assert progress_rows(engine, new_mission) == {"de": False, "en": True}
            assert client.post(ERASE, headers=fresh_owner, json={"password": password}).status_code == 204
            assert client.get(archive + "en", headers=fresh_owner).status_code == 401
            assert progress_rows(engine, new_mission) == {}
            with engine.begin() as worker:
                progress.save(worker, erased_job, [], recommend(erased_job.day, []), now)
            assert progress_rows(engine, new_mission) == {}
            assert progress_rows(engine, other_mission) == {"de": True, "en": False}
            assert client.post(EXPORT, headers=fresh_other, json={"password": password}).json()["progress"] == other_export
            print("PASS: F-003 erasure removes saved and claimed pending snapshots despite a late save")
            with engine.connect() as connection:
                assert exercise_feedback(connection) == []
            assert client.get(path, headers=fresh_owner).status_code == 401
            assert client.get(result_path, headers=fresh_owner).status_code == 401
            assert client.get(result_path, headers=fresh_other).status_code == 404
            assert client.post(ERASE, headers=other, json={"password": password}).status_code == 401
            assert client.post(ERASE, headers=fresh_other, json={"password": password}).status_code == 204
    print("PASS: F-002 Postgres confirmation, scoped replay, retake, expiry and family erasure")
    print("PASS: PBT-024 receipt-to-result family and document scope, restart and erasure")
