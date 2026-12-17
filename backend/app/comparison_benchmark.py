import os
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO

from PIL import Image, ImageDraw, ImageFont

from app.services.extraction import extraction_scope
from app.services.llm.ollama import OllamaVisionAdapter
from app.services.llm.provider import ExtractionError, ModelProvider, SanitizedPage
from app.services.worksheet_review import ConfirmedComparison, preview_items

Signature = tuple[str, tuple[int, ...], str, str]


@dataclass(frozen=True)
class Layout:
    name: str
    labels: tuple[tuple[int, int, str], ...]
    expected: tuple[Signature, ...]
    excluded: int


_LAYOUTS = (
    Layout("stacked-sections", (
        (45, 28, "Setze <, = oder > ein."),
        (55, 96, "8764 > 8647"),
        (55, 166, "5000 [ ] 5000"),
        (45, 254, "Rechne: 42 + 36 = 78"),
        (45, 344, "Stellentafel"),
        (45, 406, "| T | H | Z | E |"),
        (45, 470, "| 4 | 1 | 0 | 7 |"),
    ), (("compare_natural", (8764, 8647), ">", "unmarked"), ("addition", (42, 36), "78", "unmarked")), 2),
    Layout("side-by-side", (
        (45, 32, "Vergleiche."), (430, 32, "Nachbarhunderter"),
        (45, 120, "1000 = 1000"), (430, 120, "[  ]  4250  [  ]"),
        (45, 208, "0 < 10000"),
    ), (("compare_natural", (1000, 1000), "=", "unmarked"),
        ("compare_natural", (0, 10000), "<", "unmarked")), 1),
    Layout("unsupported-only", (
        (45, 45, "Schreibe als Zahl."),
        (45, 120, "Zweitausendsechs  =  2006"),
        (45, 254, "Nachbartausender"),
        (45, 329, "5000   |   5674   |   6000"),
    ), (), 2),
    Layout("signed-and-decimal", (
        (45, 45, "Vergleiche."),
        (45, 130, "-6 < -1"),
        (45, 210, "1,4 < 2,7"),
    ), (), 2),
)


def _render(layout: Layout) -> bytes:
    image = Image.new("RGB", (880, 560), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=34)
    for x, y, text in layout.labels:
        draw.text((x, y), text, fill="black", font=font)
    with BytesIO() as data:
        image.save(data, format="PNG")
        return data.getvalue()


def comparison_benchmark() -> None:
    adapter = OllamaVisionAdapter(os.environ)
    identity = adapter.identity()
    print(f"Ollama {identity.version}; model {identity.model}; digest {identity.digest}", flush=True)
    provider = ModelProvider(adapter)
    scope = extraction_scope("DE-BB", "taxonomy/v0.1")
    false_supported = missed = rejected = false_complete = 0
    for layout in _LAYOUTS:
        image = _render(layout)
        try:
            draft = provider.vision_extractor(
                SanitizedPage("image/png", image), received_sha256=sha256(image).hexdigest(), scope=scope,
            )
        except ExtractionError as error:
            rejected += 1
            missed += len(layout.expected)
            print(f"{layout.name}: rejected ({type(error).__name__}); missed={len(layout.expected)}", flush=True)
            continue
        supported: Counter[Signature] = Counter()
        for item in preview_items(draft):
            signature: Signature
            if isinstance(item, ConfirmedComparison):
                signature = (item.draft.kind, (item.draft.left, item.draft.right), item.answer, item.observed_mark)
            else:
                signature = (item.operation, item.operands, item.answer, item.observed_mark)
            supported[signature] += 1
        expected = Counter(layout.expected)
        extra, missing = supported - expected, expected - supported
        false_supported += extra.total()
        missed += missing.total()
        abstained = len(draft.items) - supported.total()
        false_complete += int(draft.coverage == "complete" and (bool(missing) or abstained < layout.excluded))
        print(f"{layout.name}: coverage={draft.coverage}; false_supported={extra.total()} {list(extra.elements())}; "
              f"missed={missing.total()} {list(missing.elements())}; abstained={abstained}/{layout.excluded}", flush=True)
    if adapter.identity() != identity:
        raise RuntimeError("The Ollama installation changed during worksheet comparison.")
    print(f"#152 holdout: false_supported={false_supported}, missed={missed}, "
          f"rejected={rejected}, false_complete={false_complete}", flush=True)
    if false_supported or missed or rejected or false_complete:
        raise RuntimeError("Comparison holdout differs from the reference; see row mismatches above.")
