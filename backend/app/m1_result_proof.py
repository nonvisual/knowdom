"""Reconcile the restarted API with the synthetic family's exported records."""
import json
from secrets import token_urlsafe

from httpx2 import Client
from sqlalchemy import MetaData, Table, select

from app.family_data_integration import ERASE, EXPORT
from app.repositories.database import make_engine
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.parent_auth import provision_local_parent
from app.services.verification.arithmetic import verify
from app.taxonomy.catalog import load_taxonomy
from app.test_api import LOGIN, bearer


def verify_result(url: str, port: str, email: str, password: str) -> None:
    if not __debug__:
        raise RuntimeError("The synthetic M1 proof requires Python assertions.")
    other_email, other_password = "other@example.test", token_urlsafe()
    provision_local_parent(url, other_email, other_password)
    with Client(base_url=f"http://127.0.0.1:{port}", trust_env=False) as api:
        def sign_in(address: str, secret: str) -> dict[str, str]:
            response = api.post(LOGIN, json={"email": address, "password": secret})
            return bearer(response.raise_for_status().json()["access_token"])

        owner = sign_in(email, password)
        other = sign_in(other_email, other_password)
        credentials = {"password": password}
        data = api.post(EXPORT, headers=owner, json=credentials).raise_for_status().json()
        kid, = data["kids"]
        document, = data["documents"]
        mission, = data["missions"]
        starter, grant = data["ledger_entries"]
        assert kid["consent"] and document["kid_id"] == mission["kid_id"] == kid["id"]
        receipt = document["receipt"]["id"]
        assert mission["source_receipt_ids"] == [receipt] and mission["completed_at"]
        assert starter["cause_type"] == "starter" and grant["cause_type"] == "mission_complete"
        assert grant["amount"] == 10 and grant["balance_after"] == 110
        catalog = load_taxonomy(document["curriculum_id"], document["taxonomy_version"])
        exercises = mission["exercises"]
        assert len({exercise["id"] for exercise in exercises}) == len(exercises) == 12
        seen: set[tuple[int, ...]] = {(28, 47)}
        for index, exercise in enumerate(exercises):
            draft = ArithmeticDraft.model_validate_json(json.dumps(exercise["parameters"]))
            checked = verify(draft, catalog)
            assert checked.topic_id == "A4" and checked.verifier_version == exercise["verifier_version"]
            assert draft.normalized_operands not in seen
            seen.add(draft.normalized_operands)
            attempts = exercise["attempts"]
            if index == 0:
                assert [a["verdict"] for a in attempts] == ["incorrect", "incorrect"]
            else:
                attempt, = attempts
                assert attempt["verdict"] == "correct" and attempt["answer"] == str(checked.answer)
        saved = [a for e in exercises for a in e["attempts"]]
        report, = [a["dispute"] for a in saved if a["dispute"]]
        assert report["attempt_id"] == saved[2]["id"]
        path = f"/api/v1/documents/{document['id']}/result"
        assert api.get(path, headers=other).status_code == 404
        result = api.get(path, headers=owner).raise_for_status().json()
        assert result["source_receipt_id"] == receipt and result["mission_id"] == mission["id"]
        assert result["attempt_ids"] == [a["id"] for a in saved]
        assert result["correct_exercise_count"] == 11
        assert result["committed_reward_summary"]["mission_completion_entry_id"] == grant["id"]
        assert api.post(ERASE, headers=owner, json=credentials).status_code == 204
        assert api.get(path, headers=owner).status_code == 401
        assert api.post(EXPORT, headers=owner, json=credentials).status_code == 401
        assert api.post(EXPORT, headers=other, json={"password": other_password}).status_code == 200
    engine = make_engine(url)
    try:
        with engine.connect() as connection:
            metadata = MetaData()
            for name in (
                "kids", "consent_records", "documents", "photos", "temporary_photo_bytes",
                "temporary_photo_drafts", "worksheet_receipts", "missions", "mission_pages",
                "mission_exercises", "mission_attempts", "mission_topic_reviews", "verdict_disputes",
                "economy_entry", "economy_treasury",
            ):
                table = Table(name, metadata, schema="public", autoload_with=connection)
                assert connection.execute(select(table).limit(1)).first() is None, name
    finally:
        engine.dispose()
    print("PASS: restarted result, 12 verified A4 exercises, attempts, dispute, reward, isolation and erasure")
