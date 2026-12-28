"""Replay topic pauses through the family API on PostgreSQL, using synthetic schoolwork."""

from collections import Counter
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from secrets import token_hex
from threading import Barrier
from uuid import UUID

from alembic import command
from fastapi.testclient import TestClient
from httpx2 import Response
from pytest import MonkeyPatch, raises
from sqlalchemy import Engine, column, select, table

from app.api import create_app
from app.core.curriculum import SkillId
from app.core.lesson_policy import DAILY_EASY_GROUPS, TopicMode
from app.family_data_integration import ERASE, EXPORT
from app.first_mission_routes import MissionSummary
from app.kid_auth_integration import (
    COOKIE_ORIGIN,
    GUARD,
    _code,
    _onboard,
    _pair,
    _unlock,
)
from app.migrations import migration_config
from app.numeric_attempt_routes import MissionProgress, NumericPrompt
from app.photo_extraction_integration import ScriptedAdapter
from app.practice_focus_integration import _MIXED, _TIMES
from app.repeat_practice_integration import (
    MISSIONS,
    PRACTICE,
    _answer,
    _key,
    _prompt,
    _start,
    _start_body,
)
from app.repositories import topic_pause
from app.repositories.database import lock_migrations
from app.services.curriculum import SKILLS, skill_for
from app.services.extraction import extraction_scope
from app.services.first_mission import Selection
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.llm.provider import ModelProvider
from app.services.llm.worksheet_rows import Row, Transcription
from app.services.parent_auth import provision_local_parent
from app.services.photo_extraction import PhotoExtraction
from app.services.test_photo_sanitization import synthetic_photo
from app.test_api import bearer, login

_PASSWORD = "synthetic-password"
_PIN = "2473"
_STOPPED = {"status": "expired", "prompt": None, "reward": None}
_SCOPE = extraction_scope("DE-BB", "taxonomy/v0.1")
_DIVISION_WORK = Transcription(rows=(Row(
    kind="arithmetic", layout="inline", printed_operator="÷", blank_position="result",
    operands=(42, 7), answer="5R0", mark="incorrect",
),), issues=()).draft(_SCOPE).model_dump_json().encode()
_TIMES_WORK = Transcription(rows=(_TIMES,), issues=()).draft(_SCOPE).model_dump_json().encode()
_PAUSES = table("topic_pauses", column("kid_id"), column("topic"), schema="public")
_DEFERS = table("mission_defers", column("kid_id"), column("exercise_id"), schema="public")
ARITHMETIC_MODES: dict[SkillId, TopicMode] = {
    skill: "paused" for skill in SKILLS if skill not in ("multiplication", "division")
}
PRIOR = "0022_practice_focus"


class _Family:
    def __init__(
        self, engine: Engine, name: str, now: datetime,
        parent: TestClient, tablet: TestClient, family_id: UUID,
    ) -> None:
        self.now, self.parent, self.tablet = now, parent, tablet
        self.family_id = family_id
        self.email = f"{name}@example.test"
        self.owner, self.kid = _onboard(parent, self.email, _PASSWORD, _PIN)
        assert _pair(tablet, _code(parent, self.owner)) == 204
        assert _unlock(tablet, _PIN) == 200
        self.extract = PhotoExtraction(engine, lambda: self.now)

    def advance(self, now: datetime) -> None:
        self.now = now
        self.owner = bearer(login(self.parent, self.email, _PASSWORD).access_token)
        assert _unlock(self.tablet, _PIN) == 200

    def upload(self, color: int, payload: bytes | None) -> str:
        uploaded = self.parent.post(
            f"/api/v1/kids/{self.kid}/documents", content=synthetic_photo((20, 33, color)),
            headers={**self.owner, **_key(), "Content-Type": "image/png", "X-Photo-Attestation": "1"},
        )
        assert uploaded.status_code == 202, uploaded.text
        body = uploaded.json()
        if payload is not None:
            self.extract.process(
                self.family_id, UUID(body["photo_id"]), ModelProvider(ScriptedAdapter(lambda: payload)),
            )
        return f"/api/v1/documents/{body['document_id']}"

    def daily_result(self) -> object:
        result = self.parent.get(f"/api/v1/documents/kids/{self.kid}/daily-result", headers=self.owner)
        assert result.status_code == 200, result.text
        return result.json()

    def record_focus(self, path: str, *topics: SkillId) -> Response:
        return self.parent.put(f"/api/v1/kids/{self.kid}/practice-focus", headers=self.owner, json={
            "document_id": path.rsplit("/", 1)[-1], "draft_revision": 1, "topics": list(topics or ("division",)),
        })

    def confirm(self, path: str, key: dict[str, str]) -> Response:
        confirmed = self.parent.post(f"{path}/confirm", headers={**self.owner, **key}, json={"draft_revision": 1})
        assert confirmed.status_code == 200, confirmed.text
        return confirmed

    def erase(self) -> None:
        assert self.parent.post(ERASE, headers=self.owner, json={"password": _PASSWORD}).status_code == 204


@contextmanager
def _family(engine: Engine, name: str, start: datetime, *, arithmetic_only: bool = False) -> Iterator[_Family]:
    url = engine.url.render_as_string(hide_password=False)
    family_id = provision_local_parent(url, f"{name}@example.test", _PASSWORD)
    family: _Family | None = None

    def clock() -> datetime:
        return start if family is None else family.now

    with MonkeyPatch.context() as config:
        config.setenv("KNOWDOM_DATABASE_URL", url)
        config.setenv("KNOWDOM_PARENT_AUTH_KEY", token_hex(32))
        config.setenv("KNOWDOM_SYNTHETIC_ONBOARDING", "1")
        if arithmetic_only:
            _arithmetic_modes(config)
        app = create_app(auth_clock=clock)
        with TestClient(app) as parent, TestClient(app, base_url=COOKIE_ORIGIN) as tablet:
            family = _Family(engine, name, start, parent, tablet, family_id)
            yield family


def _arithmetic_modes(config: MonkeyPatch) -> None:
    # Keep the older exact two-skill journeys, including running out of skills
    # entirely. The newer curriculum journeys use the full registry without a stub.
    modes = topic_pause.modes

    def arithmetic(pauses: dict[SkillId, topic_pause.TopicPause], day: date) -> dict[SkillId, TopicMode]:
        return {**modes(pauses, day), **ARITHMETIC_MODES}

    config.setattr(topic_pause, "modes", arithmetic)


def _progress_path(mission: MissionSummary) -> str:
    return f"{MISSIONS}/{mission.mission_id}/progress"


def _exercise_path(mission: MissionSummary, prompt: NumericPrompt) -> str:
    return f"{MISSIONS}/{mission.mission_id}/exercises/{prompt.exercise_id}"


def _draft(prompt: NumericPrompt) -> ArithmeticDraft:
    draft = prompt.parameters
    assert isinstance(draft, ArithmeticDraft)
    return draft


def _easy_division(draft: ArithmeticDraft) -> None:
    assert draft.operation == "division"
    dividend, divisor = draft.operands
    assert dividend % divisor == 0 and dividend // divisor in DAILY_EASY_GROUPS


def _before_division(tablet: TestClient, lesson: MissionSummary) -> NumericPrompt:
    prompt = _prompt(tablet, lesson)
    while _draft(prompt).operation != "division":
        assert _answer(tablet, lesson, prompt, _key()).status_code == 201
        prompt = _prompt(tablet, lesson)
    return prompt


def _defer(tablet: TestClient, lesson: MissionSummary, prompt: NumericPrompt, key: dict[str, str]) -> Response:
    return tablet.post(f"{_exercise_path(lesson, prompt)}/defer", headers={**GUARD, **key})


def _replacement(response: Response, skipped: NumericPrompt) -> NumericPrompt:
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    saved = MissionProgress.model_validate_json(response.content)
    prompt = saved.prompt
    assert saved.status == "started" and saved.reward is None and prompt is not None
    assert prompt.exercise_id != skipped.exercise_id and prompt.remaining == skipped.remaining
    assert prompt.phase == 1 and prompt.assistance is None
    assert skill_for(prompt.parameters) != skill_for(skipped.parameters)
    return prompt


def _complete_after_defer(
    tablet: TestClient, lesson: MissionSummary, count: int, operation: str = "multiplication",
) -> None:
    for remaining in range(count, 0, -1):
        prompt = _prompt(tablet, lesson)
        assert prompt.remaining == remaining and prompt.assistance is None
        assert _draft(prompt).operation == operation
        answer = _answer(tablet, lesson, prompt, _key())
        assert answer.status_code == 201, answer.text
        assert answer.json()["verdict"] == "correct" and answer.json()["reveal_answer"] is None
    assert answer.json()["progress"]["reward"]["amount"] == 15


def _counts(tablet: TestClient, lesson: MissionSummary, *, easy_division: bool = False) -> Counter[str]:
    counts: Counter[str] = Counter()
    for remaining in range(12, 0, -1):
        prompt = _prompt(tablet, lesson)
        draft = _draft(prompt)
        assert prompt.remaining == remaining
        if easy_division and draft.operation == "division":
            _easy_division(draft)
        counts[draft.operation] += 1
        answered = _answer(tablet, lesson, prompt, _key())
        assert answered.status_code == 201, answered.text
    return counts


def _reject_start(tablet: TestClient, selection: Selection, after: UUID | None = None) -> None:
    response = tablet.post(MISSIONS, headers={**GUARD, **_key()}, json=_start_body(selection, after))
    assert response.status_code == 409 and response.json() == {"code": "mission_type_unavailable"}


def _same_deferral_twice(
    tablet: TestClient, lesson: MissionSummary, prompt: NumericPrompt, key: dict[str, str],
) -> Response:
    entered = Barrier(2, timeout=5)

    def submit() -> Response:
        entered.wait()
        return _defer(tablet, lesson, prompt, key)

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = pool.submit(submit), pool.submit(submit)
        response, retry = first.result(timeout=10), second.result(timeout=10)
    assert (response.status_code, response.json()) == (retry.status_code, retry.json())
    return response


def _verify_resume_and_result(engine: Engine, family: _Family) -> tuple[MissionSummary, NumericPrompt, dict[str, str]]:
    tablet = family.tablet
    lesson = _start(tablet, _key(), 201, "daily")
    solved = _prompt(tablet, lesson)
    assert _draft(solved).operation == "multiplication"
    original = _answer(tablet, lesson, solved, _key())
    assert original.status_code == 201
    unfamiliar = _prompt(tablet, lesson)
    assert _draft(unfamiliar).operation == "division"
    path = _exercise_path(lesson, unfamiliar)
    assert tablet.post(f"{path}/defer", headers={**GUARD, "Idempotency-Key": "invalid"}).status_code == 422
    assert tablet.post(f"{path}/defer", headers={**_key(), "X-Knowdom-Tablet": "0"}).status_code == 403
    assert family.parent.post(f"{path}/defer", headers={**family.owner, **GUARD, **_key()}).status_code == 403
    other_email = "pause-neighbour@example.test"
    provision_local_parent(engine.url.render_as_string(hide_password=False), other_email, _PASSWORD)
    with TestClient(create_app(auth_clock=lambda: family.now), base_url=COOKIE_ORIGIN) as outsider:
        other_owner, _ = _onboard(family.parent, other_email, _PASSWORD, "3691")
        assert _pair(outsider, _code(family.parent, other_owner)) == 204
        assert _unlock(outsider, "3691") == 200
        assert _defer(outsider, lesson, unfamiliar, _key()).status_code == 404
        assert family.parent.post(ERASE, headers=other_owner, json={"password": _PASSWORD}).status_code == 204
    assert _defer(tablet, lesson, solved, _key()).json() == {"code": "exercise_not_current"}
    hint_headers = {**GUARD, **_key()}
    hint = tablet.post(f"{path}/help", headers=hint_headers, json={"kind": "hint"})
    assert hint.status_code == 200 and _prompt(tablet, lesson).assistance == "hint"
    key = _key()
    deferred = _same_deferral_twice(tablet, lesson, unfamiliar, key)
    replacement = _replacement(deferred, unfamiliar)
    assert _defer(tablet, lesson, replacement, key).json() == {"code": "idempotency_conflict"}
    assert _answer(tablet, lesson, unfamiliar, _key()).json() == {"code": "exercise_not_current"}
    late_help = tablet.post(f"{path}/help", headers={**GUARD, **_key()}, json={"kind": "hint"})
    assert late_help.json() == {"code": "exercise_not_current"}
    replay_help = tablet.post(f"{path}/help", headers=hint_headers, json={"kind": "hint"})
    assert replay_help.json() == {**hint.json(), "progress": deferred.json()}
    assert tablet.get("/api/v1/kid/treasury").json() == {"balance": 100}
    assert family.daily_result() is None

    with TestClient(create_app(auth_clock=lambda: family.now), base_url=COOKIE_ORIGIN,
                    cookies=tablet.cookies) as reloaded:
        assert tablet.post("/api/v1/kid/lock", headers=GUARD).status_code == 204
        assert _defer(reloaded, lesson, unfamiliar, key).status_code == 401
        assert _unlock(reloaded, _PIN) == 200
        assert _start(reloaded, _key(), 200, "daily").mission_id == lesson.mission_id
        assert reloaded.get(_progress_path(lesson)).json() == deferred.json()
        assert _defer(reloaded, lesson, unfamiliar, key).json() == deferred.json()
        _complete_after_defer(reloaded, lesson, replacement.remaining)
    assert _unlock(tablet, _PIN) == 200
    assert family.daily_result() == {
        "mission_id": str(lesson.mission_id), "practice_date": lesson.practice_date.isoformat(),
        "independent": 12, "assisted": 0, "revealed": 0,
    }
    export = family.parent.post(EXPORT, headers=family.owner, json={"password": _PASSWORD})
    assert export.status_code == 200, export.text
    saved, = export.json()["missions"]
    skipped = next(item for item in saved["exercises"] if item["id"] == str(unfamiliar.exercise_id))
    assert skipped["retired"] and skipped["deferred_at"] and not skipped["attempts"]
    assert export.json()["kids"][0]["topic_pauses"] == [{
        "topic": "division", "exercise_id": skipped["id"], "returns_on": "2026-11-01",
    }]
    attempts = [attempt for item in saved["exercises"] for attempt in item["attempts"]]
    assert len(attempts) == 12 and {attempt["active_ms"] for attempt in attempts} == {2000}
    assert original.json()["attempt_id"] in {attempt["id"] for attempt in attempts}
    assert tablet.get("/api/v1/kid/treasury").json() == {"balance": 115}
    return lesson, unfamiliar, key


def verify_topic_pause_calendar(engine: Engine) -> None:
    # The fall clock change makes Berlin day 13 end more than 14 * 24 hours after the pause.
    with _family(engine, "pause-calendar", datetime(2026, 10, 17, 22, 1, tzinfo=UTC), arithmetic_only=True) as family:
        tablet = family.tablet
        initial, skipped, key = _verify_resume_and_result(engine, family)
        assert initial.practice_date == date(2026, 10, 18)
        extra = _start(tablet, _key(), 201, "extra", after=initial.mission_id)
        assert _counts(tablet, extra) == {"multiplication": 12}

        family.advance(datetime(2026, 10, 31, 22, 59, tzinfo=UTC))
        assert _defer(tablet, initial, skipped, key).status_code == 200
        still_paused = _start(tablet, _key(), 201, "daily")
        assert still_paused.practice_date == date(2026, 10, 31)
        assert _counts(tablet, still_paused) == {"multiplication": 12}
        family.advance(datetime(2026, 10, 31, 23, 0, tzinfo=UTC))
        returns = _start(tablet, _key(), 201, "daily")
        assert returns.practice_date == date(2026, 11, 1)
        assert _counts(tablet, returns, easy_division=True) == {"multiplication": 11, "division": 1}
        family.advance(datetime(2026, 11, 1, 23, 0, tzinfo=UTC))
        regular = _start(tablet, _key(), 201, "daily")
        assert _counts(tablet, regular) == {"multiplication": 6, "division": 6}
        # If the class still hasn't learned the topic, the child can pause
        # it again from the easy return rather than having to answer it.
        extra = _start(tablet, _key(), 201, "extra", after=regular.mission_id)
        unfamiliar = _before_division(tablet, extra)
        _replacement(_defer(tablet, extra, unfamiliar, _key()), unfamiliar)
        family.advance(family.now + timedelta(days=14))
        returns = _start(tablet, _key(), 201, "daily")
        easy = _before_division(tablet, returns)
        _easy_division(_draft(easy))
        _replacement(_defer(tablet, returns, easy, _key()), easy)
        family.advance(family.now + timedelta(days=1))
        assert _counts(tablet, _start(tablet, _key(), 201, "daily")) == {"multiplication": 12}
        family.erase()
    print("PASS: #223 paired tablet resume, concurrent retry, help, clean result, extra and Berlin DST return")


def _stop(tablet: TestClient, lesson: MissionSummary, prompt: NumericPrompt) -> None:
    key = _key()
    for _ in range(2):
        response = _defer(tablet, lesson, prompt, key)
        assert response.status_code == 200 and response.json() == _STOPPED, response.text
    assert tablet.get(_progress_path(lesson)).json() == _STOPPED


def _verify_downgrade_guard_and_erasure(engine: Engine, family: _Family) -> None:
    kid = UUID(family.kid)
    config = migration_config()
    with engine.begin() as connection:
        lock_migrations(connection)
        config.attributes["connection"] = connection
        with raises(RuntimeError, match="without losing lesson history"), connection.begin_nested():
            command.downgrade(config, PRIOR)
        assert connection.scalar(select(_PAUSES.c.topic).where(_PAUSES.c.kid_id == kid)) == "multiplication"
        assert len(connection.scalars(select(_DEFERS.c.exercise_id).where(_DEFERS.c.kid_id == kid)).all()) == 4
    family.erase()
    with engine.connect() as connection:
        assert not connection.execute(select(_PAUSES).where(_PAUSES.c.kid_id == kid)).first()
        assert not connection.execute(select(_DEFERS).where(_DEFERS.c.kid_id == kid)).first()
    assert family.tablet.get(PRACTICE).status_code in (401, 403)


def verify_topic_pause_schoolwork(engine: Engine) -> None:
    with _family(engine, "pause-schoolwork", datetime(2026, 9, 2, 12, tzinfo=UTC), arithmetic_only=True) as family:
        tablet = family.tablet
        old_work = family.upload(1, _DIVISION_WORK)
        old_key = _key()
        old_confirmation = family.confirm(old_work, old_key).json()
        assert old_confirmation["confirmed_items"][0]["operands"] == [42, 7]
        old_focus = family.upload(2, _MIXED.model_dump_json().encode())
        assert family.record_focus(old_focus).json() == {"topics": ["division"]}

        family.now += timedelta(minutes=1)
        daily = _start(tablet, _key(), 201, "daily")
        skipped = _before_division(tablet, daily)
        _replacement(_defer(tablet, daily, skipped, _key()), skipped)
        _complete_after_defer(tablet, daily, skipped.remaining)
        first_result = family.daily_result()
        balance = tablet.get("/api/v1/kid/treasury").json()

        extra = _start(tablet, _key(), 201, "extra", after=daily.mission_id)
        prompt = _prompt(tablet, extra)
        assert _draft(prompt).operation == "multiplication"
        assert _answer(tablet, extra, prompt, _key(), wrong=True).status_code == 201
        retry = _prompt(tablet, extra)
        assert retry.phase == 2 and retry.exercise_id == prompt.exercise_id
        assert _defer(tablet, extra, retry, _key()).status_code == 409
        assert _prompt(tablet, extra) == retry
        assert _answer(tablet, extra, retry, _key()).status_code == 201
        _stop(tablet, extra, _prompt(tablet, extra))
        assert family.daily_result() == first_result
        assert tablet.get("/api/v1/kid/treasury").json() == balance
        assert tablet.get(PRACTICE).json()["available_mission_types"] == ["fresh"]
        _reject_start(tablet, "extra", daily.mission_id)

        family.advance(family.now + timedelta(days=1))
        fresh_focus = family.upload(3, _MIXED.model_dump_json().encode())
        pending = family.upload(4, _DIVISION_WORK)
        # Neither the old focus replay, the old detailed receipt replay, nor an unconfirmed draft
        # is new evidence. Confirming unrelated schoolwork may restore multiplication, not division.
        assert family.record_focus(old_focus).json() == {"topics": ["division"]}
        assert family.confirm(old_work, old_key).json() == old_confirmation
        assert tablet.get(PRACTICE).json()["available_mission_types"] == ["fresh"]
        _reject_start(tablet, "daily")
        worksheet = _start(tablet, _key(), 201, "fresh")
        worksheet_prompt = _prompt(tablet, worksheet)
        assert _draft(worksheet_prompt).operation == "division"
        assert _defer(tablet, worksheet, worksheet_prompt, _key()).status_code == 409
        assert family.record_focus(fresh_focus).json() == {"topics": ["division"]}
        assert _prompt(tablet, worksheet) == worksheet_prompt
        assert _counts(tablet, worksheet) == {"division": 12}

        # New selected focus brings back division alone. Stop this daily too.
        assert "daily" in tablet.get(PRACTICE).json()["available_mission_types"]
        restored = _start(tablet, _key(), 201, "daily")
        division = _prompt(tablet, restored)
        assert _draft(division).operation == "division"
        _stop(tablet, restored, division)
        assert family.daily_result() == first_result

        family.now += timedelta(minutes=1)
        assert family.record_focus(fresh_focus).json() == {"topics": ["division"]}
        _reject_start(tablet, "daily")
        times = family.upload(5, _TIMES_WORK)
        family.confirm(times, _key())
        unrelated = _start(tablet, _key(), 201, "daily")
        still_paused = _prompt(tablet, unrelated)
        assert _draft(still_paused).operation == "multiplication"
        family.confirm(pending, _key())
        assert _prompt(tablet, unrelated) == still_paused
        assert _counts(tablet, unrelated) == {"multiplication": 12}
        family.advance(family.now + timedelta(days=1))
        returned = _start(tablet, _key(), 201, "daily")
        assert _counts(tablet, returned) == {"multiplication": 4, "division": 8}

        # Leave an active pause as well as replay keys for the erasure check.
        extra = _start(tablet, _key(), 201, "extra", after=returned.mission_id)
        multiplication = _prompt(tablet, extra)
        assert _draft(multiplication).operation == "multiplication"
        _replacement(_defer(tablet, extra, multiplication, _key()), multiplication)
        _verify_downgrade_guard_and_erasure(engine, family)
    print("PASS: #223 early return, current-round isolation, honest stops, worksheet independence and erasure")


def verify_topic_pause_return_only(engine: Engine) -> None:
    start = datetime(2026, 9, 2, 12, tzinfo=UTC)
    for staggered in (True, False):
        name = "pause-one-return" if staggered else "pause-two-returns"
        with _family(engine, name, start, arithmetic_only=True) as family:
            tablet = family.tablet
            first = _start(tablet, _key(), 201, "daily")
            division = _before_division(tablet, first)
            _replacement(_defer(tablet, first, division, _key()), division)
            _complete_after_defer(tablet, first, division.remaining)
            if staggered:
                family.advance(start + timedelta(days=1))
                second = _start(tablet, _key(), 201, "daily")
            else:
                second = _start(tablet, _key(), 201, "extra", after=first.mission_id)
            multiply = _prompt(tablet, second)
            assert _draft(multiply).operation == "multiplication"
            _stop(tablet, second, multiply)
            assert tablet.get("/api/v1/kid/treasury").json() == {"balance": 115}

            family.advance(start + timedelta(days=14))
            assert tablet.get(PRACTICE).json()["available_mission_types"] == ["daily"]
            returns = _start(tablet, _key(), 201, "daily")
            easy = _prompt(tablet, returns)
            assert easy.remaining == 12
            if not staggered:
                # Both return today. Re-defer the easy multiplication item;
                # the remaining division topic should still support a full round.
                draft = _draft(easy)
                assert draft.operation == "multiplication" and draft.operands[1] in DAILY_EASY_GROUPS
                easy = _replacement(_defer(tablet, returns, easy, _key()), easy)
            _easy_division(_draft(easy))
            _complete_after_defer(tablet, returns, 12, "division")
            assert tablet.get("/api/v1/kid/treasury").json() == {"balance": 130}
            assert family.daily_result() == {
                "mission_id": str(returns.mission_id), "practice_date": returns.practice_date.isoformat(),
                "independent": 12, "assisted": 0, "revealed": 0,
            }
            family.erase()
    print("PASS: #223 return-only rounds start easy, fill all 12 slots and pay the normal reward")
