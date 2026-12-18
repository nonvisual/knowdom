import json
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from pytest import MonkeyPatch
from sqlalchemy import Engine, MetaData, Table

from app.api import create_app
from app.core.arithmetic import answer_for
from app.kid_auth_integration import (
    COOKIE_ORIGIN,
    _code,
    _onboard,
    _pair,
    _unlock,
)
from app.photo_extraction_integration import ScriptedAdapter
from app.repeat_practice_integration import _key, _start
from app.repositories import family_data, first_mission, numeric_attempts
from app.repositories.economy import BERLIN
from app.repositories.first_mission import ExerciseSnapshot, MissionSnapshot, Trial
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.llm import ollama, teacher
from app.services.llm.provider import ModelProvider
from app.services.parent_auth import provision_local_parent
from app.services.practice_plan import arithmetic_plan, plan_block
from app.services.teacher_evidence import Focus, Skill, skill
from app.services.test_practice_objectives import MIXED, _trial
from app.services.verification.arithmetic import verify
from app.taxonomy.catalog import load_taxonomy
from app.teacher_start_integration import confirm_sheet
from app.test_api import bearer, login
from app.test_teacher_test_adapter import Wire


def verify_teacher_paired_histories(engine: Engine) -> None:
    division = (_trial("division", 67, 6, "11R0"), _trial("division", 62, 6, "10R0"))
    factor = (_trial("multiplication", 6, 8, "42"), _trial("multiplication", 6, 4, "20"))
    success = _trial("multiplication", 6, 7, "42", "correct")
    six: Focus = ("multiplication", (6,))
    outputs = [_publish_for_history(engine, name, trials, focus) for name, trials, focus in (
        ("division", division, ("remainder", ())), ("factor", factor, six), ("abstention", (*factor, success), None),
    )]
    division_order, factor_order, abstained_order = ([skill(draft) for draft in drafts] for drafts in outputs)
    assert division_order != factor_order
    for mode in ("exact", "remainder"):
        assert _probe_index(outputs[0], mode, 6) == division_order.index(mode)
    assert division_order.index("exact") < division_order.index("remainder")
    assert _probe_index(outputs[1], "multiplication", 6) < _probe_index(outputs[1], "exact", 6)
    assert abstained_order != division_order
    for name, pair, before, focus, misses in (
        ("newer-sheet", (6, 7), False, None, 3),
        ("older-sheet", (6, 7), True, six, 3),
        ("repeated-calculation", (8, 6), False, None, 2),
    ):
        drafts = _publish_for_history(engine, name, factor, focus, success_pair=pair,
                                      confirmed_before=before, expected_misses=misses)
        if focus is not None:
            assert _probe_index(drafts, "multiplication", 6) < _probe_index(drafts, "exact", 6)
        print(f"PASS: F-020 {name} published with checked focus {focus} and {misses} distinct multiplication misses")


def _probe_index(drafts: tuple[ArithmeticDraft, ...], mode: Skill, factor: int) -> int:
    return next(i for i, draft in enumerate(drafts) if skill(draft) == mode
                and factor in (draft.operands if mode == "multiplication" else draft.operands[1:]))


def _publish_for_history(
    engine: Engine, name: str, trials: tuple[Trial, ...], focus: Focus | None,
    *, success_pair: tuple[int, int] | None = None, confirmed_before: bool = False, expected_misses: int = 0,
) -> tuple[ArithmeticDraft, ...]:
    url = engine.url.render_as_string(hide_password=False)
    email, password, pin = f"teacher-history-{name}@example.test", "synthetic-password", "2473"
    family = provision_local_parent(url, email, password)
    now = (datetime.now(UTC) - timedelta(days=2)).replace(hour=9, minute=0)
    wire = Wire()

    def clock() -> datetime:
        return now

    provider = ModelProvider(ScriptedAdapter(_mixed_worksheet))
    with MonkeyPatch.context() as config:
        config.setenv("KNOWDOM_DATABASE_URL", url)
        config.setenv("KNOWDOM_PARENT_AUTH_KEY", "d" * 64)
        config.setenv("KNOWDOM_SYNTHETIC_ONBOARDING", "1")
        config.setenv("KNOWDOM_AI_TEACHER", "1")
        config.setenv("KNOWDOM_TEACHER_SYNTHETIC_FAMILY", str(family))
        config.setattr(ollama, "HTTPConnection", wire.connection)
        config.setattr(teacher, "local_instances", lambda ports, budget: wire.instances)
        app = create_app(auth_clock=clock)
        with TestClient(app) as parent, TestClient(app, base_url=COOKIE_ORIGIN) as tablet:
            owner, kid_id = _onboard(parent, email, password, pin)
            assert _pair(tablet, _code(parent, owner)) == 204
            receipt, _ = confirm_sheet(engine, clock, parent, owner, family, kid_id, provider, (21, 22, 23))
            counterexample = None

            def confirm_success(pair: tuple[int, int]) -> str:
                sheet = ModelProvider(ScriptedAdapter(lambda: _mixed_worksheet(success_pair=pair)))
                confirmed, _ = confirm_sheet(engine, clock, parent, owner, family, kid_id, sheet, (31, 32, 33))
                return confirmed

            now += timedelta(minutes=1)
            if success_pair is not None and confirmed_before:
                counterexample = confirm_success(success_pair)
            kid = UUID(kid_id)
            now += timedelta(minutes=1)
            _seed_history(engine, family, kid, UUID(receipt), now, trials)
            now += timedelta(days=2)
            if success_pair is not None and not confirmed_before:
                owner = bearer(login(parent, email, password).access_token)
                counterexample = confirm_success(success_pair)
            assert _unlock(tablet, pin) == 200
            saved = _start(tablet, _key(), 201, "fresh" if counterexample is not None else "reinforcement")
            proposed = [payload for role, payload in wire.fixture.requests if role == "teacher" and isinstance(payload, dict)
                        and "pool_quotas" in payload]
            assert len(proposed) == 1, (name, wire.fixture.requests)
            assert proposed[0]["checked_focus"] == (None if focus is None else [focus[0], list(focus[1])]), name
            if counterexample is not None:
                counts = proposed[0]["observations"]
                assert isinstance(counts, list)
                assert ["multiplication", "correct", 1] in counts, name
                assert ["multiplication", "incorrect", expected_misses] in counts, name
            if name == "division":
                options = proposed[0]["options"]
                assert isinstance(options, list)
                assert any(row["pool"] == "due" and row["skill"] == "remainder" for row in options)
            with engine.begin() as connection:
                exercises = Table("mission_exercises", MetaData(), autoload_with=connection, schema="public")
                rows = connection.execute(exercises.select().where(exercises.c.mission_id == saved.mission_id)
                                          .order_by(exercises.c.ordinal)).all()
                drafts = tuple(ArithmeticDraft.model_validate_json(json.dumps(row.parameters)) for row in rows)
                assert len(rows) == 12 and all(row.template_version.startswith("llm.v1.") for row in rows)
                assert tuple(row.id for row in rows) == tuple(item for block in saved.blocks for item in block.exercise_ids)
                if counterexample is not None:
                    assert UUID(counterexample) in {row.source_receipt_id for row in rows}
                for row, draft in zip(rows, drafts, strict=True):
                    assert row.answer_key == answer_for(draft.operation, draft.operands)
                family_data.erase(connection, family)
                return drafts


def _mixed_worksheet(*, success_pair: tuple[int, int] | None = None) -> bytes:
    rows = json.loads(MIXED.pages[0].item) if success_pair is None else [{
        "ordinal": 1, "topic_id": "A2", "operation": "multiplication", "layout": "inline",
        "operands": success_pair, "observed_mark": "correct", "answer": answer_for("multiplication", success_pair),
    }, {
        "ordinal": 2, "topic_id": "A3", "operation": "division", "layout": "inline",
        "operands": [81, 9], "observed_mark": "correct", "answer": "9R0",
    }]
    return json.dumps({
        "schema_version": "vision-extraction.v2", "curriculum_id": MIXED.curriculum_id,
        "taxonomy_version": MIXED.taxonomy_version, "coverage": "complete", "issues": [],
        "items": [{"page": 1, "legibility": "clear", "observed_answer": row["answer"],
                   **{key: row[key] for key in ("ordinal", "topic_id", "operation", "layout", "operands", "observed_mark")}}
                  for row in rows],
    }).encode()


def _seed_history(
    engine: Engine, family: UUID, kid: UUID, receipt: UUID, now: datetime, trials: tuple[Trial, ...],
) -> None:
    with engine.begin() as connection:
        source = first_mission.sources(connection, family, kid, now)["fresh"]
        # Only the original page was used by the seeded mission.
        original = next(page for page in source.pages if page.receipt_id == receipt)
        source = first_mission.MissionSource(source.curriculum_id, source.taxonomy_version, (original,))
        day = now.astimezone(BERLIN).date()
        catalog = load_taxonomy(source.curriculum_id, source.taxonomy_version)
        focus_drafts = tuple(ArithmeticDraft.model_validate_json(trial.parameters) for trial in trials)
        baseline = plan_block(source, kid, day, 1, mission_type="fresh")
        assert arithmetic_plan(baseline)
        fillers = [item.verified.draft for item in baseline if item.verified.draft.identity not in
                   {draft.identity for draft in focus_drafts}]
        given = (*fillers[:12 - len(trials)], *reversed(focus_drafts))
        snapshots = tuple(ExerciseSnapshot(
            uuid4(), receipt, uuid4(), draft.model_dump_json(), str(checked.answer),
            checked.acceptance.model_dump_json(), checked.rule_version, checked.template_version, checked.verifier_version,
        ) for draft in given for checked in (verify(draft, catalog),))
        mission = MissionSnapshot(uuid4(), receipt, day, 1, "started", tuple(d.topic_id for d in given),
                                  tuple(item.id for item in snapshots))
        first_mission.save(connection, kid, mission, now, snapshots, source)
        attempted = zip(focus_drafts, reversed(snapshots[-len(trials):]), trials, strict=True)
        for index, (draft, row, trial) in enumerate(attempted):
            answer, verdict = trial.answer, trial.verdict
            assert verdict == ("correct" if answer == answer_for(draft.operation, draft.operands) else "incorrect")
            attempt = numeric_attempts.save(connection, row.id, 1, answer,
                                            "correct" if verdict == "correct" else "incorrect",
                                            now + timedelta(seconds=index), None)
            if skill(draft) == "remainder":
                rule = numeric_attempts.rule(connection, family, kid, mission.id, row.id)
                assert rule is not None
                numeric_attempts.record_daily_review(connection, kid, rule, day, attempt.id, "again")
        numeric_attempts.complete(connection, mission.id, now + timedelta(seconds=len(trials)))
