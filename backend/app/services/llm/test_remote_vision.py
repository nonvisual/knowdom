import json
from unittest.mock import MagicMock

import pytest

from app.services.llm import remote_vision
from app.services.llm.configuration import configured_model_provider
from app.services.llm.provider import (
    MAX_ATTEMPTS,
    ExtractionScope,
    MalformedExtraction,
    ProviderUnavailable,
    SanitizedPage,
)
from app.services.llm.schemas import ExtractedItem

_SCOPE = ExtractionScope("DE-BB", "taxonomy/v0.1", {"A2": "Mental arithmetic", "A4": "Column addition"})
_PAGE = SanitizedPage("image/png", b"nonfixture image")


@pytest.fixture
def settings() -> dict[str, str]:
    return {
        "KNOWDOM_REMOTE_VISION_ENDPOINT": "https://eu.example/v1/chat/completions",
        "KNOWDOM_REMOTE_VISION_SECRET_REF": "TEST_REMOTE_VISION_KEY",
        "KNOWDOM_REMOTE_VISION_MODEL": "vendor/first",
        "TEST_REMOTE_VISION_KEY": "test-secret",
    }


@pytest.fixture
def transport(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    transport = MagicMock()
    monkeypatch.setattr(remote_vision, "HTTPSConnection", transport)
    response = transport.return_value.getresponse.return_value.__enter__.return_value
    response.status = 200
    response.length = 0
    response.getheader.return_value = "identity"
    return transport


@pytest.mark.parametrize(("setting", "value"), [
    ("ENDPOINT", "http://eu.example/v1/chat/completions"),
    ("MAX_COMPLETION_TOKENS", "0"),
    ("TIMEOUT_SECONDS", "0"),
    ("TIMEOUT_SECONDS", "601"),
    ("SECRET_REF", "MISSING_TEST_CREDENTIAL"),
])
def test_f027_invalid_remote_settings_block_dispatch(
    transport: MagicMock, settings: dict[str, str], setting: str, value: str,
) -> None:
    settings[f"KNOWDOM_REMOTE_VISION_{setting}"] = value
    with pytest.raises(ProviderUnavailable):
        configured_model_provider("remote", settings)
    transport.assert_not_called()


def test_f027_worker_switches_provider_and_model_by_configuration(
    transport: MagicMock, settings: dict[str, str],
) -> None:
    response = transport.return_value.getresponse.return_value.__enter__.return_value
    rows = [
        {"kind": "arithmetic", "layout": "inline", "printed_operator": "+", "blank_position": "result", "operands": [21, 33],
         "answer": "54", "mark": "correct"},
        {"kind": "arithmetic", "layout": "inline", "printed_operator": "+", "blank_position": "second_addend",
         "operands": [34, 50], "answer": "17", "mark": "unmarked"},
        {"kind": "arithmetic", "layout": "inline", "printed_operator": "+", "blank_position": "first_addend",
         "operands": [16, 50], "answer": "35", "mark": "unmarked"},
    ]
    response.read.return_value = json.dumps({
        "object": "chat.completion",
        "choices": [{"index": 0, "finish_reason": "stop", "message": {
            "role": "assistant", "content": json.dumps({"rows": rows, "issues": []}),
        }}],
    }).encode()

    def check_request(host: str, model: str, limit: int) -> None:
        provider = configured_model_provider("remote", settings)
        result = provider.vision_extractor(_PAGE, received_sha256="nonfixture", scope=_SCOPE)
        assert result.schema_version == "vision-extraction.v3"
        observed = [(item.blank_position, item.operands, item.observed_answer)
                    for item in result.items if isinstance(item, ExtractedItem)]
        assert observed == [
            ("result", (21, 33), "54"),
            ("second_addend", (34, 50), "17"),
            ("first_addend", (16, 50), "35"),
        ]
        body = json.loads(transport.return_value.request.call_args.args[2])
        assert body["model"] == model
        assert body["max_completion_tokens"] == limit
        assert body["store"] is False
        assert "The handwritten number goes only in answer." in body["messages"][0]["content"]
        first, second = [json.loads(call.args[2])["messages"][0]["content"]
                         for call in transport.return_value.request.call_args_list[-2:]]
        assert "Never infer a split from a bare division" in first
        assert second.endswith(first)
        assert transport.call_args.args[0] == host

    check_request("eu.example", "vendor/first", 16384)
    assert transport.call_args.kwargs["timeout"] == 120
    settings["KNOWDOM_REMOTE_VISION_TIMEOUT_SECONDS"] = "480"
    settings["KNOWDOM_REMOTE_VISION_ENDPOINT"] = "https://another-eu.example/chat/completions"
    settings["KNOWDOM_REMOTE_VISION_MODEL"] = "vendor/second"
    settings["KNOWDOM_REMOTE_VISION_MAX_COMPLETION_TOKENS"] = "8192"
    check_request("another-eu.example", "vendor/second", 8192)
    assert transport.call_args.kwargs["timeout"] == 480

    settings["KNOWDOM_REMOTE_VISION_ENDPOINT"] = "https://eu.api.openai.com/v1/chat/completions"
    settings["KNOWDOM_REMOTE_VISION_MODEL"] = "gpt-4.1-mini"
    check_request("eu.api.openai.com", "gpt-4.1-mini", 8192)
    body = json.loads(transport.return_value.request.call_args.args[2])
    assert body["temperature"] == 0
    schema = body["response_format"]["json_schema"]["schema"]
    assert schema["properties"]["rows"]["maxItems"] == 64
    assert "pattern" in schema["$defs"]["ComparisonRow"]["properties"]["left"]

    settings["KNOWDOM_OLLAMA_MODEL"] = "qwen3-vl:8b-instruct"
    configured_model_provider("local", settings)
    assert transport.call_count == 6


def test_f027_remote_token_exhaustion_is_bounded_and_redacted(
    transport: MagicMock, settings: dict[str, str], caplog: pytest.LogCaptureFixture,
) -> None:
    response = transport.return_value.getresponse.return_value.__enter__.return_value
    response.read.return_value = json.dumps({
        "object": "chat.completion",
        "choices": [{"index": 0, "finish_reason": "length",
                     "message": {"role": "assistant", "content": "private output"}}],
    }).encode()
    provider = configured_model_provider("remote", settings)
    with pytest.raises(MalformedExtraction):
        provider.vision_extractor(_PAGE, received_sha256="nonfixture", scope=_SCOPE)
    assert transport.call_count == MAX_ATTEMPTS
    assert "token limit" in caplog.text
    assert "private output" not in caplog.text
    assert "test-secret" not in caplog.text
