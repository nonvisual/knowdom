"""Shared production instructions and independent two-read transcription."""

import tomllib
from collections.abc import Callable
from pathlib import Path

from app.services.llm.provider import UnsupportedFixture
from app.services.llm.worksheet_image import Preparation
from app.services.llm.worksheet_rows import Transcription

PROMPT_DIR = Path(__file__).with_name("prompts")
_text: dict[str, str] = tomllib.loads((PROMPT_DIR / "worksheet_prompts.toml").read_text(encoding="utf-8"))
VISION_INITIAL_CONTEXT = _text["initial_context"]
VISION_REREAD_CONTEXT = _text["reread_context"]
VISION_REPAIR_SUFFIX = " " + _text["repair"]
ARITHMETIC_INSTRUCTIONS = _text["arithmetic"] + " "
_operators = ARITHMETIC_INSTRUCTIONS + _text["other_tasks"]
BASELINE_VISION_PROMPTS = (f"{_text['page']} {_operators}", _operators)
BALANCED_VISION_INSTRUCTIONS = f"{_text['inventory']} {BASELINE_VISION_PROMPTS[0]}"
ANSWER_SPACE_VISION_PROMPTS = (f"{BALANCED_VISION_INSTRUCTIONS} {_text['anchors']}", _text["reread"])
SPLIT_DIVISION_INSTRUCTIONS = _text["split_division"]
ANCHORED_VISION_PROMPTS = (
    f"{ANSWER_SPACE_VISION_PROMPTS[0]} {SPLIT_DIVISION_INSTRUCTIONS}", ANSWER_SPACE_VISION_PROMPTS[1],
)


def photo_instructions(preparation: Preparation, *, reread: bool) -> str:
    if preparation == "original":
        return ""
    suffix = " " + _text["photo_boxes"]
    if preparation == "shaded":
        suffix += " " + _text["photo_columns"]
        if not reread:
            suffix += " " + _text["photo_centres"]
    return suffix


def read_worksheet(
    transcribe: Callable[[str, str], Transcription], prompts: tuple[str, str], *, repair: bool,
) -> Transcription:
    initial, reread_prefix = prompts
    instructions = initial + VISION_REPAIR_SUFFIX if repair else initial
    rows = transcribe(instructions, VISION_INITIAL_CONTEXT)
    if rows.rows:
        reread = transcribe(f"{reread_prefix} {initial}", VISION_REREAD_CONTEXT)
        rows = rows.reconcile(reread)
    if not rows.rows:
        raise UnsupportedFixture("No agreed tasks found on the uploaded page.")
    return rows
