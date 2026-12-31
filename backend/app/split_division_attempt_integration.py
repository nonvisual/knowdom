"""Synthetic authoring fixture; real Postgres, authentication, attempts and disputes."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from io import BytesIO
from secrets import token_hex, token_urlsafe
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from httpx2 import Response
from PIL import Image, ImageDraw
from pytest import MonkeyPatch
from sqlalchemy import Engine

from app.api import create_app
from app.core.arithmetic import SPLIT_DIVISION_LAYOUT
from app.integration_support import isolated_stack
from app.kid_auth_integration import COOKIE_ORIGIN, GUARD, _code, _pair, _unlock
from app.migrations import migrate
from app.onboarding_integration import PATH as ONBOARDING
from app.onboarding_integration import PAYLOAD
from app.photo_extraction_integration import ScriptedAdapter
from app.repositories import family_data, first_mission, split_division_test_support
from app.repositories.database import make_engine
from app.services.exercise_contracts import verify
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.llm.provider import ModelProvider
from app.services.mission_publication import freeze_exercise
from app.services.parent_auth import provision_local_parent
from app.services.photo_extraction import PhotoExtraction
from app.taxonomy.catalog import load_taxonomy
from app.test_api import bearer, login


def _key() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid4())}


def _answer(left: str = "20", right: str = "1", total: str = "21") -> dict[str, str]:
    return {"layout": SPLIT_DIVISION_LAYOUT, "left": left, "right": right, "total": total}


def _confirmed_source(
    engine: Engine, client: TestClient, owner: dict[str, str], family: UUID, kid: UUID, now: datetime,
) -> first_mission.MissionSource:
    picture = Image.new("RGB", (580, 320), "white")
    ImageDraw.Draw(picture).multiline_text(
        (20, 20), "84 : 4 = 21\n84 = 80 + 4\n80 : 4 = 19\n4 : 4 = 2\n19 + 2 = 21", fill="black", font_size=16,
    )
    data = BytesIO()
    picture.save(data, format="PNG")
    photo = client.post(f"/api/v1/kids/{kid}/documents", content=data.getvalue(), headers={
        **owner, **_key(), "Content-Type": "image/png", "X-Photo-Attestation": "1",
    })
    assert photo.status_code == 202
    upload = photo.json()
    fixture = b"""{
        "schema_version": "vision-extraction.v3", "curriculum_id": "DE-BB", "taxonomy_version": "taxonomy/v0.1",
        "coverage": "complete", "issues": [], "items": [{
            "kind": "a3_split_division_v1", "ordinal": 1, "page": 1, "topic_id": "A3", "observed_mark": "incorrect",
            "dividend": 84, "divisor": 4, "left_part": 80, "right_part": 4,
            "observed_left": "19", "observed_right": "2", "observed_total": "21"
        }]
    }"""
    PhotoExtraction(engine, lambda: now).process(
        family, UUID(upload["photo_id"]), ModelProvider(ScriptedAdapter(lambda: fixture)),
    )
    confirmed = client.post(f"/api/v1/documents/{upload['document_id']}/confirm",
                            headers={**owner, **_key()}, json={"draft_revision": 1})
    assert confirmed.status_code == 200, confirmed.text
    [item] = confirmed.json()["confirmed_items"]
    assert item["kind"] == SPLIT_DIVISION_LAYOUT and item["draft"]["operands"] == [84, 4, 80, 4]
    with engine.connect() as connection:
        return first_mission.sources(connection, family, kid, now)["fresh"]


def _publish(
    engine: Engine, kid: UUID, now: datetime, source: first_mission.MissionSource, *, mixed: bool = False,
) -> tuple[UUID, UUID]:
    # Pin the verified golden operands without depending on worksheet selection.
    # This fixture is not evidence that the authoring path recognizes or selects splits.
    receipt = source.pages[0].receipt_id
    draft = ArithmeticDraft(topic_id="A3", layout=SPLIT_DIVISION_LAYOUT, operation="division", operands=(84, 4, 80, 4))
    catalog = load_taxonomy(source.curriculum_id, source.taxonomy_version)
    exercise = freeze_exercise(receipt, verify(draft, catalog), {})
    assert exercise.answer == "20|1|21"
    ordinary = tuple(
        freeze_exercise(receipt, verify(ArithmeticDraft(
            topic_id="A3", layout="inline", operation="division", operands=operands,
        ), catalog), {}) for operands in ((24, 6), (19, 4))
    ) if mixed else ()
    exercises = (exercise, *ordinary)
    mission_id = uuid4()
    mission = first_mission.MissionSnapshot(
        mission_id, receipt, now.date(), 1, "started", ("A3",) * len(exercises), tuple(e.id for e in exercises),
    )
    with engine.begin() as connection:
        first_mission.save(connection, kid, mission, now, exercises, source)
    return mission_id, exercise.id


def _invalid_answers(tablet: TestClient, attempts: str, progress: str) -> None:
    initial = tablet.get(progress).json()
    assert initial["prompt"]["phase"] == 1
    assert initial["prompt"]["parameters"] == {
        "layout": SPLIT_DIVISION_LAYOUT, "operation": "division", "operands": [84, 4, 80, 4], "topic_id": "A3",
    }
    assert "split_retry" not in initial["prompt"] and initial["reward"] is None
    headers = {**GUARD, **_key()}
    for bad in (
        "21", "20|1|21", {"layout": SPLIT_DIVISION_LAYOUT, "total": "21"},
        {"layout": SPLIT_DIVISION_LAYOUT, "left": "20", "right": "1"},
        {**_answer(), "layout": "inline"}, {**_answer(), "solution": "21"},
        {**_answer(), "left": 20}, _answer(right=""), _answer(left="1e1"),
        _answer(left="20|1", right="1"), _answer(left="9" * 32, right="9" * 32),
    ):
        response = tablet.post(attempts, headers=headers, json={"phase": 1, "answer": bad})
        assert response.status_code == 422 and response.json() == {"code": "invalid_answer"}, response.text
    for bad_json in (
        '{"phase":1,"answer":{"layout":"a3_split_division_v1","left":"0","left":"20","right":"1","total":"21"}}',
        '{"phase":1,"answer":"21","answer":{"layout":"a3_split_division_v1","left":"20","right":"1","total":"21"}}',
        '{"phase":1,"answer":{"layout":"a3_split_division_v1",',
    ):
        response = tablet.post(attempts, headers={**headers, "Content-Type": "application/json"}, content=bad_json)
        assert response.status_code == 422 and response.json() == {"code": "invalid_answer"}, response.text
    assert tablet.get(progress).json() == initial


def _submit(tablet: TestClient, path: str, phase: int, answer: dict[str, str], key: dict[str, str]) -> Response:
    return tablet.post(path, headers={**GUARD, **key}, json={"phase": phase, "answer": answer, "active_ms": 8_000})


def _report(tablet: TestClient, mission: str, attempt: str) -> Response:
    return tablet.post(f"{mission}/attempts/{attempt}/dispute", headers=GUARD, json={"reason": "answer"})


def _first_two_cases(
    engine: Engine, tablet: TestClient, reopened: TestClient, mission: UUID, exercise: UUID, reveal: bool,
) -> None:
    root = f"/api/v1/kid/missions/{mission}"
    progress, attempts = f"{root}/progress", f"{root}/exercises/{exercise}/attempts"
    _invalid_answers(tablet, attempts, progress)
    first_key = _key()
    first_answer, wrong = (_answer(total="22"), "total") if reveal else (_answer("19", "2"), "left")
    first = _submit(tablet, attempts, 1, first_answer, first_key)
    assert first.status_code == 201
    result = first.json()
    assert result["verdict"] == "incorrect" and result["reveal_answer"] is None
    assert result["rule_version"] == "split-division.v1"
    retry = result["progress"]["prompt"]
    assert retry["phase"] == 2 and retry["remaining"] == 1
    assert retry["split_retry"] == {**{field: first_answer[field] for field in ("left", "right", "total")},
                                    "wrong": wrong}
    assert reopened.get(progress).json() == result["progress"]
    assert _submit(reopened, attempts, 1, first_answer, first_key).json() == result
    equivalent = {**first_answer, "left": f"00{first_answer['left']}"}
    lost_response = _submit(reopened, attempts, 1, equivalent, _key())
    assert lost_response.status_code == 200 and lost_response.json() == result
    conflict = _submit(reopened, attempts, 1, _answer(), _key())
    assert conflict.status_code == 409 and conflict.json() == {"code": "idempotency_conflict"}
    report = _report(reopened, root, result["attempt_id"])
    assert report.status_code == 201 and _report(reopened, root, result["attempt_id"]).json() == report.json()
    with engine.connect() as connection:
        status, verdict, reported_answer = split_division_test_support.dispute_outcome(
            connection, UUID(report.json()["dispute_id"]),
        )
        assert (status, verdict, reported_answer) == ("maintainer_review", "incorrect", result["answer"])

    answer = _answer(right="2") if reveal else _answer()
    with ThreadPoolExecutor(max_workers=2) as pool:
        requests = [pool.submit(_submit, reopened, attempts, 2, answer, _key()) for _ in range(2)]
        results = [request.result(timeout=10) for request in requests]
    assert sorted(response.status_code for response in results) == [200, 201]
    assert results[0].json() == results[1].json()
    final = results[0].json()
    assert final["verdict"] == ("incorrect" if reveal else "correct")
    assert final["reveal_answer"] == ("20|1|21" if reveal else None)
    assert final["progress"]["status"] == "completed" and final["progress"]["prompt"] is None
    _assert_outcome(engine, mission, exercise, "again" if reveal else "hard", 2)


def _assert_outcome(engine: Engine, mission: UUID, exercise: UUID, rating: str, tries: int) -> None:
    with engine.connect() as connection:
        rows = split_division_test_support.attempt_reviews(connection, exercise)
        first_failure = ((1, 8_000, None, None),) if tries == 2 else ()
        assert rows == (*first_failure, (tries, 8_000, "A3:exact", rating))
        assert split_division_test_support.grant_count(connection, mission) == 1


def _frozen_dispute(engine: Engine, tablet: TestClient, mission: UUID, exercise: UUID) -> None:
    root = f"/api/v1/kid/missions/{mission}"
    submitted = _submit(tablet, f"{root}/exercises/{exercise}/attempts", 1, _answer(), _key())
    assert submitted.status_code == 201 and submitted.json()["verdict"] == "correct"
    current = submitted.json()["progress"]
    for operands, answer in (([24, 6], "4"), ([19, 4], "4R3")):
        prompt = current["prompt"]
        assert prompt["parameters"]["operands"] == operands
        assert "split_retry" not in prompt and current["reward"] is None
        path = f"{root}/exercises/{prompt['exercise_id']}/attempts"
        invalid = _submit(tablet, path, 1, _answer(), _key())
        assert invalid.status_code == 422 and invalid.json() == {"code": "invalid_answer"}
        accepted = tablet.post(path, headers={**GUARD, **_key()}, json={"phase": 1, "answer": answer})
        assert accepted.status_code == 201 and accepted.json()["verdict"] == "correct"
        assert accepted.json()["rule_version"] == "quotient-remainder.v1"
        current = accepted.json()["progress"]
    assert current["prompt"] is None and current["status"] == "completed"
    _assert_outcome(engine, mission, exercise, "good", 1)
    attempt = UUID(submitted.json()["attempt_id"])
    with engine.begin() as connection:
        split_division_test_support.inject_frozen_dispute_case(connection, attempt, exercise)
    report = _report(tablet, root, str(attempt))
    assert report.status_code == 201
    with engine.connect() as connection:
        outcome = split_division_test_support.dispute_outcome(connection, UUID(report.json()["dispute_id"]))
        assert outcome == ("eligible_for_remediation", "incorrect", "20|1|21")
        assert split_division_test_support.mission_reviews(connection, mission) == (
            ("A3:exact", "good"), ("A3:remainder", "good"),
        )
    _assert_outcome(engine, mission, exercise, "good", 1)


def verify_split_division_attempts(engine: Engine) -> None:
    url = engine.url.render_as_string(hide_password=False)
    password, email, pin = token_urlsafe(), "split-division-attempts@example.test", "0721"
    family = provision_local_parent(url, email, password)
    now = datetime(2026, 1, 15, 12, tzinfo=UTC)
    with MonkeyPatch.context() as config:
        config.setenv("KNOWDOM_DATABASE_URL", url)
        config.setenv("KNOWDOM_PARENT_AUTH_KEY", token_hex(32))
        config.setenv("KNOWDOM_SYNTHETIC_ONBOARDING", "1")
        app = create_app(auth_clock=lambda: now)
        with TestClient(app) as client, TestClient(app, base_url=COOKIE_ORIGIN) as tablet:
            owner = bearer(login(client, email, password).access_token)
            profile = client.post(ONBOARDING, json=PAYLOAD, headers={**owner, **_key()})
            assert profile.status_code == 200
            kid = UUID(profile.json()["kid_id"])
            assert client.put("/api/v1/parent/kid-pin", headers=owner, json={"pin": pin}).status_code == 204
            assert _pair(tablet, _code(client, owner)) == 204
            source = _confirmed_source(engine, client, owner, family, kid, now)
            for reveal in (False, True):
                assert _unlock(tablet, pin) == 200
                mission, exercise = _publish(engine, kid, now, source)
                with TestClient(create_app(auth_clock=lambda: now), base_url=COOKIE_ORIGIN,
                                cookies=tablet.cookies) as reopened:
                    _first_two_cases(engine, tablet, reopened, mission, exercise, reveal)
                now += timedelta(days=1)
            assert _unlock(tablet, pin) == 200
            mission, exercise = _publish(engine, kid, now, source, mixed=True)
            _frozen_dispute(engine, tablet, mission, exercise)
    # Direct extraction leaves the upload job queued, which blocks teacher preparation across families.
    with engine.begin() as connection:
        family_data.erase(connection, family)
    print("PASS: real Postgres split attempts, retry/reload, one grant, and frozen dispute replay")


def verify_split_division_local() -> None:
    with isolated_stack(native_postgres=True) as env:
        url = env["KNOWDOM_DATABASE_URL"]
        migrate(url, "upgrade")
        engine = make_engine(url, hide_parameters=True)
        try:
            verify_split_division_attempts(engine)
            from app.split_worksheet_integration import verify_split_worksheet_journey

            verify_split_worksheet_journey(engine)
        finally:
            engine.dispose()
