import json
import sys
from base64 import b64decode
from collections.abc import Callable
from pathlib import Path
from unittest.mock import Mock

import pytest
from PIL import Image

from app.cli import main
from app.services.llm.ollama import OllamaVisionAdapter
from app.services.llm.worksheet_rows import Row, Transcription
from app.services.photo_sanitization import sanitize_photo

_FIXTURE = Path("docs/fixtures/f027-handwritten-example2/worksheet.png")
_MODEL = "local-vision:example"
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
        kind="arithmetic", layout="inline", printed_operator=":", operands=(17, 4), answer="4R1", mark="correct",
        box=(100, 80, 300, 100),
    )]
    operators = {"addition": "+", "subtraction": "-", "multiplication": "×", "division": ":"}
    for i, line in enumerate(_EXPECTED.strip().splitlines(), 1):
        operation, left, right, answer, mark = line.split()
        page.append(Row.model_validate({
            "kind": "arithmetic", "layout": "inline", "printed_operator": operators[operation],
            "operands": (int(left), int(right)),
            "answer": answer, "mark": mark, "box": (100, 80 + i * 30, 300, 100 + i * 30),
        }))
    return page


@pytest.fixture
def simulate_ollama(monkeypatch: pytest.MonkeyPatch) -> Callable[[str], Mock]:
    monkeypatch.setattr(sys, "argv", ["knowdom", "compare-worksheet"])
    monkeypatch.setenv("KNOWDOM_OLLAMA_MODEL", _MODEL)
    monkeypatch.setenv("KNOWDOM_OLLAMA_PORT", "11435")

    def install(content: str) -> Mock:
        responses = {
            "/api/tags": {"models": [{"name": _MODEL, "digest": "1" * 64}]},
            "/api/version": {"version": "0.40.22"},
            "/api/chat": {
                "model": _MODEL, "done": True, "done_reason": "stop",
                "message": {"role": "assistant", "content": content},
            },
        }

        def request(method: str, path: str, body: bytes | None = None, *, timeout: int = 5) -> bytes:
            return json.dumps(responses[path]).encode()

        mock = Mock(side_effect=request)
        monkeypatch.setattr(OllamaVisionAdapter, "_request", mock)
        return mock

    return install


def test_f027_benchmark_scores_part_6_through_production_ocr(
    simulate_ollama: Callable[[str], Mock], transcript: list[Row], capsys: pytest.CaptureFixture[str],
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
    simulate_ollama: Callable[[str], Mock], transcript: list[Row], capsys: pytest.CaptureFixture[str],
) -> None:
    transcript[1] = transcript[1].model_copy(update={"answer": "301", "mark": "correct"})
    transcript[9] = transcript[9].model_copy(update={"mark": "unmarked"})
    transcript.pop(3)
    transcript.append(transcript[-1].model_copy(update={"box": (100, 650, 300, 670)}))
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
    simulate_ollama: Callable[[str], Mock], capsys: pytest.CaptureFixture[str],
) -> None:
    simulate_ollama('{"invalid":"unvalidated model output"}')
    assert main() == 1
    result = capsys.readouterr()
    assert "Vision provider returned an invalid extraction" in result.err
    assert "unvalidated model output" not in result.err
    assert "exact matches" not in result.out
