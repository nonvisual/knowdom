"""Pair a synthetic family against the real API and PostgreSQL for #247."""

from collections import Counter
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import Engine, select

from app.api import create_app
from app.core.curriculum import SkillId
from app.curriculum_integration import (
    _before_skill,
    _checked_example,
    _counts,
    _finish_remaining,
)
from app.family_data_integration import EXPORT
from app.kid_auth_integration import COOKIE_ORIGIN, GUARD
from app.repeat_practice_integration import (
    _answer,
    _drafts,
    _finish,
    _key,
    _prompt,
    _start,
)
from app.repositories import topic_pause
from app.repositories.first_mission import recent_curriculum_outcomes
from app.services.curriculum import SKILLS, skill_for
from app.services.curriculum_skills import difficulty_band, freshness_key
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.llm.fake import MENTAL_WORKSHEET
from app.services.mental_progression import Regrouping
from app.topic_pause_integration import (
    _DEFERS,
    _PASSWORD,
    _defer,
    _exercise_path,
    _family,
    _replacement,
)

_NEW: set[SkillId] = {"addition", "subtraction", "tens"}


def verify_mental_arithmetic(engine: Engine) -> None:
    with _family(engine, "mental-arithmetic", datetime(2026, 12, 27, 12, tzinfo=UTC)) as family:
        parent, tablet = family.parent, family.tablet
        kid = UUID(family.kid)
        first = _start(tablet, _key(), 201, "daily")
        original = _drafts(engine, first)
        assert first.source_receipt_id is None and _counts(engine, first).keys() == SKILLS.keys()
        helped: dict[SkillId, UUID] = {}
        with TestClient(create_app(auth_clock=lambda: family.now), base_url=COOKIE_ORIGIN,
                        cookies=tablet.cookies) as restarted:
            for remaining in range(12, 0, -1):
                prompt = _prompt(tablet, first)
                assert prompt.remaining == remaining
                skill = skill_for(prompt.parameters)
                if skill is not None and skill in _NEW and skill not in helped:
                    helped[skill] = prompt.exercise_id
                    path = f"{_exercise_path(first, prompt)}/help"
                    for kind in ("hint", "example"):
                        headers = {**GUARD, **_key()}
                        shown = tablet.post(path, headers=headers, json={"kind": kind})
                        assert shown.status_code == 200, shown.text
                        body = shown.json()
                        assert body["guide"]["skill"] == skill and body["facts"] == []
                        assert _prompt(restarted, first).assistance == kind
                        assert restarted.post(path, headers=headers, json={"kind": kind}).json() == body
                        if kind == "example":
                            _checked_example(prompt, body)
                            if isinstance(prompt.parameters, ArithmeticDraft):
                                left, right, answer = body["guide"]["example"]
                                assert answer == (left + right if skill == "addition" else left - right)
                                active_left, active_right = prompt.parameters.operands
                                assert answer != (active_left + active_right if skill == "addition"
                                                  else active_left - active_right)
                saved = _answer(restarted, first, prompt, _key())
                assert saved.status_code == 201 and saved.json()["verdict"] == "correct"
            assert saved.json()["progress"]["status"] == "completed" and helped.keys() == _NEW
        assert family.daily_result() == {
            "mission_id": str(first.mission_id), "practice_date": first.practice_date.isoformat(),
            "independent": 9, "assisted": 3, "revealed": 0,
        }
        with engine.connect() as connection:
            outcomes = recent_curriculum_outcomes(
                connection, family.family_id, kid, first.practice_date + timedelta(days=1),
            )
        assert Counter(outcome for _, outcome in outcomes) == {"independent": 9, "hint": 3}

        mixed = family.upload(70, MENTAL_WORKSHEET)
        preview = parent.get(mixed, headers=family.owner).json()
        assert preview["topics"] == ["addition", "subtraction"]
        assert preview["draft"]["items"][3]["reason"] == "unsupported_layout"
        rejected = family.record_focus(mixed, "addition", "tens")
        assert rejected.status_code == 409 and rejected.json() == {"code": "draft_not_confirmable"}
        assert family.record_focus(mixed, *SKILLS).json() == {"code": "draft_not_confirmable"}
        focus = family.record_focus(mixed, "subtraction", "addition")
        assert focus.status_code == 200 and focus.json() == {"topics": ["addition", "subtraction"]}
        assert family.record_focus(mixed, "addition", "subtraction").json() == focus.json()

        family.advance(family.now + timedelta(days=1))
        daily = _start(tablet, _key(), 201, "daily")
        counts = _counts(engine, daily)
        assert counts.total() == 12 and counts["addition"] == counts["subtraction"] == 4
        assert not {freshness_key(d) for d in original} & {freshness_key(d) for d in _drafts(engine, daily)}
        to_pause = _before_skill(tablet, daily, {"subtraction"})
        key = _key()
        response = _defer(tablet, daily, to_pause, key)
        replacement = _replacement(response, to_pause)
        assert replacement.remaining == to_pause.remaining
        assert _defer(tablet, daily, to_pause, key).json() == response.json()
        _finish_remaining(tablet, daily, replacement.remaining)
        extra = _start(tablet, _key(), 201, "extra", after=daily.mission_id)
        counts = _counts(engine, extra)
        assert counts.total() == 12 and counts["addition"] == 8 and counts["subtraction"] == 0
        _finish(tablet, extra)

        family.advance(family.now + timedelta(days=14))
        restored = _start(tablet, _key(), 201, "daily")
        prompt = _prompt(tablet, restored)
        assert skill_for(prompt.parameters) == "subtraction"
        assert difficulty_band(prompt.parameters) in (
            ("subtraction", 0, Regrouping(0, 0)),
            ("subtraction", 0, Regrouping(0, 10)),
        )
        assert _counts(engine, restored)["subtraction"] == 1
        _finish(tablet, restored)
        with engine.connect() as connection:
            assert topic_pause.load(connection, kid) == {}

        history = parent.get(f"/api/v1/documents/practice-history?kid_id={kid}", headers=family.owner)
        assert history.status_code == 200
        completed = next(row for row in history.json() if row["mission_id"] == str(first.mission_id))
        assert sum(bool(row["assistance"]) for row in completed["exercises"]) == 3
        exported = parent.post(EXPORT, headers=family.owner, json={"password": _PASSWORD})
        assert exported.status_code == 200, exported.text
        data = exported.json()
        assert data["kids"][0]["practice_focus"] == ["addition", "subtraction"]
        saved_first = next(row for row in data["missions"] if row["id"] == str(first.mission_id))
        by_id = {row["id"]: row for row in saved_first["exercises"]}
        for uuid in helped.values():
            saved_exercise = by_id[str(uuid)]
            assert {request["kind"] for request in saved_exercise["help"]} == {"hint", "example"}
            assert [attempt["verdict"] for attempt in saved_exercise["attempts"]] == ["correct"]
        saved_daily = next(row for row in data["missions"] if row["id"] == str(daily.mission_id))
        retired = next(row for row in saved_daily["exercises"] if row["id"] == str(to_pause.exercise_id))
        assert retired["retired"] and retired["attempts"] == []
        family.erase()
        with engine.connect() as connection:
            assert connection.execute(select(_DEFERS).where(_DEFERS.c.kid_id == kid)).first() is None
            assert topic_pause.load(connection, kid) == {}
        assert parent.post(EXPORT, headers=family.owner, json={"password": _PASSWORD}).status_code == 401
    print("PASS: #247 verified mental skills, mixed focus, frozen help, pause and return, parent history, export and erasure")
