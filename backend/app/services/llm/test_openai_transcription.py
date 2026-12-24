import json
from base64 import b64encode
from hashlib import sha256
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from app.services.llm import openai_transcription, worksheet_reader
from app.services.llm.openai_transcription import (
    ChatProfile,
    OpenAITranscriptionAdapter,
)
from app.services.llm.provider import (
    ExtractionScope,
    ModelProvider,
    ProviderUnavailable,
    SanitizedPage,
    UnsupportedFixture,
)
from app.services.llm.schemas import ExtractedItem

_PROFILE = ChatProfile(provider="openai", model="vision-test", max_completion_tokens=2048, request_cents=4)
_ENV = {
    "KNOWDOM_SYNTHETIC_OPENAI_ENDPOINT": openai_transcription.CHAT_ENDPOINT,
    "KNOWDOM_OPENAI_VISION_PROJECT": "proj_test",
    "KNOWDOM_OPENAI_VISION_SECRET_REF": "OPENAI_API_KEY",
    "OPENAI_API_KEY": "sk-test",
}
_SCOPE = ExtractionScope("DE-BB", "taxonomy/v0.1", {"A2": "Mental arithmetic"})
_FIXTURE = Path(__file__).resolve().parents[4] / "docs/fixtures/m1-a4-single-error/worksheet.png"


def test_openai_full_page_uses_production_reader(monkeypatch: pytest.MonkeyPatch) -> None:
    page = SanitizedPage("image/png", _FIXTURE.read_bytes())
    digest = sha256(page.content).hexdigest()
    transport = MagicMock()
    monkeypatch.setattr(openai_transcription, "HTTPSConnection", transport)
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
    adapter = OpenAITranscriptionAdapter(
        _ENV, profile=_PROFILE, prompts=prompts, inputs=frozenset({(digest, digest)}), reserve_request=reserve_request,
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
    assert all(request["store"] is False and request["model"] == _PROFILE.model
               for request in requests)
    assert transport.call_args.args[0] == "api.openai.com"

    with pytest.raises(UnsupportedFixture):
        adapter.extract(SanitizedPage("image/png", b"unlisted"), received_sha256=digest, scope=_SCOPE, repair=False)
    assert reserve_request.call_count == 2


def test_openai_benchmark_rejects_alternate_endpoint() -> None:
    env = {**_ENV, "KNOWDOM_SYNTHETIC_OPENAI_ENDPOINT": "https://another.example/v1/chat/completions"}
    with pytest.raises(ProviderUnavailable, match="Invalid synthetic"):
        OpenAITranscriptionAdapter(
            env, profile=_PROFILE, prompts=worksheet_reader.ANCHORED_VISION_PROMPTS,
            inputs=frozenset(), reserve_request=MagicMock(),
        )
