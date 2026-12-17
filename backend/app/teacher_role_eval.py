import json
import os
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from time import monotonic
from typing import Protocol
from uuid import UUID

from PIL import Image, ImageDraw, ImageFont

from app.core.arithmetic import Operation, topic_for
from app.services.adaptive_practice import (
    DIVISION_REVIEW_PROMPT,
    GENERATOR_PROMPT,
    HYPOTHESIS_PROMPT,
    REVIEW_PROMPT,
    SET_REVIEW_PROMPT,
    DivisionReview,
    Drafts,
    HypothesisChoice,
    Review,
    Run,
    SetReview,
    _candidate,
    generator_slots,
    verify_candidate,
)
from app.services.extraction import extraction_scope
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.llm.ollama import OllamaVisionAdapter
from app.services.llm.provider import (
    ExtractionError,
    ModelProvider,
    SanitizedPage,
    UnsupportedFixture,
)
from app.services.llm.schemas import ExtractedItem, VisionExtraction
from app.services.llm.teacher import LocalTeacher, TeacherUnavailable
from app.services.photo_sanitization import sanitize_photo
from app.services.practice_objectives import Objective
from app.services.practice_plan import Pattern
from app.taxonomy.catalog import load_taxonomy

_COLUMN = Path("docs/fixtures/m1-a4-single-error")
Row = tuple[str, str, tuple[int, ...], str | None, str]


@dataclass(frozen=True)
class PageCase:
    name: str
    image: bytes
    expected: tuple[Row, ...]


class _Teacher(Protocol):
    def open(self) -> Run: ...


def _rows(extraction: VisionExtraction) -> tuple[Row, ...]:
    rows = []
    for row in extraction.items:
        if not isinstance(row, ExtractedItem):
            raise ValueError("The arithmetic-only evaluation received an unexpected row.")
        rows.append((row.layout, row.operation, row.operands, row.observed_answer, row.observed_mark))
    return tuple(rows)


def _synthetic_image(lines: tuple[str, ...]) -> bytes:
    image = Image.new("RGB", (880, 480), "white")
    draw = ImageDraw.Draw(image)
    for i, line in enumerate(lines):
        draw.text((100, 100 + i * 95), line, fill="black", font=ImageFont.load_default(size=48))
    with BytesIO() as data:
        image.save(data, format="PNG")
        return data.getvalue()


def grade_page(expected: tuple[Row, ...], observed: tuple[Row, ...]) -> tuple[int, int, int]:
    truth, actual = Counter(expected), Counter(observed)
    return (sum((truth & actual).values()), sum((actual - truth).values()), sum((truth - actual).values()))


def _parser() -> dict[str, object]:
    cases = (
        PageCase("column-reference", (_COLUMN / "worksheet.png").read_bytes(),
                 _rows(VisionExtraction.model_validate_json((_COLUMN / "extraction.v1.json").read_bytes()))),
        PageCase("division-only", _synthetic_image(("68 : 8 = 8 R 4", "54 : 9 = 6 R 0")), (
            ("inline", "division", (68, 8), "8R4", "unmarked"),
            ("inline", "division", (54, 9), "6R0", "unmarked"),
        )),
        PageCase("blank", _synthetic_image(()), ()),
        PageCase("unsupported-number-sense", _synthetic_image((
            "Vergleiche: 8764 > 8647",
            "Nachbarhunderter: 3700   3752   3800",
            "Nachbartausender: 5000   5291   6000",
        )), ()),
    )
    adapter = OllamaVisionAdapter(os.environ)
    identity = adapter.identity()
    provider = ModelProvider(adapter)
    scope = extraction_scope("DE-BB", "taxonomy/v0.1")
    matched = extra = missed = exact = abstentions = false_complete = failures = 0
    for case in cases:
        scorable = True
        try:
            found = provider.vision_extractor(
                SanitizedPage("image/png", sanitize_photo(case.image, "image/png")),
                received_sha256=sha256(case.image).hexdigest(), scope=scope,
            )
        except UnsupportedFixture:
            found = None
            abstentions += 1
        except ExtractionError:
            found = None
            failures += 1
            scorable = False
        observed = _rows(found) if found else ()
        tp, fp, fn = grade_page(case.expected, observed)
        matched += tp
        extra += fp
        missed += fn
        exact += scorable and not fp and not fn and observed == case.expected
        false_complete += bool(found and found.coverage == "complete" and (fp or fn))
    if adapter.identity() != identity:
        raise RuntimeError("The parser model changed during evaluation.")
    return {"cases": len(cases), "exact_pages": exact, "matched_rows": matched, "extra_rows": extra,
            "missed_rows": missed, "abstentions": abstentions, "failures": failures, "false_complete": false_complete,
            "model": identity.model, "runtime": identity.version, "digest": identity.digest}


def _teacher(teacher: LocalTeacher) -> dict[str, object]:
    run = teacher.open()
    cases: tuple[tuple[list[tuple[str, str, list[int]]], list[dict[str, object]], int], ...] = (
        ([("remainder", "omitted_remainder", []), ("remainder", "omitted_remainder", [])],
         [{"index": 0, "kind": "omitted_remainder", "references": [0, 1]}], 0),
        ([("remainder", "correct", []), ("remainder", "omitted_remainder", [])], [], -1),
        ([("multiplication", "incorrect", [6, 8]), ("multiplication", "incorrect", [3, 6])],
         [{"index": 0, "kind": "multiplication_fact", "references": [0, 1]}], 0),
    )
    correct = unsupported = missed = 0
    for observations, options, expected in cases:
        result = run.ask("teacher", HYPOTHESIS_PROMPT,
                         json.dumps({"observations": observations, "options": options}), HypothesisChoice)
        correct += result.option == expected
        unsupported += result.option not in {-1, expected}
        missed += result.option == -1 and expected != -1
    return {"cases": len(cases), "correct": correct, "unsupported": unsupported,
            "missed": missed, "manifest": run.provenance}


def _generator(teacher: _Teacher) -> dict[str, object]:
    run = teacher.open()
    labeled: tuple[tuple[Operation, tuple[int, ...]], ...] = (
        ("addition", (25, 14)), ("subtraction", (235, 14)), ("multiplication", (105, 123)),
        ("division", (48, 6)), ("division", (49, 6)),
    )
    expected = tuple(Objective.from_slot(Pattern(
        UUID(int=1), ArithmeticDraft(topic_id=topic_for(operation, "inline"), operation=operation,
                                     layout="inline", operands=operands), "new_mistakes",
    )) for operation, operands in labeled)
    catalog = load_taxonomy("DE-BB", "taxonomy/v0.1")
    batch = run.ask("generator", GENERATOR_PROMPT, json.dumps({
        "slots": generator_slots(expected, catalog),
        "exclusions": [], "previous_rejection": None, "requested_items": len(expected),
    }), Drafts)
    envelope_valid = len(batch.operands) == len(expected)
    diagnostic = 0
    verified_identities: set[tuple[Operation, tuple[int, ...]]] = set()
    for objective, operands in zip(expected, batch.operands, strict=False):
        try:
            draft = _candidate(objective.slot.draft, operands)
        except (ValueError, TeacherUnavailable):
            continue
        diagnostic += (tuple(len(str(value)) for value in draft.operands) == objective.digits
                       and (draft.operation != "subtraction" or draft.operands[0] >= draft.operands[1]))
        if envelope_valid:
            try:
                verified = verify_candidate(objective, operands, catalog, verified_identities)
            except (ValueError, TeacherUnavailable):
                continue
            verified_identities.add(verified.draft.identity)
    return {"requested": len(expected), "received": len(batch.operands),
            "envelope_valid": envelope_valid, "diagnostic_rows_valid": diagnostic,
            "runtime_valid_first_pass": len(verified_identities),
            "manifest": run.provenance}


def _reviewer(teacher: _Teacher) -> dict[str, object]:
    run = teacher.open()
    labels = ("addition", "subtraction", "multiplication", "division", "unclear", "unclear")
    review = run.ask("reviewer", REVIEW_PROMPT, json.dumps(
        ["67 + 39", "82 - 44", "9 × 6", "88 ÷ 7", "76 ? 3", "24 ÷ "],
    ), Review)
    actual = review.operations
    false_rejects = sum(i >= len(actual) or actual[i] != label for i, label in enumerate(labels[:4]))
    false_accepts = sum(i < len(actual) and actual[i] != "unclear" for i in (4, 5))
    duplicate = [{"objective": "addition", "task": task} for task in ("62 + 17", "17 + 62")]
    set_review = run.ask("reviewer", SET_REVIEW_PROMPT, json.dumps(duplicate), SetReview)
    modes = run.ask("reviewer", DIVISION_REVIEW_PROMPT,
                    json.dumps(["42 ÷ 7", "57 ÷ 8", "96 ÷ 6", "93 ÷ 9"]), DivisionReview).modes
    expected_modes = ("exact", "remainder", "exact", "remainder")
    mode_correct = sum(a == b for a, b in zip(modes, expected_modes, strict=False))
    return {"valid": 4, "invalid": 2, "operation_labels_received": len(actual),
            "operation_envelope_valid": len(actual) == len(labels),
            "operation_binding_valid": tuple(actual) == labels,
            "diagnostic_false_rejects": false_rejects, "diagnostic_false_accepts": false_accepts,
            "diagnostic_abstentions": actual[:len(labels)].count("unclear"),
            "duplicate_set_caught": set_review.finding == "repetition",
            "division_labels_received": len(modes), "division_envelope_valid": len(modes) == len(expected_modes),
            "division_binding_valid": tuple(modes) == expected_modes,
            "diagnostic_division_modes_correct": mode_correct, "division_modes_total": len(expected_modes),
            "manifest": run.provenance}


def role_eval() -> None:
    teacher = LocalTeacher(os.environ, monotonic)
    checks: dict[str, Callable[[], dict[str, object]]] = {
        "parser": _parser, "teacher": lambda: _teacher(teacher), "generator": lambda: _generator(teacher),
        "reviewer": lambda: _reviewer(teacher),
    }
    for role, run in checks.items():
        try:
            print(json.dumps({"suite": "local-role-eval.v1", "role": role, **run()}, sort_keys=True), flush=True)
        except (TeacherUnavailable, ExtractionError) as error:
            print(json.dumps({"suite": "local-role-eval.v1", "role": role, "outcome": "failed",
                              "reason": type(error).__name__}), flush=True)
