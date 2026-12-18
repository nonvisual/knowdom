import json
import os
from unittest.mock import MagicMock

import pytest

from app.services.llm import remote_vision
from app.services.llm.configuration import configured_model_provider
from app.services.llm.provider import (
    ExtractionScope,
    ProviderUnavailable,
    SanitizedPage,
)

_ENDPOINT = "https://eu.example/v1/chat/completions"
_REF = "TEST_REMOTE_VISION_KEY"


@pytest.fixture
def worker_config(monkeypatch: pytest.MonkeyPatch) -> None:
    for key, value in {
        "KNOWDOM_VISION_PROVIDER": "remote",
        "KNOWDOM_REMOTE_VISION_ENDPOINT": _ENDPOINT,
        "KNOWDOM_REMOTE_VISION_SECRET_REF": _REF,
        "KNOWDOM_REMOTE_VISION_MODEL": "vendor/first",
        _REF: "test-secret",
    }.items():
        monkeypatch.setenv(key, value)


def test_f027_worker_switches_provider_and_model_by_configuration(
    worker_config: None, monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport = MagicMock()
    monkeypatch.setattr(remote_vision, "HTTPSConnection", transport)
    monkeypatch.delenv("KNOWDOM_REMOTE_VISION_EU_EVIDENCE", raising=False)
    with pytest.raises(ProviderUnavailable, match="EU review reference"):
        configured_model_provider("remote", os.environ)
    transport.assert_not_called()
    monkeypatch.setenv("KNOWDOM_REMOTE_VISION_EU_EVIDENCE", "mock approval")
    response = transport.return_value.getresponse.return_value.__enter__.return_value
    response.status = 200
    response.length = 0
    response.getheader.return_value = "identity"
    rows = [
        {"kind": "arithmetic", "layout": "column", "printed_operator": "+", "operands": [21, 33],
         "answer": "54", "mark": "correct"},
        {"kind": "arithmetic", "layout": "column", "printed_operator": "+", "operands": [24, 28],
         "answer": "42", "mark": "incorrect"},
    ]
    response.read.return_value = json.dumps({
        "object": "chat.completion",
        "choices": [{"index": 0, "finish_reason": "stop", "message": {
            "role": "assistant", "content": json.dumps({"rows": rows, "issues": []}),
        }}],
    }).encode()
    scope = ExtractionScope("DE-BB", "taxonomy/v0.1", {"A4": "Column addition"})
    for endpoint, model in ((_ENDPOINT, "vendor/first"), ("https://another-eu.example/chat/completions", "vendor/second")):
        monkeypatch.setenv("KNOWDOM_REMOTE_VISION_ENDPOINT", endpoint)
        monkeypatch.setenv("KNOWDOM_REMOTE_VISION_MODEL", model)
        provider = configured_model_provider(os.environ["KNOWDOM_VISION_PROVIDER"], os.environ)
        result = provider.extract_once(
            SanitizedPage("image/png", b"nonfixture image"), received_sha256="nonfixture", scope=scope, repair=False,
        )
        assert result.schema_version == "vision-extraction.v3"
        assert len(result.items) == 2
        body = json.loads(transport.return_value.request.call_args.args[2])
        assert body["model"] == model
        assert body["store"] is False
        assert transport.call_args.args[0] == endpoint.split("/")[2]
    assert transport.call_count == 2

    monkeypatch.setenv("KNOWDOM_VISION_PROVIDER", "local")
    monkeypatch.setenv("KNOWDOM_OLLAMA_MODEL", "qwen3-vl:8b-instruct")
    configured_model_provider(os.environ["KNOWDOM_VISION_PROVIDER"], os.environ)
    assert transport.call_count == 2
