"""Replay the five-skill family journey with synthetic schoolwork and native grading."""

from collections import Counter
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import Engine, select

from app.api import create_app
from app.core.curriculum import SkillId
from app.daily_practice_integration import _assert_help
from app.family_data_integration import EXPORT
from app.first_mission_routes import MissionSummary
from app.kid_auth_integration import COOKIE_ORIGIN, GUARD
from app.numeric_attempt_routes import NumericPrompt
from app.repeat_practice_integration import (
    MISSIONS,
    _answer,
    _drafts,
    _finish,
    _key,
    _prompt,
    _start,
)
from app.repositories import topic_pause
from app.services.curriculum import SKILLS, curriculum_exercises, skill_for
from app.services.curriculum_skills import difficulty_band
from app.services.generation.comparison import ComparisonDraft
from app.services.generation.neighbours import NeighbourDraft
from app.services.llm.test_worksheet_rows import HUNDREDS, THOUSANDS, transcription
from app.services.test_practice_plan import GRID, SIGN
from app.topic_pause_integration import (
    _DEFERS,
    _PASSWORD,
    _SCOPE,
    _STOPPED,
    _defer,
    _exercise_path,
    _family,
    _progress_path,
    _replacement,
)

_NUMBER_SKILLS = ("comparison", "hundreds", "thousands")
_FOCUS: tuple[SkillId, ...] = ("comparison", "hundreds")
_MIXED = transcription(SIGN, HUNDREDS, THOUSANDS, GRID).draft(_SCOPE).model_dump_json().encode()


def _counts(engine: Engine, mission: MissionSummary) -> Counter[SkillId | None]:
    return Counter(skill_for(draft) for draft in _drafts(engine, mission))


def _checked_example(prompt: NumericPrompt, body: dict[str, object]) -> None:
    _assert_help(body, prompt, example=True)
    draft = prompt.parameters
    if isinstance(draft, (ComparisonDraft, NeighbourDraft)):
        guide = body["guide"]
        assert isinstance(guide, dict)
        first, second, third = guide["example"]
        assert all(type(value) is int for value in (first, second, third))
        if isinstance(draft, ComparisonDraft):
            assert sorted((first, second)) != sorted((draft.left, draft.right))
            assert third == int(first > second) - int(first < second)
        else:
            assert second != draft.target
            assert first == (second - 1) // draft.step * draft.step
            assert third == (second // draft.step + 1) * draft.step


def _complete_with_help(tablet: TestClient, restarted: TestClient, mission: MissionSummary) -> str:
    helped: set[SkillId] = set()
    replays: list[tuple[str, dict[str, str], dict[str, object]]] = []
    comparison_attempt = None
    for remaining in range(12, 0, -1):
        prompt = _prompt(tablet, mission)
        assert prompt.remaining == remaining and prompt.phase == 1 and prompt.assistance is None
        skill = skill_for(prompt.parameters)
        if skill in (*_NUMBER_SKILLS, "division") and skill not in helped:
            helped.add(skill)
            path = f"{_exercise_path(mission, prompt)}/help"
            for kind in ("hint", "example"):
                headers = {**GUARD, **_key()}
                response = tablet.post(path, headers=headers, json={"kind": kind})
                assert response.status_code == 200, response.text
                body = response.json()
                if kind == "example":
                    _checked_example(prompt, body)
                else:
                    _assert_help(body, prompt)
                assert _prompt(restarted, mission).assistance == kind
                assert restarted.post(path, headers=headers, json={"kind": kind}).json() == body
                replays.append((path, headers, body))
        attempt = _answer(restarted, mission, prompt, _key())
        assert attempt.status_code == 201 and attempt.json()["verdict"] == "correct"
        if skill == "comparison":
            comparison_attempt = attempt.json()["attempt_id"]
    assert helped == {*_NUMBER_SKILLS, "division"}
    final = attempt.json()["progress"]
    assert final["status"] == "completed"
    for path, headers, body in replays:
        replay = restarted.post(path, headers=headers, json={"kind": body["kind"]})
        assert replay.status_code == 200 and replay.json() == {**body, "progress": final}
    assert isinstance(comparison_attempt, str)
    return comparison_attempt


def _before_skill(tablet: TestClient, mission: MissionSummary, skills: set[SkillId]) -> NumericPrompt:
    for _ in range(12):
        prompt = _prompt(tablet, mission)
        if skill_for(prompt.parameters) in skills:
            return prompt
        assert _answer(tablet, mission, prompt, _key()).status_code == 201
    raise AssertionError(f"Expected a prompt for one of {skills}")


def _finish_remaining(tablet: TestClient, mission: MissionSummary, start: int) -> None:
    for remaining in range(start, 0, -1):
        current = _prompt(tablet, mission)
        assert current.remaining == remaining and current.assistance is None
        response = _answer(tablet, mission, current, _key())
        assert response.status_code == 201 and response.json()["verdict"] == "correct"
    assert response.json()["progress"]["reward"]["amount"] == 15


def _assert_fresh_revisit(engine: Engine, first: MissionSummary, daily: MissionSummary) -> None:
    original, next_day = _drafts(engine, first), _drafts(engine, daily)
    assert not {d.identity for d in original} & {d.identity for d in next_day}
    helped = next(d for d in original if isinstance(d, ComparisonDraft))
    band = difficulty_band(helped)
    baseline = curriculum_exercises(
        seed=daily.practice_date.isoformat(), focus=_FOCUS,
        previous=tuple(d.model_dump_json() for d in reversed(original)),
    )
    revisits = sum(difficulty_band(d) == band for d in next_day)
    assert revisits > sum(difficulty_band(e.draft) == band for e in baseline)


def verify_curriculum(engine: Engine) -> None:
    with _family(engine, "curriculum", datetime(2026, 12, 27, 12, tzinfo=UTC)) as family:
        tablet, parent = family.tablet, family.parent
        kid = UUID(family.kid)
        path = family.upload(23, _MIXED)
        preview = parent.get(path, headers=family.owner).json()
        assert preview["topics"] == list(_NUMBER_SKILLS) and preview["usable"] == [1, 2, 3]
        assert preview["draft"]["items"][3]["reason"] == "unsupported_layout"
        assert family.record_focus(path, *_FOCUS).json() == {"topics": list(_FOCUS)}
        assert parent.get(path, headers=family.owner).json()["receipt"] is None
        assert parent.get(path, headers=family.owner).json()["draft"] is None

        first = _start(tablet, _key(), 201, "daily")
        counts = _counts(engine, first)
        assert set(counts) == set(SKILLS) and counts.total() == 12
        assert counts["comparison"] == counts["hundreds"] == 4
        assert sum(counts[skill] for skill in SKILLS if skill not in _FOCUS) == 4
        with TestClient(create_app(auth_clock=lambda: family.now), base_url=COOKIE_ORIGIN,
                        cookies=tablet.cookies) as restarted:
            comparison_attempt = _complete_with_help(tablet, restarted, first)
        first_result = family.daily_result()
        assert first_result == {
            "mission_id": str(first.mission_id), "practice_date": first.practice_date.isoformat(),
            # Only the division example showed the active answer.
            "independent": 8, "assisted": 3, "revealed": 1,
        }

        family.advance(family.now + timedelta(days=1))
        daily = _start(tablet, _key(), 201, "daily")
        _assert_fresh_revisit(engine, first, daily)
        report = tablet.post(f"{MISSIONS}/{first.mission_id}/attempts/{comparison_attempt}/dispute",
                             headers=GUARD, json={"reason": "wording"})
        assert report.status_code == 201
        pausing: set[SkillId] = {"hundreds", "thousands"}
        paused: dict[SkillId, UUID] = {}
        defer_keys: dict[SkillId, dict[str, str]] = {}
        treasury = "/api/v1/kid/treasury"
        balance = tablet.get(treasury).json()
        for _ in range(2):
            prompt = _before_skill(tablet, daily, pausing)
            skill = skill_for(prompt.parameters)
            assert skill in pausing
            pausing.remove(skill)
            paused[skill] = prompt.exercise_id
            defer_keys[skill] = _key()
            replacement = _replacement(_defer(tablet, daily, prompt, defer_keys[skill]), prompt)
            assert skill_for(replacement.parameters) not in paused
            assert tablet.get(treasury).json() == balance and family.daily_result() == first_result
        _finish_remaining(tablet, daily, replacement.remaining)
        assert family.daily_result() == {
            "mission_id": str(daily.mission_id), "practice_date": daily.practice_date.isoformat(),
            "independent": 12, "assisted": 0, "revealed": 0,
        }
        with engine.connect() as connection:
            assert {skill: pause.exercise_id for skill, pause in topic_pause.load(connection, kid).items()} == paused

        assert family.record_focus(path, *_FOCUS).json() == {"topics": list(_FOCUS)}
        hundreds = family.upload(24, transcription(HUNDREDS).draft(_SCOPE).model_dump_json().encode())
        assert family.record_focus(hundreds, "hundreds").json() == {"topics": ["hundreds"]}
        extra_key = _key()
        extra = _start(tablet, extra_key, 201, "extra", after=daily.mission_id)
        frozen = _drafts(engine, extra)
        counts = _counts(engine, extra)
        assert counts.total() == 12 and counts["hundreds"] == 8 and counts["thousands"] == 0

        thousands = family.upload(25, transcription(THOUSANDS).draft(_SCOPE).model_dump_json().encode())
        detailed = family.confirm(thousands, _key()).json()
        item, = detailed["confirmed_items"]
        assert (item["answer"], item["verdict"]) == ("3000|4000", "correct")
        assert _drafts(engine, extra) == frozen
        with engine.connect() as connection:
            assert topic_pause.load(connection, kid) == {}
        balance = tablet.get(treasury).json()
        prompt = _before_skill(tablet, extra, {"comparison"})
        key = _key()
        _replacement(_defer(tablet, extra, prompt, key), prompt)
        family.advance(family.now + timedelta(days=1))
        assert _start(tablet, extra_key, 200, "extra", after=daily.mission_id).status == "expired"
        assert _defer(tablet, extra, prompt, key).json() == _STOPPED
        assert tablet.get(treasury).json() == balance
        worksheet = _start(tablet, _key(), 201, "fresh")
        assert str(worksheet.source_receipt_id) == detailed["receipt_id"]
        assert _counts(engine, worksheet) == {"thousands": 12}
        _finish(tablet, worksheet)

        family.advance(family.now + timedelta(days=13))
        returned = _start(tablet, _key(), 201, "daily")
        draft = _prompt(tablet, returned).parameters
        assert isinstance(draft, ComparisonDraft) and max(draft.left, draft.right) < 100
        counts = _counts(engine, returned)
        assert counts.total() == 12 and counts["comparison"] == 1
        assert counts["hundreds"] == 8 and counts["thousands"] > 0
        _finish(tablet, returned)
        with engine.connect() as connection:
            assert topic_pause.load(connection, kid) == {}

        final_extra = _start(tablet, _key(), 201, "extra", after=returned.mission_id)
        comparison = _before_skill(tablet, final_extra, {"comparison"})
        _replacement(_defer(tablet, final_extra, comparison, _key()), comparison)
        exported = parent.post(EXPORT, headers=family.owner, json={"password": _PASSWORD})
        assert exported.status_code == 200, exported.text
        data = exported.json()
        assert data["kids"][0]["practice_focus"] == ["hundreds"]
        assert data["kids"][0]["topic_pauses"] == [{
            "topic": "comparison", "exercise_id": str(comparison.exercise_id),
            "returns_on": (final_extra.practice_date + timedelta(days=14)).isoformat(),
        }]
        documents = {item["id"]: item for item in data["documents"]}
        assert documents[path.rsplit("/", 1)[-1]]["receipt"] is None
        assert documents[thousands.rsplit("/", 1)[-1]]["receipt"]["id"] == detailed["receipt_id"]
        first_export = next(mission for mission in data["missions"] if mission["id"] == str(first.mission_id))
        helped = [item for item in first_export["exercises"] if item["help"]]
        assert len(helped) == 4 and all(
            {request["kind"] for request in item["help"]} == {"hint", "example"} for item in helped
        )
        assert {item["parameters"].get("kind") for item in helped} == {
            None, "compare_natural", "neighbouring_multiples",
        }
        disputed, = [(item, attempt) for item in first_export["exercises"] for attempt in item["attempts"]
                     if attempt["id"] == comparison_attempt]
        item, attempt = disputed
        assert attempt["verdict"] == "correct"
        assert attempt["dispute"]["exercise"]["parameters"] == item["parameters"]
        exercises = [item for mission in data["missions"] for item in mission["exercises"]]
        skipped = {str(id_) for id_ in (*paused.values(), prompt.exercise_id, comparison.exercise_id)}
        retired = [item for item in exercises if item["id"] in skipped]
        assert len(retired) == 4
        assert all(item["retired"] and item["deferred_at"] and not item["attempts"] for item in retired)
        family.erase()
        with engine.connect() as connection:
            assert connection.execute(select(_DEFERS).where(_DEFERS.c.kid_id == kid)).first() is None
            assert topic_pause.load(connection, kid) == {}
        assert tablet.get(_progress_path(returned)).status_code in (401, 403)
    print("PASS: #243 mixed focus, checked help, two A9 pauses, two early return routes and Berlin return")
