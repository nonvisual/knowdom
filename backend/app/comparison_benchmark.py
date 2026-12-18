import os
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from typing import Literal

from PIL import Image, ImageDraw, ImageFont

from app.services.extraction import extraction_scope
from app.services.llm.ollama import OllamaIdentity, OllamaVisionAdapter
from app.services.llm.provider import (
    ExtractionScope,
    MalformedExtraction,
    ModelProvider,
    SanitizedPage,
    UnsupportedFixture,
)
from app.services.llm.schemas import ExcludedRow, ExtractedComparison, VisionExtraction
from app.services.llm.worksheet_rows import Box, Transcription
from app.services.worksheet_review import preview_items

Signature = tuple[str, tuple[int, ...], str | None, str, str, bool]
SupportedTask = tuple[str, tuple[int, ...], str | None, str]

_EXCLUDED: Signature = ("excluded", (), None, "", "unsupported_layout", False)
_SUM: Signature = ("addition", (42, 36), "78", "unmarked", "inline", True)


@dataclass(frozen=True)
class Layout:
    name: str
    labels: tuple[tuple[int, int, str], ...]
    expected: tuple[Signature, ...]
    coverage: Literal["complete", "crop", "no_usable"] = "complete"
    teacher_tick: tuple[int, int] | None = None
    answer_bar: tuple[int, int, int] | None = None
    anchors: tuple[tuple[int, int], ...] = ()


_LAYOUTS = (
    Layout("stacked-sections", (
        (45, 28, "Setze <, = oder > ein."),
        (55, 96, "8764 > 8647"),
        (55, 166, "5000 [ ] 5000"),
        (45, 254, "Rechne: 42 + 36 = 78"),
        (45, 344, "Stellentafel"),
        (45, 406, "| T | H | Z | E |"),
        (45, 470, "| 4 | 1 | 0 | 7 |"),
    ), (("compare_natural", (8764, 8647), ">", "unmarked", "visible", True),
        ("compare_natural", (5000, 5000), None, "unmarked", "blank", False), _SUM, _EXCLUDED)),
    Layout("mixed-conflicting-tick", (
        (45, 28, "Setze <, = oder > ein."),
        (55, 96, "8.764 < 8.647"),
        (45, 218, "Rechne: 42 + 36 = 78"),
    ), (("compare_natural", (8764, 8647), "<", "correct", "visible", True), _SUM),
        teacher_tick=(310, 114)),
    Layout("side-by-side", (
        (45, 32, "Vergleiche."), (430, 32, "Nachbarhunderter"),
        (45, 120, "1000 = 1000"), (430, 120, "[  ]  4250  [  ]"),
        (45, 208, "0 < 10000"),
    ), (("compare_natural", (1000, 1000), "=", "unmarked", "visible", True),
        ("compare_natural", (0, 10000), "<", "unmarked", "visible", True), _EXCLUDED)),
    Layout("number-word-only", (
        (45, 45, "Schreibe als Zahl."),
        (45, 120, "Zweitausendsechs  =  2006"),
    ), (_EXCLUDED,)),
    Layout("neighboring-thousands", (
        (45, 45, "Rechne: 42 + 36 = 78"),
        (45, 200, "Nachbartausender"),
        (45, 270, "5000   |   5674   |   6000"),
    ), (_SUM, _EXCLUDED)),
    Layout("signed-only", (
        (45, 45, "Vergleiche."),
        (45, 130, "-6 < -1"),
    ), (_EXCLUDED,)),
    Layout("decimal-only", (
        (45, 45, "Vergleiche."),
        (45, 130, "1,4 < 2,7"),
    ), (_EXCLUDED,)),
    Layout("cropped-right-edge", (
        (45, 45, "Rechne."),
        (45, 120, "42 + 36 = 78"),
        (727, 225, "543 + 227 = 770"),
    ), (_SUM,), coverage="crop", anchors=((157, 251),)),
    Layout("no-usable-clipped-only", (
        (45, 45, "Rechne."),
        (727, 225, "543 + 227 = 770"),
    ), (), coverage="no_usable"),
    Layout("repeated-comparison-tasks", (
        (45, 28, "Setze <, = oder > ein."),
        (55, 96, "6203 < 6023"),
        (55, 242, "6203 > 6023"),
        (55, 416, "6203 < 6023"),
    ), (
        ("compare_natural", (6203, 6023), "<", "unmarked", "visible", True),
        ("compare_natural", (6203, 6023), ">", "unmarked", "visible", True),
        ("compare_natural", (6203, 6023), "<", "unmarked", "visible", True),
    ), anchors=((170, 208), (170, 469), (170, 779))),
    Layout("fresh-arithmetic", (
        (45, 28, "Rechne."),
        (55, 96, "27 + 45 = 73"),
        (55, 169, "81 - 37 = 44"),
        (55, 242, "6 × 8 = 46"),
        (55, 315, "20 : 4 = 5"),
        (560, 96, "123"),
        (530, 145, "+ 256"),
        (560, 207, "378"),
    ), (
        ("addition", (27, 45), "73", "unmarked", "inline", True),
        ("subtraction", (81, 37), "44", "unmarked", "inline", True),
        ("multiplication", (6, 8), "46", "unmarked", "inline", True),
        ("division", (20, 4), "5", "unmarked", "inline", True),
        ("addition", (123, 256), "378", "unmarked", "column", True),
    ), answer_bar=(525, 193, 635), anchors=((169, 208), (163, 338), (145, 469), (139, 600), (665, 350))),
)


def _render(layout: Layout) -> bytes:
    image = Image.new("RGB", (880, 560), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=34)
    for x, y, text in layout.labels:
        draw.text((x, y), text, fill="black", font=font)
    if layout.teacher_tick is not None:
        x, y = layout.teacher_tick
        draw.line(((x, y), (x + 10, y + 11), (x + 35, y - 15)), fill="#b00020", width=5)
    if layout.answer_bar is not None:
        left, y, right = layout.answer_bar
        draw.line(((left, y), (right, y)), fill="black", width=3)
    with BytesIO() as data:
        image.save(data, format="PNG")
        return data.getvalue()


def _observations(draft: VisionExtraction | None) -> dict[int, Signature]:
    if draft is None:
        return {}
    usable = {item.ordinal for item in preview_items(draft)}
    observed: dict[int, Signature] = {}
    for item in draft.items:
        supported = item.ordinal in usable
        signature: Signature
        if isinstance(item, ExcludedRow):
            signature = ("excluded", (), None, "", item.reason, supported)
        elif isinstance(item, ExtractedComparison):
            signature = ("compare_natural", (item.left, item.right), item.observed_sign,
                         item.observed_mark, item.sign_status, supported)
        else:
            signature = (item.operation, item.operands, item.observed_answer,
                         item.observed_mark, item.layout, supported)
        observed[item.ordinal] = signature
    return observed


def _supported(rows: tuple[Signature, ...]) -> Counter[SupportedTask]:
    return Counter(_task(row) for row in rows if row[-1])


def _task(row: Signature) -> SupportedTask:
    kind, operands, answer, _, layout, _ = row
    return kind, operands, answer, layout


def score(layout: Layout, draft: VisionExtraction | None) -> tuple[str, ...]:
    observed = _observations(draft)
    if layout.coverage == "no_usable":
        return ("unexpected confirmable row",) if _supported(tuple(observed.values())) else ()
    if draft is None:
        return ("unexpected rejection",)
    errors = []
    if layout.coverage == "complete" and draft.coverage != "complete":
        errors.append("unexpected incomplete coverage")
    if layout.coverage == "crop" and (draft.coverage != "incomplete" or "missing_item" not in draft.issues):
        errors.append("false completeness: cropped page has no missing-content warning")
    expected = dict(enumerate(layout.expected, 1))
    for ordinal in sorted(observed.keys() | expected.keys()):
        actual, reference = observed.get(ordinal), expected.get(ordinal)
        if actual != reference:
            errors.append(f"row {ordinal}: expected {reference!r}, got {actual!r}")
    return tuple(errors)


def _covers(box: Box | None, x: int, y: int) -> bool:
    return box is not None and box[0] < x < box[2] and box[1] < y < box[3]


def score_locations(
    layout: Layout, reads: list[Transcription], scope: ExtractionScope,
) -> tuple[str, ...]:
    if not layout.anchors:
        return ()
    if len(reads) < 2:
        return ("missing localization evidence from both reads",)
    errors = []
    for read_number, read in enumerate(reads[-2:], 1):
        signatures = _observations(read.draft(scope))
        for ordinal, (x, y) in enumerate(layout.anchors, 1):
            at_anchor = [
                _task(signatures[index]) for index, row in enumerate(read.rows, 1) if _covers(row.box, x, y)
            ]
            if at_anchor != [_task(layout.expected[ordinal - 1])]:
                errors.append(f"read {read_number} row {ordinal}: task not uniquely grounded at reference ({x}, {y})")
    return tuple(errors)


class _BenchmarkAdapter(OllamaVisionAdapter):
    def __init__(self) -> None:
        super().__init__(os.environ)
        self.reads: list[Transcription] = []

    def _transcribe(
        self, page: SanitizedPage, identity: OllamaIdentity, instructions: str, context: str,
    ) -> Transcription:
        result = super()._transcribe(page, identity, instructions, context)
        self.reads.append(result)
        return result


def comparison_benchmark() -> None:
    adapter = _BenchmarkAdapter()
    identity = adapter.identity()
    print(f"Ollama {identity.version}; model {identity.model}; digest {identity.digest}", flush=True)
    provider = ModelProvider(adapter)
    scope = extraction_scope("DE-BB", "taxonomy/v0.1")
    failures = 0
    total_retained = total_expected = total_false = 0
    for layout in _LAYOUTS:
        adapter.reads.clear()
        image = _render(layout)
        digest = sha256(image).hexdigest()
        try:
            extracted = provider.vision_extractor(
                SanitizedPage("image/png", image), received_sha256=digest, scope=scope,
            )
        except (MalformedExtraction, UnsupportedFixture) as error:
            draft = None
            outcome = f"rejected ({type(error).__name__})"
        else:
            draft = extracted
            outcome = f"coverage={extracted.coverage}; rows={len(extracted.items)}"
        errors = (*score(layout, draft), *score_locations(layout, adapter.reads, scope))
        failures += bool(errors)
        expected = _supported(layout.expected)
        supported = _supported(tuple(_observations(draft).values()))
        retained = (expected & supported).total()
        false = (supported - expected).total()
        total_retained += retained
        total_expected += expected.total()
        total_false += false
        details = "; ".join(errors) if errors else "matches row/coverage reference"
        print(
            f"{layout.name}: image sha256={digest}; {outcome}; retained usable {retained}/{expected.total()}; "
            f"false supports {false}; {details}", flush=True,
        )
    if adapter.identity() != identity:
        raise RuntimeError("The Ollama installation changed during worksheet comparison.")
    print(
        f"#152 holdout: {len(_LAYOUTS) - failures}/{len(_LAYOUTS)} layouts passed; "
        f"retained usable {total_retained}/{total_expected}; false supports {total_false}", flush=True,
    )
    if failures:
        raise RuntimeError("Comparison holdout differs from the reference; see row mismatches above.")
