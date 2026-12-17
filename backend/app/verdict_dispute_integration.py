from concurrent.futures import ThreadPoolExecutor
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import Engine, column, table

from app.kid_auth_integration import GUARD
from app.repositories.verdict_disputes import exercise_feedback


def verify_verdict_reports(
    engine: Engine, tablet: TestClient, stranger: TestClient, parent: TestClient,
    owner: dict[str, str], mission: str, attempt_ids: list[str], first_exercise: str,
) -> None:
    root = f"/api/v1/kid/missions/{mission}/attempts"
    first, second, third, fourth, *_ = attempt_ids
    path = f"{root}/{first}/dispute"
    body = {"reason": "answer"}
    assert parent.post(path, headers={**owner, **GUARD}, json=body).status_code == 403
    assert stranger.post(path, headers=GUARD, json=body).status_code == 404
    assert tablet.post(path, json=body).status_code != 201
    assert tablet.post(f"{root}/{uuid4()}/dispute", headers=GUARD, json=body).status_code == 404
    assert tablet.post(path, headers=GUARD, json={**body, "verdict": "correct"}).status_code == 422

    def report(attempt: str, reason: str) -> Response:
        return tablet.post(f"{root}/{attempt}/dispute", headers=GUARD, json={"reason": reason})

    exercises = table("mission_exercises", column("id"), column("answer_key"), schema="public")
    with engine.begin() as connection:
        connection.execute(exercises.update().where(exercises.c.id == UUID(first_exercise)).values(answer_key="0"))

    retry_key = str(uuid4())
    for equivalent in ("0,00", "000"):
        retry = tablet.post(
            f"/api/v1/kid/missions/{mission}/exercises/{first_exercise}/attempts",
            headers={**GUARD, "Idempotency-Key": retry_key}, json={"phase": 1, "answer": equivalent},
        )
        assert retry.status_code == 200 and retry.json()["attempt_id"] == first
        assert retry.json()["verdict"] == "incorrect"

    filed = report(first, "answer")
    assert filed.status_code == 201 and filed.headers["cache-control"] == "no-store"
    assert report(second, "wording").status_code == 201
    with ThreadPoolExecutor(max_workers=2) as pool:
        requests = [pool.submit(report, attempt, "rule") for attempt in (third, fourth)]
        assert [request.result(timeout=10).status_code for request in requests] == [201, 201]
    duplicate = report(first, "rule")
    assert duplicate.status_code == 200 and duplicate.json() == filed.json()
    with engine.connect() as connection:
        feedback = exercise_feedback(connection)
    assert len(feedback) == 4
    assert any(filed.json()["dispute_id"] in report_json and "maintainer_review" in report_json
               for report_json in feedback)
    print("PASS: F-014 scoped exercise feedback, fourth report and deduplicated retry")
