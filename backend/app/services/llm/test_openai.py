import json
import os
import traceback
from http.client import RemoteDisconnected
from pathlib import Path
from typing import cast
from unittest.mock import MagicMock

import pytest

from app.services.llm import openai
from app.services.llm.configuration import configured_model_provider
from app.services.llm.provider import (
    MAX_ATTEMPTS,
    ExtractionScope,
    MalformedExtraction,
    ProviderUnavailable,
    SanitizedPage,
)
from app.services.llm.schemas import VisionExtraction

_ENDPOINT = "https://eu.api.openai.com/v1/chat/completions"
_PROJECT = "proj_mock"
_MODEL = "vision-mock"
_SECRET_REF = "TEST_OPENAI_VISION_KEY"
_KEY = "sk-mock-credential"
_PAGE = SanitizedPage("image/png", b"non-image test bytes")
_DIGEST = "mock digest must not be sent"
_PRIVATE = "mock private response details"
_GOLDEN = (
    Path(__file__).resolve().parents[4] / "docs/fixtures/m1-a4-single-error/extraction.v1.json"
).read_text()


@pytest.fixture
def configured(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in {
        "KNOWDOM_VISION_PROVIDER": "openai",
        "KNOWDOM_OPENAI_VISION_ENDPOINT": _ENDPOINT,
        "KNOWDOM_OPENAI_VISION_PROJECT": _PROJECT,
        "KNOWDOM_OPENAI_VISION_MODEL": _MODEL,
        "KNOWDOM_OPENAI_VISION_SECRET_REF": _SECRET_REF,
        _SECRET_REF: _KEY,
    }.items():
        monkeypatch.setenv(name, value)


@pytest.fixture
def reviewed(configured: None, monkeypatch: pytest.MonkeyPatch) -> None:
    route = openai._Route(_ENDPOINT, _PROJECT, _MODEL, _SECRET_REF)
    monkeypatch.setitem(openai._REVIEWED_EU_ROUTES, route, "mock evidence")


@pytest.fixture(autouse=True)
def transport(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    https = MagicMock()
    monkeypatch.setattr(openai, "HTTPSConnection", https)
    response = _response(https)
    response.status = 200
    response.length = 0
    response.getheader.return_value = "identity"
    response.read.return_value = _completion(_GOLDEN)
    return https


def _response(transport: MagicMock) -> MagicMock:
    return cast(MagicMock, transport.return_value.getresponse.return_value.__enter__.return_value)


def _completion(
    content: str, *, finish: str = "stop", refusal: str | None = None, count: int = 1
) -> bytes:
    choice = {
        "index": 0,
        "finish_reason": finish,
        "message": {"role": "assistant", "content": content, "refusal": refusal},
    }
    return json.dumps({"object": "chat.completion", "choices": [choice] * count}).encode()


def _extract(page: SanitizedPage = _PAGE) -> VisionExtraction:
    provider = configured_model_provider(os.environ.get("KNOWDOM_VISION_PROVIDER"), os.environ)
    scope = ExtractionScope("DE-BB", "taxonomy/v0.1", {"A4": "Schriftlich addieren"})
    return provider.vision_extractor(page, received_sha256=_DIGEST, scope=scope)


def test_f027_eu_hostname_and_retention_setting_are_not_evidence(
    configured: None, transport: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KNOWDOM_OPENAI_ZERO_DATA_RETENTION", "true")
    monkeypatch.setenv("KNOWDOM_OPENAI_EU_VERIFIED", "true")
    with pytest.raises(ProviderUnavailable, match="reviewed EU processing route"):
        _extract()
    transport.assert_not_called()


@pytest.mark.parametrize(
    ("name", "replacement", "error"),
    [
        ("KNOWDOM_VISION_PROVIDER", None, ValueError),
        ("KNOWDOM_OPENAI_VISION_ENDPOINT", None, ProviderUnavailable),
        ("KNOWDOM_OPENAI_VISION_ENDPOINT", _ENDPOINT + "?redirect=yes", ProviderUnavailable),
        ("KNOWDOM_OPENAI_VISION_PROJECT", "proj_other", ProviderUnavailable),
        ("KNOWDOM_OPENAI_VISION_MODEL", "other-model", ProviderUnavailable),
        ("KNOWDOM_OPENAI_VISION_SECRET_REF", "OTHER_REF", ProviderUnavailable),
        (_SECRET_REF, None, ProviderUnavailable),
        (_SECRET_REF, "sk-injected\nheader", ProviderUnavailable),
    ],
)
def test_f027_disabled_or_mismatched_configuration_makes_zero_calls(
    reviewed: None, transport: MagicMock, monkeypatch: pytest.MonkeyPatch,
    name: str, replacement: str | None, error: type[Exception],
) -> None:
    if replacement is None:
        monkeypatch.delenv(name)
    else:
        monkeypatch.setenv(name, replacement)
    with pytest.raises(error) as failure:
        _extract()
    assert _KEY not in str(failure.value)
    assert replacement is None or replacement not in str(failure.value)
    transport.assert_not_called()


@pytest.mark.parametrize("page", [
    SanitizedPage("text/plain", b"not an image"),
    SanitizedPage("image/png", b""),
])
def test_f027_invalid_page_makes_zero_calls(
    reviewed: None, transport: MagicMock, page: SanitizedPage
) -> None:
    with pytest.raises(ProviderUnavailable, match="Unsupported sanitized worksheet image"):
        _extract(page)
    transport.assert_not_called()


def test_f027_openai_round_trips_the_pinned_extraction(
    reviewed: None, transport: MagicMock
) -> None:
    assert _extract().model_dump(mode="json") == json.loads(_GOLDEN)
    transport.assert_called_once_with("eu.api.openai.com", timeout=15)
    method, path, body, headers = transport.return_value.request.call_args.args
    assert (method, path) == ("POST", "/v1/chat/completions")
    assert headers["Authorization"] == f"Bearer {_KEY}"
    assert headers["OpenAI-Project"] == _PROJECT
    assert all(value.encode() not in body for value in (_KEY, _PROJECT, _DIGEST))
    payload = json.loads(body)
    assert payload["model"] == _MODEL
    assert payload["store"] is False
    assert payload["max_completion_tokens"] == 1024
    assert "service_tier" not in payload
    assert payload["response_format"]["json_schema"]["strict"] is True
    parts = payload["messages"][1]["content"]
    assert json.loads(parts[0]["text"])["taxonomy_version"] == "taxonomy/v0.1"
    assert parts[1]["image_url"]["url"] == "data:image/png;base64,bm9uLWltYWdlIHRlc3QgYnl0ZXM="
    transport.return_value.close.assert_called_once()


@pytest.mark.parametrize("raw", [
    _PRIVATE.encode(),
    b" " * (64 * 1024 + 1),
    _completion(" " * 4096 + _GOLDEN),
    _completion(_GOLDEN, finish="length"),
    _completion(_GOLDEN, refusal=_PRIVATE),
    _completion(_GOLDEN, count=2),
    _completion(_GOLDEN).replace(b'"chat.completion"', b'"chat.completion.chunk"'),
    _completion(_GOLDEN.replace('"A4"', '"Z999"')),
    _completion(_GOLDEN.replace('"complete"', '"unexpected"')),
])
def test_f027_malformed_responses_use_the_shared_repair_budget(
    reviewed: None, transport: MagicMock, raw: bytes
) -> None:
    response = _response(transport)
    response.read.return_value = raw
    with pytest.raises(MalformedExtraction) as failure:
        _extract()
    assert _PRIVATE not in str(failure.value)
    assert transport.call_count == MAX_ATTEMPTS
    assert all(call.args == (64 * 1024 + 1,) for call in response.read.call_args_list)
    requests = transport.return_value.request.call_args_list
    assert b"Recheck the extraction" not in requests[0].args[2]
    assert all(b"Recheck the extraction" in call.args[2] for call in requests[1:])


def test_f027_truncated_http_body_cannot_produce_a_draft(
    reviewed: None, transport: MagicMock
) -> None:
    _response(transport).length = 1
    with pytest.raises(MalformedExtraction):
        _extract()
    assert transport.call_count == MAX_ATTEMPTS


@pytest.mark.parametrize(("status", "attempts"), [(302, 1), (400, 1), (401, 1), (429, 3), (503, 3)])
def test_f027_http_errors_do_not_read_or_expose_error_bodies(
    reviewed: None, transport: MagicMock, status: int, attempts: int
) -> None:
    response = _response(transport)
    response.status = status
    response.read.return_value = _PRIVATE.encode()
    with pytest.raises(ProviderUnavailable) as failure:
        _extract()
    assert _PRIVATE not in str(failure.value)
    assert transport.call_count == attempts
    assert transport.return_value.close.call_count == attempts
    response.read.assert_not_called()


def test_f027_transport_errors_are_redacted_and_bounded(
    reviewed: None, transport: MagicMock
) -> None:
    transport.return_value.getresponse.side_effect = RemoteDisconnected(
        f"{_PRIVATE} {_KEY} {_PAGE.content!r}"
    )
    with pytest.raises(ProviderUnavailable) as failure:
        _extract()
    details = "".join(traceback.format_exception(failure.value))
    assert all(value not in details for value in (_KEY, _PRIVATE, repr(_PAGE.content)))
    assert transport.call_count == MAX_ATTEMPTS
    assert transport.return_value.close.call_count == MAX_ATTEMPTS
