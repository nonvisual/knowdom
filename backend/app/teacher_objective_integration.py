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
from app.repositories.first_mission import ExerciseSnapshot, MissionSnapshot
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.llm import ollama, teacher
from app.services.llm.provider import ModelProvider
from app.services.parent_auth import provision_local_parent
from app.services.practice_plan import plan_block
from app.services.teacher_evidence import Skill, Trial, skill
from app.services.test_practice_objectives import MIXED, _trial
from app.services.verification.arithmetic import verify
from app.taxonomy.catalog import load_taxonomy
from app.teacher_start_integration import confirm_sheet
from app.test_teacher_test_adapter import Wire


def verify_teacher_paired_histories(engine: Engine) -> None:
    division = (_trial("division", 67, 6, "11R0"), _trial("division", 62, 6, "10R0"))
    factor = (_trial("multiplication", 6, 8, "42"), _trial("multiplication", 6, 4, "20"))
    success = _trial("multiplication", 6, 7, "42", "correct")
    outputs = [_publish_for_history(engine, name, trials) for name, trials in (
        ("division", division), ("factor", factor), ("abstention", (*factor, success)),
    )]
    division_order, factor_order, abstained_order = ([skill(draft) for draft in drafts] for drafts in outputs)
    assert division_order != factor_order
    for mode in ("exact", "remainder"):
        assert _probe_index(outputs[0], mode, 6) == division_order.index(mode)
    assert division_order.index("exact") < division_order.index("remainder")
    assert _probe_index(outputs[1], "multiplication", 6) < _probe_index(outputs[1], "exact", 6)
    assert abstained_order != division_order
    print("PASS: F-020 same worksheet publishes distinct ordered probes; newer success removes the factor hypothesis")


def _probe_index(drafts: tuple[ArithmeticDraft, ...], mode: Skill, factor: int) -> int:
    return next(i for i, draft in enumerate(drafts) if skill(draft) == mode
                and factor in (draft.operands if mode == "multiplication" else draft.operands[1:]))


def _publish_for_history(engine: Engine, name: str, trials: tuple[Trial, ...]) -> tuple[ArithmeticDraft, ...]:
    url = engine.url.render_as_string(hide_password=False)
    email, password, pin = f"teacher-history-{name}@example.test", "synthetic-password", "2473"
    family = provision_local_parent(url, email, password)
    now = datetime.now(UTC) - timedelta(days=2)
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
            confirm_sheet(engine, clock, parent, owner, family, kid_id, provider, (21, 22, 23))
            kid = UUID(kid_id)
            _seed_history(engine, family, kid, now, trials)
            now += timedelta(days=2)
            assert _unlock(tablet, pin) == 200
            saved = _start(tablet, _key(), 201)
            proposed = [payload for role, payload in wire.fixture.requests if role == "teacher" and isinstance(payload, dict)
                        and "pool_quotas" in payload]
            assert len(proposed) == 1
            if name == "abstention":
                assert proposed[0]["checked_focus"] is None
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
                for row, draft in zip(rows, drafts, strict=True):
                    assert row.answer_key == answer_for(draft.operation, draft.operands)
                family_data.erase(connection, family)
                return drafts


def _mixed_worksheet() -> bytes:
    rows = json.loads(MIXED.pages[0].item)
    return json.dumps({
        "schema_version": "vision-extraction.v2", "curriculum_id": MIXED.curriculum_id,
        "taxonomy_version": MIXED.taxonomy_version, "coverage": "complete", "issues": [],
        "items": [{"page": 1, "legibility": "clear", "observed_answer": row["answer"],
                   **{key: row[key] for key in ("ordinal", "topic_id", "operation", "layout", "operands", "observed_mark")}}
                  for row in rows],
    }).encode()


def _seed_history(engine: Engine, family: UUID, kid: UUID, now: datetime, trials: tuple[Trial, ...]) -> None:
    with engine.begin() as connection:
        source = first_mission.sources(connection, family, kid, now)["fresh"]
        receipt = source.pages[0].receipt_id
        day = now.astimezone(BERLIN).date()
        catalog = load_taxonomy(source.curriculum_id, source.taxonomy_version)
        focus_drafts = tuple(ArithmeticDraft.model_validate_json(raw) for raw, _, _ in trials)
        baseline = plan_block(source, kid, day, 1, mission_type="fresh")
        fillers = [item.verified.draft for item in baseline if item.verified.draft.identity not in
                   {draft.identity for draft in focus_drafts}]
        given = (*fillers[:12 - len(trials)], *focus_drafts)
        snapshots = tuple(ExerciseSnapshot(
            uuid4(), receipt, uuid4(), draft.model_dump_json(), str(checked.answer),
            checked.acceptance.model_dump_json(), checked.rule_version, checked.template_version, checked.verifier_version,
        ) for draft in given for checked in (verify(draft, catalog),))
        mission = MissionSnapshot(uuid4(), receipt, day, 1, "started", tuple(d.topic_id for d in given),
                                  tuple(item.id for item in snapshots))
        first_mission.save(connection, kid, mission, now, snapshots, source)
        for draft, row, (_, answer, verdict) in zip(focus_drafts, snapshots[-len(trials):], trials, strict=True):
            assert verdict == ("correct" if answer == answer_for(draft.operation, draft.operands) else "incorrect")
            attempt = numeric_attempts.save(connection, row.id, 1, answer,
                                            "correct" if verdict == "correct" else "incorrect", now, None)
            if skill(draft) == "remainder":
                rule = numeric_attempts.rule(connection, family, kid, mission.id, row.id)
                assert rule is not None
                numeric_attempts.record_daily_review(connection, kid, rule, day, attempt.id, "again")
        numeric_attempts.complete(connection, mission.id, now)
