import json
from base64 import b64encode
from hashlib import sha256
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from app.services.llm import openai, worksheet_reader
from app.services.llm.openai_worksheet_benchmark import OpenAIWorksheetBenchmarkAdapter
from app.services.llm.provider import (
    ExtractionScope,
    ModelProvider,
    ProviderUnavailable,
    SanitizedPage,
    UnsupportedFixture,
)
from app.services.llm.schemas import ExtractedItem

_ENV = {
    "KNOWDOM_OPENAI_VISION_ENDPOINT": openai.CHAT_ENDPOINT,
    "KNOWDOM_OPENAI_VISION_PROJECT": "proj_test",
    "KNOWDOM_OPENAI_VISION_MODEL": "gpt-4.1-mini-2025-04-14",
    "KNOWDOM_OPENAI_VISION_SECRET_REF": "TEST_OPENAI_KEY",
    "TEST_OPENAI_KEY": "sk-test",
}
_ROUTE = openai._Route(openai.CHAT_ENDPOINT, "proj_test", "gpt-4.1-mini-2025-04-14", "TEST_OPENAI_KEY")
_SCOPE = ExtractionScope("DE-BB", "taxonomy/v0.1", {"A2": "Mental arithmetic"})
_FIXTURE = Path(__file__).resolve().parents[4] / "docs/fixtures/m1-a4-single-error/worksheet.png"


def test_openai_full_page_uses_production_reader(monkeypatch: pytest.MonkeyPatch) -> None:
    page = SanitizedPage("image/png", _FIXTURE.read_bytes())
    digest = sha256(page.content).hexdigest()
    monkeypatch.setitem(openai._REVIEWED_EU_ROUTES, _ROUTE, "test-only")
    transport = MagicMock()
    monkeypatch.setattr(openai, "HTTPSConnection", transport)
    response = transport.return_value.getresponse.return_value.__enter__.return_value
    response.status = 200
    response.length = 0
    response.getheader.return_value = "identity"
    row = {
        "kind": "arithmetic", "layout": "inline", "printed_operator": "+", "blank_position": "result",
        "operands": [21, 33], "answer": "53",
    }

    def reply(mark: str) -> bytes:
        return json.dumps({
            "object": "chat.completion", "choices": [{
                "index": 0, "finish_reason": "stop", "message": {
                    "role": "assistant", "content": json.dumps({"rows": [{**row, "mark": mark}], "issues": []}),
                },
            }],
        }).encode()

    response.read.side_effect = [reply("correct"), reply("unmarked")]
    reserve_request = MagicMock()
    prompts = worksheet_reader.ANCHORED_VISION_PROMPTS
    adapter = OpenAIWorksheetBenchmarkAdapter(
        _ENV, prompts=prompts, inputs=frozenset({(digest, digest)}), reserve_request=reserve_request,
    )
    result = ModelProvider(adapter).vision_extractor(page, received_sha256=digest, scope=_SCOPE)
    assert [(row.observed_answer, row.observed_mark) for row in result.items
            if isinstance(row, ExtractedItem)] == [("53", "uncertain")]
    assert reserve_request.call_count == 2
    requests = [json.loads(call.args[2]) for call in transport.return_value.request.call_args_list]
    initial, reread_prefix = prompts
    assert [request["messages"][0]["content"] for request in requests] == [initial, f"{reread_prefix} {initial}"]
    contexts = [worksheet_reader.VISION_INITIAL_CONTEXT, worksheet_reader.VISION_REREAD_CONTEXT]
    assert [request["messages"][1]["content"][0]["text"] for request in requests] == contexts
    image = "data:image/png;base64," + b64encode(page.content).decode("ascii")
    assert all(request["messages"][1]["content"][1]["image_url"]["url"] == image for request in requests)
    assert all(request["store"] is False and request["model"] == _ROUTE.model for request in requests)

    with pytest.raises(UnsupportedFixture):
        adapter.extract(SanitizedPage("image/png", b"unlisted"), received_sha256=digest, scope=_SCOPE, repair=False)
    assert reserve_request.call_count == 2


def test_openai_benchmark_requires_reviewed_route(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(openai, "_REVIEWED_EU_ROUTES", {})
    with pytest.raises(ProviderUnavailable, match="reviewed EU"):
        OpenAIWorksheetBenchmarkAdapter(
            _ENV, prompts=worksheet_reader.ANCHORED_VISION_PROMPTS, inputs=frozenset(), reserve_request=MagicMock(),
        )
