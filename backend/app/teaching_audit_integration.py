"""Replay eight synthetic learners through the real tablet and parent APIs."""

import json
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from itertools import count
from secrets import token_hex
from uuid import UUID

from fastapi.testclient import TestClient
from pytest import MonkeyPatch
from sqlalchemy import Engine

from app.api import create_app
from app.family_data_integration import ERASE
from app.first_mission_routes import MissionSummary, Practice
from app.integration_support import isolated_stack
from app.kid_auth_integration import (
    COOKIE_ORIGIN,
    GUARD,
    _code,
    _onboard,
    _pair,
    _unlock,
)
from app.kid_routes import KID_COOKIE, TABLET_COOKIE
from app.migrations import migrate
from app.numeric_attempt_routes import (
    CheckedGuidance,
    CheckedHelp,
    MissionProgress,
    NumericAttemptResponse,
    NumericPrompt,
)
from app.recovery_integration import _parent_history
from app.repeat_practice_integration import MISSIONS, PRACTICE, _key, _prompt, _start
from app.repositories.database import make_engine
from app.repositories.economy import BERLIN
from app.repositories.first_mission import curriculum_encounters
from app.repositories.numeric_attempts import HelpKind
from app.repositories.teaching_audit import mission_dates
from app.services.exercise_contracts import read_draft
from app.services.generation.comparison import ComparisonDraft
from app.services.parent_auth import provision_local_parent
from app.teaching_audit_cases import (
    FORMATS,
    NEIGHBOURS,
    PROFILES,
    Profile,
    exercise_format,
    misconception,
    neighbours,
    solution_for,
)
from app.test_api import bearer, login

PIN = "2473"
PASSWORD = "synthetic-password"
# The browser clock is simulated; the two visits straddle the fall DST change.
START = datetime(2026, 10, 24, 0, 1, tzinfo=BERLIN)


def run_teaching_audit() -> None:
    with isolated_stack(native_postgres=True) as env:
        url = env["KNOWDOM_DATABASE_URL"]
        migrate(url, "upgrade")
        engine = make_engine(url, hide_parameters=True)
        try:
            verify_teaching_audit(engine)
        finally:
            engine.dispose()


@dataclass
class Turn:
    prompt: NumericPrompt
    expected: str
    misconception: str | None = None
    assistance: HelpKind | None = None
    help_payload: dict[str, object] | None = None
    answers: list[str] = field(default_factory=list)
    verdicts: list[str] = field(default_factory=list)
    revealed_answer: str | None = None

    @property
    def outcome(self) -> str:
        if self.verdicts == ["incorrect", "incorrect"]:
            return "reveal"
        # A fact-family example ends with the active fact. Separate examples
        # transfer a method and must not be counted as answer reveals.
        if self.assistance == "example" and exercise_format(self.prompt.parameters) in {"multiplication", "division"}:
            return "reveal"
        if len(self.answers) == 2:
            return "retry"
        return "hint" if self.assistance else "independent"

    def evidence(self) -> dict[str, object]:
        return {
            "question": self.prompt.parameters.model_dump(mode="json"),
            "recovery_stage": self.prompt.recovery_stage,
            "misconception": self.misconception,
            "help": self.help_payload,
            "attempts": [{"answer": answer, "verdict": verdict}
                         for answer, verdict in zip(self.answers, self.verdicts, strict=True)],
            "checked_answer": self.expected,
            "reveal_after_attempt": self.revealed_answer,
            "expected_history_classification": self.outcome,
        }


def _progress(tablet: TestClient, lesson: MissionSummary) -> MissionProgress:
    response = tablet.get(f"{MISSIONS}/{lesson.mission_id}/progress")
    assert response.status_code == 200, response.text
    return MissionProgress.model_validate_json(response.content)


def _exercise(lesson: MissionSummary, prompt: NumericPrompt) -> str:
    return f"{MISSIONS}/{lesson.mission_id}/exercises/{prompt.exercise_id}"


def _submit(tablet: TestClient, lesson: MissionSummary, turn: Turn, answer: str) -> None:
    phase = len(turn.answers) + 1
    response = tablet.post(f"{_exercise(lesson, turn.prompt)}/attempts", headers={**GUARD, **_key()},
                           json={"answer": answer, "phase": phase})
    assert response.status_code == 201, response.text
    result = NumericAttemptResponse.model_validate_json(response.content)
    verdict = "correct" if answer == turn.expected else "incorrect"
    assert (result.exercise_id, result.ordinal, result.answer) == (turn.prompt.exercise_id, phase, answer)
    assert result.verdict == verdict
    assert result.reveal_answer == (turn.expected if phase == 2 and verdict == "incorrect" else None)
    assert _progress(tablet, lesson) == result.progress
    if phase == 1 and verdict == "incorrect":
        retry = result.progress.prompt
        assert retry is not None
        assert retry == turn.prompt.model_copy(update={"phase": 2})
    else:
        following = result.progress.prompt
        if following is None:
            assert turn.prompt.remaining == 1 and result.progress.status == "completed"
            assert result.progress.reward is not None
        else:
            assert following.remaining == turn.prompt.remaining - 1 and following.exercise_id != turn.prompt.exercise_id
            assert following.phase == 1 and result.progress.status == "started" and result.progress.reward is None
    turn.answers.append(answer)
    turn.verdicts.append(verdict)
    turn.revealed_answer = result.reveal_answer


def _check_help(turn: Turn, guidance: CheckedGuidance) -> None:
    fmt = exercise_format(turn.prompt.parameters)
    if fmt in ("multiplication", "division"):
        assert guidance.guide is None
        assert len(guidance.facts) == (3 if guidance.kind == "example" else 1)
        assert all(left * right == product for left, right, product in guidance.facts)
        _, right, product = guidance.facts[-1]
        visible_answer = str(product) if fmt == "multiplication" else f"{right}R0"
        assert (visible_answer == turn.expected) == (guidance.kind == "example")
        return
    assert guidance.facts == () and guidance.guide is not None and guidance.guide.skill == fmt
    example = guidance.guide.example
    if guidance.kind == "hint":
        assert example is None
        return
    assert example is not None
    a, b, c = example
    if fmt == "comparison":
        assert c == (a > b) - (a < b)
        draft = turn.prompt.parameters
        assert isinstance(draft, ComparisonDraft) and sorted((a, b)) != sorted((draft.left, draft.right))
    elif fmt in NEIGHBOURS.values():
        step = next(step for step, format_ in NEIGHBOURS.items() if format_ == fmt)
        assert f"{a}|{c}" == neighbours(b, step) != turn.expected
    else:
        assert c == (a + b if fmt == "addition" else a - b)
        assert str(c) != turn.expected


def _help(tablet: TestClient, lesson: MissionSummary, turn: Turn, kind: HelpKind) -> None:
    response = tablet.post(f"{_exercise(lesson, turn.prompt)}/help", headers={**GUARD, **_key()}, json={"kind": kind})
    assert response.status_code == 200, response.text
    body = response.json()
    checked = CheckedHelp.model_validate_json(response.content)
    assert checked.kind == kind
    _check_help(turn, checked)
    restored = _prompt(tablet, lesson)
    assert restored == checked.progress.prompt and restored.assistance == kind
    assert restored.exercise_id == turn.prompt.exercise_id and restored.phase == len(turn.answers) + 1
    turn.assistance = kind
    turn.help_payload = {key: value for key, value in body.items() if key != "progress"}


def _pause_after_errors(tablet: TestClient, lesson: MissionSummary, turn: Turn, clock: datetime) -> dict[str, object]:
    # Lose the double-error response and reopen the same tablet against a fresh
    # app instance. No arbitrary edits to rows or manufactured recovery prompts.
    guided = _prompt(tablet, lesson)
    assert guided.recovery_stage == "guided" and guided.guidance is not None and guided.assistance == "hint"
    assert exercise_format(guided.parameters) == "multiplication"
    assert guided.parameters.identity != turn.prompt.parameters.identity
    guided_turn = Turn(guided, solution_for(guided.parameters), assistance="hint")
    _check_help(guided_turn, guided.guidance)
    with TestClient(create_app(auth_clock=lambda: clock), base_url=COOKIE_ORIGIN) as reopened:
        for cookie in (TABLET_COOKIE, KID_COOKIE):
            reopened.cookies.set(cookie, tablet.cookies[cookie])
        assert _prompt(reopened, lesson) == guided
    key = {**GUARD, **_key()}
    path = f"{_exercise(lesson, guided)}/defer"
    response = tablet.post(path, headers=key)
    assert response.status_code == 200, response.text
    with TestClient(create_app(auth_clock=lambda: clock), base_url=COOKIE_ORIGIN) as reopened:
        for cookie in (TABLET_COOKIE, KID_COOKIE):
            reopened.cookies.set(cookie, tablet.cookies[cookie])
        changed = _prompt(reopened, lesson)
        assert changed.remaining == guided.remaining and changed.exercise_id != guided.exercise_id
        assert exercise_format(changed.parameters) != "multiplication" and changed.assistance is None
        assert reopened.post(path, headers=key).json() == response.json()
    assert _prompt(tablet, lesson) == changed
    return {
        "question": guided.parameters.model_dump(mode="json"),
        "help": guided.guidance.model_dump(mode="json"),
        "action": "reloaded-guide, deferred, reloaded-replacement",
        "replacement": changed.parameters.model_dump(mode="json"),
    }


def _play(
    tablet: TestClient, lesson: MissionSummary, profile: Profile, size: int, clock: datetime,
) -> tuple[list[Turn], dict[str, object] | None]:
    turns: list[Turn] = []
    paused = None
    for remaining in range(size, 0, -1):
        prompt = _prompt(tablet, lesson)
        assert (prompt.remaining, prompt.phase, prompt.assistance, prompt.guidance) == (remaining, 1, None, None)
        turn = Turn(prompt, solution_for(prompt.parameters))
        turns.append(turn)
        if profile == "always-example":
            _help(tablet, lesson, turn, "example")
        mistake = misconception(profile, prompt.parameters)
        if mistake is not None and (profile != "repeated-errors" or paused is None):
            turn.misconception, wrong = mistake
            assert wrong != turn.expected
            _submit(tablet, lesson, turn, wrong)
            if profile == "repeated-errors":
                _submit(tablet, lesson, turn, wrong)
                paused = _pause_after_errors(tablet, lesson, turn, clock)
                continue
            if profile in ("regrouping", "inverse-division", "place-value"):
                _help(tablet, lesson, turn, "hint")
        elif profile == "place-value" and isinstance(prompt.parameters, ComparisonDraft):
            # Even when comparing ones happens to work, check the place-value rule.
            _help(tablet, lesson, turn, "hint")
        _submit(tablet, lesson, turn, turn.expected)
    assert len({turn.prompt.exercise_id for turn in turns}) == size
    assert _start(tablet, _key(), 200, "daily").mission_id == lesson.mission_id
    return turns, paused


def _reconcile(
    engine: Engine, family: UUID, parent: TestClient, owner: dict[str, str], kid: str,
    lesson: MissionSummary, turns: list[Turn],
) -> dict[str, int]:
    saved = _parent_history(parent, owner, kid, lesson)
    assert saved.status == "completed" and saved.practice_date == lesson.practice_date
    for entry, turn in zip(saved.exercises, turns, strict=True):
        assert entry.parameters.model_dump() == turn.prompt.parameters.model_dump(exclude={"interaction"})
        assert entry.answers == tuple(turn.answers) and entry.assistance == turn.assistance
        expected_outcome = "revealed" if turn.revealed_answer is not None else "retry" if len(turn.answers) == 2 else "first"
        assert entry.outcome == expected_outcome and entry.solution == turn.expected
    classes = Counter(turn.outcome for turn in turns)
    totals = {
        "independent": classes["independent"],
        "assisted": classes["hint"] + classes["retry"],
        "revealed": classes["reveal"],
    }
    result = parent.get(f"/api/v1/documents/kids/{kid}/daily-result", headers=owner)
    assert result.status_code == 200 and result.json() == {
        "mission_id": str(lesson.mission_id), "practice_date": lesson.practice_date.isoformat(), **totals,
    }
    with engine.connect() as connection:
        evidence = curriculum_encounters(connection, family, UUID(kid), lesson.practice_date + timedelta(days=1), limit=64)
    assert [(read_draft(row.parameters).identity, row.outcome) for row in evidence if row.day == lesson.practice_date] == [
        (turn.prompt.parameters.identity, turn.outcome) for turn in reversed(turns)
    ]
    return totals


def _report(profile: Profile, lesson: MissionSummary, turns: list[Turn], totals: dict[str, int], **events: object) -> None:
    # No authentication data, generated IDs or actual user or worksheet input.
    print("TEACHING_AUDIT " + json.dumps({
        "profile": profile, "berlin_date": lesson.practice_date.isoformat(),
        "daily_result": totals, "exercises": [turn.evidence() for turn in turns], **events,
    }, ensure_ascii=False, sort_keys=True), flush=True)


def verify_teaching_audit(engine: Engine) -> None:
    url = engine.url.render_as_string(hide_password=False)
    now = START
    formats: set[str] = set()
    example_formats: set[str] = set()
    hint_formats: set[str] = set()
    total = 0
    with MonkeyPatch.context() as config:
        config.setenv("KNOWDOM_DATABASE_URL", url)
        config.setenv("KNOWDOM_PARENT_AUTH_KEY", token_hex(32))
        config.setenv("KNOWDOM_SYNTHETIC_ONBOARDING", "1")
        config.setenv("KNOWDOM_AI_TEACHER", "0")
        # The recovery seed uses mission and exercise IDs. Only replace ID
        # sources, not decisions, questions, grading, persistence or help.
        ids = count(234_000)
        for module in ("repositories.onboarding", "services.first_mission", "services.mission_publication"):
            config.setattr(f"app.{module}.uuid4", lambda: UUID(int=next(ids)))
        app = create_app(auth_clock=lambda: now)
        with TestClient(app) as parent:
            for profile in PROFILES:
                now = START
                email = f"teaching-audit-{profile}@example.test"
                family = provision_local_parent(url, email, PASSWORD)
                owner, kid = _onboard(parent, email, PASSWORD, PIN)
                size = 18 if profile in ("regrouping", "always-example") else 12
                routine = parent.put(f"/api/v1/kids/{kid}/practice-routine", headers=owner,
                                     json={"weekdays": list(range(1, 8)), "minutes": size * 5 // 6})
                assert routine.status_code == 200, routine.text
                with TestClient(app, base_url=COOKIE_ORIGIN) as tablet:
                    assert _pair(tablet, _code(parent, owner)) == 204 and _unlock(tablet, PIN) == 200
                    lesson = _start(tablet, _key(), 201, "daily")
                    turns, paused = _play(tablet, lesson, profile, size, now)
                    totals = _reconcile(engine, family, parent, owner, kid, lesson, turns)
                    _report(profile, lesson, turns, totals, deferred_guided_turn=paused)
                    total += len(turns)
                    formats.update(exercise_format(turn.prompt.parameters) for turn in turns)
                    hint_formats.update(exercise_format(turn.prompt.parameters) for turn in turns if turn.assistance == "hint")
                    mistakes = {turn.misconception for turn in turns if turn.misconception is not None}
                    if profile == "regrouping":
                        assert mistakes == {"omit-carry", "subtract-smaller-units-from-larger"}, mistakes
                    if profile in ("nearby-facts", "inverse-division", "place-value", "repeated-errors"):
                        assert mistakes, profile
                    if profile == "confident":
                        assert totals == {"independent": size, "assisted": 0, "revealed": 0}
                    if profile == "always-example":
                        assert all(turn.assistance == "example" for turn in turns)
                        example_formats.update(exercise_format(turn.prompt.parameters) for turn in turns)
                    if profile == "repeated-errors":
                        assert paused is not None and totals == {"independent": size - 1, "assisted": 0, "revealed": 1}
                        hint_formats.add("multiplication")  # Verified the restored guided hint before deferring it.
                    if profile == "week-away":
                        now += timedelta(days=7)
                        owner = bearer(login(parent, email, PASSWORD).access_token)
                        total += _return_after_week(engine, family, parent, owner, kid, tablet, lesson, turns, now)
                assert parent.post(ERASE, headers=owner, json={"password": PASSWORD}).status_code == 204
    assert total >= 100 and formats == example_formats == hint_formats == FORMATS, (
        total, formats, example_formats, hint_formats,
    )
    print(f"PASS: teaching audit, eight synthetic learners, {total} completed exercises, hints and examples for all eight formats")


def _return_after_week(
    engine: Engine, family: UUID, parent: TestClient, owner: dict[str, str], kid: str, tablet: TestClient,
    past: MissionSummary, initial: list[Turn], now: datetime,
) -> int:
    assert _unlock(tablet, PIN) == 200
    home = Practice.model_validate_json(tablet.get(PRACTICE).content)
    assert home.practice_date == now.date() == past.practice_date + timedelta(days=7)
    assert home.status == "ready" and home.mission is None and not home.daily_completed
    lesson = _start(tablet, _key(), 201, "daily")
    assert lesson.sequence == 1 and lesson.practice_date == home.practice_date and lesson.source_receipt_id is None
    turns, _ = _play(tablet, lesson, "week-away", len(initial), now)
    assert not {turn.prompt.parameters.identity for turn in initial} & {turn.prompt.parameters.identity for turn in turns}
    totals = _reconcile(engine, family, parent, owner, kid, lesson, turns)
    history = parent.get("/api/v1/documents/practice-history", headers=owner, params={"kid_id": kid})
    assert history.status_code == 200
    dates = [row["practice_date"] for row in history.json()]
    assert dates == [lesson.practice_date.isoformat(), past.practice_date.isoformat()]
    with engine.connect() as connection:
        missions = mission_dates(connection, family, UUID(kid))
    assert missions == [(past.practice_date, 1, "completed"), (lesson.practice_date, 1, "completed")]
    _report("week-away", lesson, turns, totals, days_since_previous_visit=7, saved_practice_dates=dates)
    return len(turns)
