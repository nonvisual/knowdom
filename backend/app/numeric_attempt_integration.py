from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from fastapi.testclient import TestClient
from httpx2 import Response
from pytest import MonkeyPatch
from sqlalchemy import Connection

from app.core.economy.ledger import LedgerCommand, LedgerEntry, TreasuryScope
from app.determinism import Clock
from app.kid_auth_integration import GUARD
from app.repositories import economy


def verify_numeric_attempts(
    tablet: TestClient, parent: TestClient, mission: str, owner: dict[str, str], password: str,
) -> None:
    root = f"/api/v1/kid/missions/{mission}"
    progress = f"{root}/progress"
    assert parent.get(progress, headers=owner).status_code == 403
    current = tablet.get(progress).json()
    assert current["status"] == "started" and current["reward"] is None
    first = current["prompt"]
    first_id = first["exercise_id"]

    def submit(exercise: str, phase: int, answer: str, key: str | None = None) -> Response:
        return tablet.post(f"{root}/exercises/{exercise}/attempts",
                           headers={**GUARD, "Idempotency-Key": key or str(uuid4())},
                           json={"phase": phase, "answer": answer, "active_ms": phase * 5000})

    assert submit(first_id, 2, "0").json() == {"code": "exercise_not_current"}
    assert submit(first_id, 1, "1e1").json() == {"code": "invalid_answer"}
    assert submit(str(uuid4()), 1, "0").status_code == 404
    first_key = str(uuid4())
    failure = submit(first_id, 1, "0", first_key)
    assert failure.status_code == 201
    assert failure.json()["verdict"] == "incorrect" and failure.json()["reveal_answer"] is None
    assert failure.json()["progress"]["prompt"]["phase"] == 2
    assert submit(first_id, 1, "0,0", first_key).json()["attempt_id"] == failure.json()["attempt_id"]
    assert submit(first_id, 1, "1", first_key).json() == {"code": "idempotency_conflict"}
    second_failure = submit(first_id, 2, "0")
    assert second_failure.status_code == 201
    assert second_failure.json()["reveal_answer"] == str(sum(first["parameters"]["operands"]))

    for _ in range(10):
        prompt = tablet.get(progress).json()["prompt"]
        answer = str(sum(prompt["parameters"]["operands"]))
        result = submit(prompt["exercise_id"], 1, answer)
        assert result.status_code == 201 and result.json()["verdict"] == "correct"
        assert result.json()["progress"]["reward"] is None

    final = tablet.get(progress).json()["prompt"]
    final_id = final["exercise_id"]
    answer = str(sum(final["parameters"]["operands"]))
    apply = economy.apply

    def fail_after_grant(
        connection: Connection, scope: TreasuryScope, command: LedgerCommand,
        request_key: str, clock: Clock,
    ) -> LedgerEntry:
        apply(connection, scope, command, request_key, clock)
        raise RuntimeError("Simulated failure before the transaction commits")

    with MonkeyPatch.context() as inject:
        inject.setattr(economy, "apply", fail_after_grant)
        with TestClient(tablet.app, base_url=str(tablet.base_url), cookies=tablet.cookies,
                        raise_server_exceptions=False) as failing:
            response = failing.post(f"{root}/exercises/{final_id}/attempts",
                                    headers={**GUARD, "Idempotency-Key": str(uuid4())},
                                    json={"phase": 1, "answer": answer})
            assert response.status_code == 500
    assert tablet.get(progress).json()["prompt"] == final
    assert tablet.get("/api/v1/kid/treasury").json() == {"balance": 100}

    with ThreadPoolExecutor(max_workers=2) as pool:
        one = pool.submit(submit, final_id, 1, answer)
        two = pool.submit(submit, final_id, 1, answer)
        results = [one.result(timeout=10), two.result(timeout=10)]
    assert sorted(result.status_code for result in results) == [200, 201]
    assert results[0].json() == results[1].json()
    completed = tablet.get(progress).json()
    assert completed == {
        "status": "completed", "prompt": None,
        "reward": {"amount": 5, "balance_after": 105, "material": "new", "bonus": "none", "bonus_amount": 0},
    }

    exported = parent.post("/api/v1/data/export", headers=owner, json={"password": password}).json()
    [snapshot] = exported["missions"]
    assert snapshot["completed_at"]
    attempts = [attempt for exercise in snapshot["exercises"] for attempt in exercise["attempts"]]
    assert len(attempts) == 13
    assert [attempt["active_ms"] for attempt in attempts] == [5000, 10000] + [5000] * 11
    assert [attempt["review_rating"] for attempt in attempts if attempt["review_rating"]] == ["again"]
    assert [entry["cause_type"] for entry in exported["ledger_entries"]] == ["starter", "mission_complete"]
    print("PASS: F-014 exact verdict, concurrent completion, reward rollback/retry and one daily review input")
