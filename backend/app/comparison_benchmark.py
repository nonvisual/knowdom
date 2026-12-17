import os
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO

from PIL import Image, ImageDraw, ImageFont

from app.services.extraction import extraction_scope
from app.services.llm.ollama import OllamaVisionAdapter
from app.services.llm.provider import (
    MalformedExtraction,
    ModelProvider,
    SanitizedPage,
    UnsupportedFixture,
)
from app.services.llm.schemas import ExcludedRow, ExtractedComparison, VisionExtraction
from app.services.worksheet_review import preview_items

Signature = tuple[str, tuple[int, ...], str | None, str, str, bool]

_EXCLUDED: Signature = ("excluded", (), None, "", "unsupported_layout", False)
_SUM: Signature = ("addition", (42, 36), "78", "unmarked", "inline", True)


@dataclass(frozen=True)
class Layout:
    name: str
    labels: tuple[tuple[int, int, str], ...]
    expected: tuple[Signature, ...]
    complete: bool = True
    teacher_tick: tuple[int, int] | None = None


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
    ), (_SUM,), complete=False),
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
    with BytesIO() as data:
        image.save(data, format="PNG")
        return data.getvalue()


def score(layout: Layout, draft: VisionExtraction | None) -> tuple[str, ...]:
    if draft is None:
        return ("unexpected rejection",) if layout.complete else ()
    errors = []
    usable = {item.ordinal for item in preview_items(draft)}
    if layout.complete and not draft.coverage_allows_confirmation:
        errors.append("unexpected incomplete coverage")
    if not layout.complete and draft.coverage_allows_confirmation:
        errors.append("false completeness: cropped page permits confirmation")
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
        if layout.complete or supported:
            observed[item.ordinal] = signature
    expected = dict(enumerate(layout.expected, 1))
    for ordinal in sorted(observed.keys() | (expected.keys() if layout.complete else set())):
        actual, reference = observed.get(ordinal), expected.get(ordinal)
        if actual != reference:
            errors.append(f"row {ordinal}: expected {reference!r}, got {actual!r}")
    return tuple(errors)


def comparison_benchmark() -> None:
    adapter = OllamaVisionAdapter(os.environ)
    identity = adapter.identity()
    print(f"Ollama {identity.version}; model {identity.model}; digest {identity.digest}", flush=True)
    provider = ModelProvider(adapter)
    scope = extraction_scope("DE-BB", "taxonomy/v0.1")
    failures = 0
    for layout in _LAYOUTS:
        image = _render(layout)
        try:
            extracted = provider.vision_extractor(
                SanitizedPage("image/png", image), received_sha256=sha256(image).hexdigest(), scope=scope,
            )
        except (MalformedExtraction, UnsupportedFixture) as error:
            draft = None
            outcome = f"rejected ({type(error).__name__})"
        else:
            draft = extracted
            outcome = f"coverage={extracted.coverage}; rows={len(extracted.items)}"
        errors = score(layout, draft)
        failures += bool(errors)
        details = "; ".join(errors) if errors else "matches row/coverage reference"
        print(f"{layout.name}: {outcome}; {details}", flush=True)
    if adapter.identity() != identity:
        raise RuntimeError("The Ollama installation changed during worksheet comparison.")
    print(f"#152 holdout: {len(_LAYOUTS) - failures}/{len(_LAYOUTS)} layouts passed", flush=True)
    if failures:
        raise RuntimeError("Comparison holdout differs from the reference; see row mismatches above.")
