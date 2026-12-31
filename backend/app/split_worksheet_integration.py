"""Synthetic photograph and scripted reads; real upload, confirmation, selection and Postgres results."""

import json
from datetime import UTC, datetime
from io import BytesIO
from secrets import token_hex, token_urlsafe
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from pytest import MonkeyPatch
from sqlalchemy import Engine

from app.api import create_app
from app.core.arithmetic import SPLIT_DIVISION_LAYOUT
from app.family_data_integration import ERASE
from app.kid_auth_integration import COOKIE_ORIGIN, GUARD, _code, _pair, _unlock
from app.onboarding_integration import PATH as ONBOARDING
from app.onboarding_integration import PAYLOAD
from app.photo_extraction_integration import ScriptedAdapter
from app.repositories import (
    first_mission,
    numeric_attempts,
    split_division_test_support,
)
from app.services.exercise_contracts import verify
from app.services.extraction import extraction_scope
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.llm.provider import ModelProvider
from app.services.llm.worksheet_reader import ANCHORED_VISION_PROMPTS, read_worksheet
from app.services.llm.worksheet_rows import Transcription
from app.services.mission_publication import freeze_exercise
from app.services.parent_auth import provision_local_parent
from app.services.photo_extraction import PhotoExtraction
from app.taxonomy.catalog import load_taxonomy
from app.test_api import bearer, login
from app.worksheet_review_routes import WorksheetReceipt


def _key() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid4())}


def _upload_and_confirm(
    engine: Engine, parent: TestClient, owner: dict[str, str], kid: UUID, family: UUID, now: datetime,
) -> tuple[str, str]:
    page = Image.new("RGB", (580, 320), "white")
    ImageDraw.Draw(page).multiline_text(
        (20, 20), "84 : 4 = 21\n   84 = 80 + 4\n   80 : 4 = 19\n    4 : 4 = 2", fill="black", font_size=16,
    )
    pixels = BytesIO()
    page.save(pixels, format="PNG")
    response = parent.post(f"/api/v1/kids/{kid}/documents", content=pixels.getvalue(), headers={
        **owner, **_key(), "Content-Type": "image/png", "X-Photo-Attestation": "1",
    })
    assert response.status_code == 202
    upload = response.json()
    row: dict[str, object] = {
        "kind": SPLIT_DIVISION_LAYOUT, "dividend": 84, "divisor": 4, "left_part": 80, "right_part": 4,
        "observed_left": "19", "observed_right": "2", "observed_total": "21", "mark": "correct",
    }

    def observe(candidate: dict[str, object]) -> Transcription:
        return Transcription.model_validate_json(json.dumps({"rows": [candidate], "issues": []}))

    reads = iter((observe(row), observe({**row, "mark": "incorrect"})))
    extraction = read_worksheet(lambda _instruction, _context: next(reads), ANCHORED_VISION_PROMPTS, repair=False)
    draft = extraction.draft(extraction_scope("DE-BB", "taxonomy/v0.1"))
    PhotoExtraction(engine, lambda: now).process(
        family, UUID(upload["photo_id"]), ModelProvider(ScriptedAdapter(lambda: draft.model_dump_json().encode())),
    )
    path = f"/api/v1/documents/{upload['document_id']}"
    review = parent.get(path, headers=owner).json()
    [item] = review["draft"]["items"]
    assert review["usable"] == [1] and review["topics"] == [] and review["receipt"] is None
    assert (item["kind"], item["observed_mark"]) == (SPLIT_DIVISION_LAYOUT, "uncertain")
    body = {"draft_revision": review["draft_revision"]}
    rejected = parent.post(f"{path}/confirm", headers={**owner, **_key()}, json={**body, "excluded": [1]})
    assert rejected.status_code == 409 and rejected.json() == {"code": "draft_not_confirmable"}
    headers = {**owner, **_key()}
    confirmation = parent.post(f"{path}/confirm", headers=headers, json=body)
    assert confirmation.status_code == 200
    receipt = confirmation.json()
    replay = parent.post(f"{path}/confirm", headers=headers, json=body)
    assert replay.status_code == 200, replay.text
    assert WorksheetReceipt.model_validate_json(replay.content) == WorksheetReceipt.model_validate_json(
        confirmation.content,
    )
    assert parent.get(path, headers=owner).json()["draft"] is None
    [confirmed] = receipt["confirmed_items"]
    assert confirmed["kind"] == SPLIT_DIVISION_LAYOUT and confirmed["draft"]["operands"] == [84, 4, 80, 4]
    assert (confirmed["answer"], confirmed["verdict"]) == ("19|2|21", "incorrect")
    return path, str(receipt["receipt_id"])


def _play(tablet: TestClient, mission: str, pin: str) -> tuple[str, list[str], dict[str, object]]:
    root = f"/api/v1/kid/missions/{mission}"
    progress = tablet.get(f"{root}/progress").json()
    prompt = progress["prompt"]
    parameters = prompt["parameters"]
    assert prompt["phase"] == 1 and prompt["remaining"] == 12
    assert parameters["layout"] == SPLIT_DIVISION_LAYOUT and "split_retry" not in prompt
    assert prompt["ordinary_review"] is False
    dividend, divisor, left, right = parameters["operands"]
    assert [dividend, divisor] != [84, 4]
    correct = {"layout": SPLIT_DIVISION_LAYOUT, "left": str(left // divisor),
               "right": str(right // divisor), "total": str(dividend // divisor)}
    wrong = {**correct, "left": str(left // divisor - 1), "right": str(right // divisor + 1)}
    attempts = f"{root}/exercises/{prompt['exercise_id']}/attempts"
    key = {**GUARD, **_key()}
    first = tablet.post(attempts, headers=key, json={"phase": 1, "answer": wrong})
    assert first.status_code == 201 and first.json()["verdict"] == "incorrect"
    assert tablet.post("/api/v1/kid/lock", headers=GUARD).status_code == 204
    assert _unlock(tablet, pin) == 200
    reopened = tablet.get(f"{root}/progress").json()
    assert reopened == first.json()["progress"]
    assert reopened["prompt"]["split_retry"]["wrong"] == "left"
    replay = tablet.post(attempts, headers=key, json={"phase": 1, "answer": wrong})
    assert replay.status_code == 200 and replay.json() == first.json()
    retry = tablet.post(attempts, headers={**GUARD, **_key()}, json={"phase": 2, "answer": correct})
    assert retry.status_code == 201 and retry.json()["verdict"] == "correct"
    progress = retry.json()["progress"]
    for remaining in reversed(range(1, 12)):
        prompt = progress["prompt"]
        params = prompt["parameters"]
        assert prompt["remaining"] == remaining and params["layout"] == "inline"
        assert "split_retry" not in prompt and prompt["ordinary_review"] is True
        if remaining == 11:
            assert tablet.get(f"{root}/progress").json() == progress
        numerator, denominator = params["operands"]
        assert numerator % denominator == 0
        ordinary = tablet.post(f"{root}/exercises/{prompt['exercise_id']}/attempts", headers={**GUARD, **_key()},
                               json={"phase": 1, "answer": str(numerator // denominator)})
        assert ordinary.status_code == 201 and ordinary.json()["verdict"] == "correct"
        progress = ordinary.json()["progress"]
    assert progress["status"] == "completed" and progress["reward"]["material"] == "new"
    return retry.json()["exercise_id"], [first.json()["attempt_id"], retry.json()["attempt_id"]], parameters


def _legacy_reward_eligibility(engine: Engine, family: UUID, kid: UUID, now: datetime) -> None:
    # Older worksheet rounds can have a source at mission level, yet no source on
    # their final exercise. They must keep the original reward eligibility.
    with engine.begin() as connection:
        source = first_mission.sources(connection, family, kid, now)["reinforcement"]
        receipt = source.pages[0].receipt_id
        catalog = load_taxonomy(source.curriculum_id, source.taxonomy_version)
        exercises = tuple(
            freeze_exercise(link, verify(ArithmeticDraft(
                topic_id="A3", layout="inline", operation="division", operands=operands,
            ), catalog), {}, curriculum_help=False)
            for link, operands in ((receipt, (24, 6)), (None, (19, 4)))
        )
        day = now.date()
        mission = first_mission.MissionSnapshot(
            uuid4(), receipt, day, first_mission.next_sequence(connection, kid, day), "started", ("A3", "A3"),
            tuple(item.id for item in exercises),
        )
        first_mission.save(connection, kid, mission, now, exercises, source)
        linked, legacy = (numeric_attempts.rule(connection, family, kid, mission.id, item.id) for item in exercises)
        assert linked is not None and linked.has_frozen_source
        assert legacy is not None and not legacy.has_frozen_source


def verify_split_worksheet_journey(engine: Engine) -> None:
    url = engine.url.render_as_string(hide_password=False)
    email, password, pin = "split-worksheet@example.test", token_urlsafe(), "0844"
    now = datetime(2026, 1, 15, 12, tzinfo=UTC)
    family = provision_local_parent(url, email, password)
    with MonkeyPatch.context() as config:
        config.setenv("KNOWDOM_DATABASE_URL", url)
        config.setenv("KNOWDOM_PARENT_AUTH_KEY", token_hex(32))
        config.setenv("KNOWDOM_SYNTHETIC_ONBOARDING", "1")
        app = create_app(auth_clock=lambda: now)
        with TestClient(app) as parent, TestClient(app, base_url=COOKIE_ORIGIN) as tablet:
            owner = bearer(login(parent, email, password).access_token)
            profile = parent.post(ONBOARDING, json=PAYLOAD, headers={**owner, **_key()})
            assert profile.status_code == 200
            kid = UUID(profile.json()["kid_id"])
            assert parent.put("/api/v1/parent/kid-pin", headers=owner, json={"pin": pin}).status_code == 204
            assert _pair(tablet, _code(parent, owner)) == 204
            assert _unlock(tablet, pin) == 200
            document, receipt = _upload_and_confirm(engine, parent, owner, kid, family, now)
            result_path = f"{document}/result"
            assert parent.get(result_path, headers=owner).json() == {"status": "pending"}
            started = tablet.post("/api/v1/kid/missions/side", headers={**GUARD, **_key()}, json={
                "practice_date": now.date().isoformat(), "latest_side_mission_id": None,
                "selection": {"mode": "worksheet", "mission_type": "fresh"},
            })
            assert started.status_code == 201, started.text
            mission: str = started.json()["mission_id"]
            assert started.json()["source_receipt_id"] == receipt
            exercise, attempts, parameters = _play(tablet, mission, pin)
            result = parent.get(result_path, headers=owner).json()
            assert result["status"] == "completed" and result["source_receipt_id"] == receipt
            assert result["mission_id"] == mission and result["correct_exercise_count"] == 12
            assert len(result["attempt_ids"]) == 13 and result["attempt_ids"][:2] == attempts
            split = result["split_division"]
            assert split["parameters"] == parameters and split["outcome"] == "retry"
            assert len(split["answers"]) == 2 and split["answers"][1] == split["solution"]
            [history] = parent.get(f"/api/v1/documents/practice-history?kid_id={kid}", headers=owner).json()
            assert len(history["exercises"]) == 12
            assert history["exercises"][0]["outcome"] == "retry"
            assert all(item["ordinary_review"] for item in history["exercises"][1:])
            assert parent.get(result_path, headers=owner).json() == result
            with engine.connect() as connection:
                reviews = split_division_test_support.attempt_reviews(connection, UUID(exercise))
                assert reviews == ((1, None, None, None), (2, None, "A3:exact", "hard"))
                assert split_division_test_support.grant_count(connection, UUID(mission)) == 1
            _legacy_reward_eligibility(engine, family, kid, now)
            # The next downgrade proof must encounter its own lesson, not this side mission's replay binding.
            assert parent.post(ERASE, headers=owner, json={"password": password}).status_code == 204
    print("PASS: synthetic two-read worksheet through real confirmation, fresh staged task, retry and linked result")
