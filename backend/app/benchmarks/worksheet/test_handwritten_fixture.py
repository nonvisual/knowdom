import json
import sys
from base64 import b64decode
from collections.abc import Callable
from hashlib import sha256
from pathlib import Path
from unittest.mock import Mock

import pytest
from PIL import Image

from app.cli import main
from app.comparison_benchmark import Layout, _render
from app.services.extraction import extraction_scope
from app.services.llm.configuration import configured_model_provider
from app.services.llm.ollama import ANCHORED_VISION_PROMPTS, OllamaVisionAdapter
from app.services.llm.provider import MalformedExtraction, SanitizedPage
from app.services.llm.schemas import ExtractedNeighbour, VisionExtraction
from app.services.llm.test_worksheet_rows import HUNDREDS, THOUSANDS, transcription
from app.services.llm.worksheet_reader import (
    ANSWER_SPACE_VISION_PROMPTS,
    SPLIT_DIVISION_INSTRUCTIONS,
)
from app.services.llm.worksheet_rows import Row, Transcription
from app.services.photo_sanitization import sanitize_photo
from app.services.test_practice_plan import SIGN, SUM
from app.services.worksheet_review import preview_items

_FIXTURE = Path("docs/fixtures/f027-handwritten-example2/worksheet.png")
_MODEL = "local-vision:example"
InstallOllama = Callable[[str | tuple[str, ...]], Mock]
_EXPECTED = """
addition 200 100 300 unmarked
addition 300 200 500 unmarked
subtraction 500 200 300 unmarked
addition 400 300 700 unmarked
subtraction 600 400 200 unmarked
multiplication 3 4 12 unmarked
multiplication 5 6 30 unmarked
multiplication 7 8 56 unmarked
addition 250 150 400 incorrect
addition 370 120 490 unmarked
addition 560 290 850 unmarked
subtraction 480 150 330 unmarked
addition 620 250 870 unmarked
subtraction 740 280 460 incorrect
subtraction 830 450 380 incorrect
addition 390 340 730 unmarked
"""


@pytest.fixture
def transcript() -> list[Row]:
    page = [Row(
        kind="arithmetic", layout="inline", printed_operator=":", blank_position="result",
        operands=(17, 4), answer="4R1", mark="correct",
    )]
    operators = {"addition": "+", "subtraction": "-", "multiplication": "×", "division": ":"}
    for line in _EXPECTED.strip().splitlines():
        operation, left, right, answer, mark = line.split()
        page.append(Row.model_validate({
            "kind": "arithmetic", "layout": "inline", "printed_operator": operators[operation], "blank_position": "result",
            "operands": (int(left), int(right)),
            "answer": answer, "mark": mark,
        }))
    return page


@pytest.fixture
def simulate_ollama(monkeypatch: pytest.MonkeyPatch) -> InstallOllama:
    monkeypatch.setattr(sys, "argv", ["knowdom", "compare-worksheet"])
    monkeypatch.setenv("KNOWDOM_OLLAMA_MODEL", _MODEL)
    monkeypatch.setenv("KNOWDOM_OLLAMA_PORT", "11435")

    def install(content: str | tuple[str, ...]) -> Mock:
        responses = {
            "/api/tags": {"models": [{"name": _MODEL, "digest": "1" * 64}]},
            "/api/version": {"version": "0.40.22"},
        }
        scripted_reads = iter(content) if isinstance(content, tuple) else None

        def request(method: str, path: str, body: bytes | None = None, *, timeout: int = 5) -> bytes:
            if path == "/api/chat":
                return json.dumps({
                    "model": _MODEL, "done": True, "done_reason": "stop",
                    "message": {"role": "assistant", "content": next(scripted_reads) if scripted_reads else content},
                }).encode()
            return json.dumps(responses[path]).encode()

        mock = Mock(side_effect=request)
        monkeypatch.setattr(OllamaVisionAdapter, "_request", mock)
        return mock

    return install


def test_f027_benchmark_scores_part_6_through_production_ocr(
    simulate_ollama: InstallOllama, transcript: list[Row], capsys: pytest.CaptureFixture[str],
) -> None:
    request = simulate_ollama(
        Transcription(rows=tuple(transcript), issues=("uncertain_mark",)).model_dump_json()
    )
    assert main() == 0
    result = capsys.readouterr()
    assert "Ollama 0.40.22; model local-vision:example; digest " + "1" * 64 in result.out
    assert "Part 6 exact matches: answers 16/16; marks 16/16" in result.out
    assert result.err == ""
    [(method, path, body), (_, _, reread)] = [
        call.args for call in request.call_args_list if call.args[0] == "POST"
    ]
    assert (method, path) == ("POST", "/api/chat")
    payload = json.loads(body)
    assert payload["format"] == Transcription.model_json_schema()
    assert b64decode(payload["messages"][1]["images"][0]) == sanitize_photo(
        _FIXTURE.read_bytes(), "image/png",
    )
    assert json.loads(reread)["messages"][1]["images"] == payload["messages"][1]["images"]
    with Image.open(_FIXTURE) as image:
        assert not image.getexif()
        assert not image.info


def test_f027_benchmark_reports_wrong_observations_and_unmatched_rows(
    simulate_ollama: InstallOllama, transcript: list[Row], capsys: pytest.CaptureFixture[str],
) -> None:
    transcript[1] = transcript[1].model_copy(update={"answer": "301", "mark": "correct"})
    transcript[9] = transcript[9].model_copy(update={"mark": "unmarked"})
    transcript.pop(3)
    transcript.append(transcript[-1])
    simulate_ollama(Transcription(rows=tuple(transcript), issues=()).model_dump_json())
    assert main() == 1
    result = capsys.readouterr()
    assert "Part 6 exact matches: answers 13/16; marks 12/16" in result.out
    assert "Part 6 row 1 (addition (200, 100)): expected answer '300', mark unmarked; " \
           "got answer '301', mark correct." in result.out
    assert "Part 6 row 3 (subtraction (500, 200)): missing matching inline row" in result.out
    assert "Part 6 row 9 (addition (250, 150)): expected answer '400', mark incorrect; " \
           "got answer '400', mark unmarked." in result.out
    assert "Part 6 row 16 (addition (390, 340)): duplicate extraction rows 16, 17" in result.out
    assert "knowdom compare-worksheet: Part 6 transcription differs" in result.err


def test_f027_benchmark_fails_on_invalid_provider_output(
    simulate_ollama: InstallOllama, capsys: pytest.CaptureFixture[str],
) -> None:
    simulate_ollama('{"invalid":"unvalidated model output"}')
    assert main() == 1
    result = capsys.readouterr()
    assert "Vision provider returned an invalid extraction" in result.err
    assert "unvalidated model output" not in result.err
    assert "exact matches" not in result.out


def _worker_extract(image: bytes) -> VisionExtraction:
    provider = configured_model_provider("ollama", {"KNOWDOM_OLLAMA_MODEL": _MODEL})
    return provider.extract_once(
        SanitizedPage("image/png", image), received_sha256=sha256(image).hexdigest(),
        scope=extraction_scope("DE-BB", "taxonomy/v0.1"), repair=False,
    )


def test_f002_ollama_worker_uses_both_approved_reads_for_mixed_neighbours(simulate_ollama: InstallOllama) -> None:
    blank = {**THOUSANDS, "target": "5.000", "observed_left": 4000, "observed_right": None}
    first = transcription(HUNDREDS, SUM, THOUSANDS, blank, SIGN)
    second = transcription(HUNDREDS, SUM, {**THOUSANDS, "observed_right": 5000}, blank, SIGN)
    request = simulate_ollama((first.model_dump_json(), second.model_dump_json()))
    image = _render(Layout("scripted-worker-mixed", (
        (45, 28, "Nachbarhunderter: 3500     3.467     3400"),
        (45, 110, "8 + 7 = 15"),
        (45, 190, "Nachbartausender: 3000     3.467     4000"),
        (338, 254, "4000     5.000     ____"),
        (45, 340, "Vergleiche: 8764 < 8647"),
    ), ()))
    draft = _worker_extract(image)
    initial, reread_prefix = ANCHORED_VISION_PROMPTS
    # DEC-I192: retain the exact approved instructions underneath the #154 addition.
    assert sha256(json.dumps(ANSWER_SPACE_VISION_PROMPTS).encode()).hexdigest() == (
        "7df64c695b03666564fe9eda7124f33b2d438c6daf7398a48374b4a06d8a7ad2"
    )
    assert (initial, reread_prefix) == (
        f"{ANSWER_SPACE_VISION_PROMPTS[0]} {SPLIT_DIVISION_INSTRUCTIONS}", ANSWER_SPACE_VISION_PROMPTS[1],
    )
    assert sha256(json.dumps(ANCHORED_VISION_PROMPTS).encode()).hexdigest() == (
        "6018d2c66d9e6f2b35b5e1a3f529f9fa10bf834b2843250c449c2f80a2e3f6d9"
    )
    assert [call.args[:2] for call in request.call_args_list] == [
        ("GET", "/api/tags"), ("GET", "/api/version"), ("POST", "/api/chat"), ("POST", "/api/chat"),
    ]
    for call, prompt in zip(request.call_args_list[2:], (initial, f"{reread_prefix} {initial}"), strict=True):
        body = json.loads(call.args[2])
        assert body["messages"][0] == {"role": "system", "content": prompt}
        assert b64decode(body["messages"][1]["images"][0]) == image
    assert draft.coverage == "incomplete" and "unsupported_layout" in draft.issues
    observed, _, partial, _ = draft.items
    assert isinstance(observed, ExtractedNeighbour)
    assert (observed.target, observed.step, observed.observed_left, observed.observed_right) == (3467, 100, 3500, 3400)
    assert isinstance(partial, ExtractedNeighbour) and partial.target == 5000 and partial.observed_right is None
    assert [(item.ordinal, item.answer) for item in preview_items(draft)] == [
        (1, "3500|3400"), (2, "15"), (4, "<"),
    ]


@pytest.mark.parametrize("invalid_read", [1, 2])
def test_f002_ollama_worker_rejects_neighbour_answer_keys_in_either_read(
    simulate_ollama: InstallOllama, invalid_read: int,
) -> None:
    good = transcription(HUNDREDS, SIGN).model_dump_json()
    bad = json.dumps({"rows": [{**HUNDREDS, "answer_key": "3400|3500"}, SIGN], "issues": []})
    request = simulate_ollama((bad,) if invalid_read == 1 else (good, bad))
    with pytest.raises(MalformedExtraction):
        _worker_extract(_FIXTURE.read_bytes())
    assert request.call_count == 2 + invalid_read
