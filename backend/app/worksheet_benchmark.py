import os
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.core.arithmetic import Operation
from app.services.extraction import extraction_scope
from app.services.llm.ollama import OllamaVisionAdapter
from app.services.llm.provider import ModelProvider, SanitizedPage
from app.services.llm.schemas import ExtractedItem, VisionExtraction
from app.services.photo_sanitization import sanitize_photo

_FIXTURE = Path("docs/fixtures/f027-handwritten-example2")
_PART_6: tuple[tuple[Operation, tuple[int, int]], ...] = (
    ("addition", (200, 100)),
    ("addition", (300, 200)),
    ("subtraction", (500, 200)),
    ("addition", (400, 300)),
    ("subtraction", (600, 400)),
    ("multiplication", (3, 4)),
    ("multiplication", (5, 6)),
    ("multiplication", (7, 8)),
    ("addition", (250, 150)),
    ("addition", (370, 120)),
    ("addition", (560, 290)),
    ("subtraction", (480, 150)),
    ("addition", (620, 250)),
    ("subtraction", (740, 280)),
    ("subtraction", (830, 450)),
    ("addition", (390, 340)),
)


class _Observation(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)
    answer: Annotated[str, StringConstraints(pattern=r"^[0-9]{1,6}$")]
    mark: Literal["x"] | None


class _Reference(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)
    image_sha256: str
    rows: dict[str, _Observation]


def _compare(reference: _Reference, draft: VisionExtraction) -> None:
    answers = marks = 0
    mismatches: list[str] = []
    for number, (operation, operands) in enumerate(_PART_6, 1):
        expected = reference.rows[str(number)]
        mark = "incorrect" if expected.mark == "x" else "unmarked"
        label = f"Part 6 row {number} ({operation} {operands})"
        matches = [item for item in draft.items if isinstance(item, ExtractedItem) and item.layout == "inline"
                   and item.operation == operation and item.operands == operands]
        if len(matches) != 1:
            ordinals = ", ".join(str(item.ordinal) for item in matches)
            detail = f"duplicate extraction rows {ordinals}" if matches else "missing matching inline row"
            mismatches.append(f"{label}: {detail}; expected answer {expected.answer!r}, mark {mark}.")
            continue
        item = matches[0]
        answers += item.observed_answer == expected.answer
        marks += item.observed_mark == mark
        if item.observed_answer != expected.answer or item.observed_mark != mark:
            mismatches.append(
                f"{label}: expected answer {expected.answer!r}, mark {mark}; "
                f"got answer {item.observed_answer!r}, mark {item.observed_mark}."
            )
    print(f"Part 6 exact matches: answers {answers}/{len(_PART_6)}; marks {marks}/{len(_PART_6)}")
    for mismatch in mismatches:
        print(mismatch)
    if mismatches:
        raise RuntimeError("Part 6 transcription differs from the reference; see row mismatches above.")


def compare_worksheet() -> None:
    reference = _Reference.model_validate_json((_FIXTURE / "reference.v1.json").read_bytes())
    image = (_FIXTURE / "worksheet.png").read_bytes()
    digest = sha256(image).hexdigest()
    if digest != reference.image_sha256 or reference.rows.keys() != {
        str(number) for number in range(1, len(_PART_6) + 1)
    }:
        raise ValueError("The handwritten worksheet fixture or row list does not match the reference.")

    adapter = OllamaVisionAdapter(os.environ)
    identity = adapter.identity()
    print(f"Ollama {identity.version}; model {identity.model}; digest {identity.digest}", flush=True)
    draft = ModelProvider(adapter).vision_extractor(
        SanitizedPage("image/png", sanitize_photo(image, "image/png")),
        received_sha256=digest, scope=extraction_scope("DE-BB", "taxonomy/v0.1"),
    )
    if adapter.identity() != identity:
        raise RuntimeError("The Ollama installation changed during worksheet comparison.")
    _compare(reference, draft)
