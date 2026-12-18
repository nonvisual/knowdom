import json
import logging
import os
import sys
from base64 import b64decode
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from threading import Barrier
from typing import cast
from unittest.mock import MagicMock

import pytest
from PIL import Image, PngImagePlugin

from app import hosted_vision_smoke_cli
from app.cli import main
from app.services.extraction import synthetic_worker_provider
from app.services.llm import hosted_vision_smoke, ollama, openai, smoke_spend
from app.services.llm.configuration import configured_model_provider
from app.services.llm.provider import (
    ExtractionScope,
    ProviderUnavailable,
    SanitizedPage,
)
from app.services.llm.schemas import SmokeVisionExtraction
from app.services.llm.synthetic_fixture import RECEIVED_SHA256, matches_fixture_pixels

_COMMAND = "smoke-hosted-vision"
_FIXTURE = Path(__file__).resolve().parents[2] / "docs/fixtures/m1-a4-single-error"
_PAGE = (_FIXTURE / "worksheet.png").read_bytes()
_GOLDEN = (_FIXTURE / "extraction.v1.json").read_text()
_ENDPOINT = "https://first.example/v1/chat/completions"
_MODEL = "mock-provider/first-vision"
_REF = "TEST_FIRST_KEY"
_KEY = "synthetic.first-key"
_NEXT_ENDPOINT = "https://second.example/dedicated/v1/chat/completions"
_NEXT_MODEL = "mock-provider/next-vision"
_NEXT_REF = "TEST_NEXT_KEY"
_NEXT_KEY = "synthetic.next-key"
_PRIVATE = "private upstream detail"
_VAR_ENDPOINT = "KNOWDOM_SMOKE_VISION_ENDPOINT"
_VAR_MODEL = "KNOWDOM_SMOKE_VISION_MODEL"
_VAR_REF = "KNOWDOM_SMOKE_VISION_SECRET_REF"
_ENV = {_VAR_ENDPOINT: _ENDPOINT, _VAR_MODEL: _MODEL, _VAR_REF: _REF, _REF: _KEY}


@pytest.fixture
def configured(monkeypatch: pytest.MonkeyPatch) -> None:
    for key, value in _ENV.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(sys, "argv", ["knowdom", _COMMAND])


@pytest.fixture
def reviewed(configured: None, monkeypatch: pytest.MonkeyPatch) -> None:
    for endpoint, model, ref in [(_ENDPOINT, _MODEL, _REF), (_NEXT_ENDPOINT, _NEXT_MODEL, _NEXT_REF)]:
        route = hosted_vision_smoke._Route(endpoint, model, ref, RECEIVED_SHA256)
        monkeypatch.setitem(hosted_vision_smoke._REVIEWED_SMOKE_ROUTES, route, "mock approval")
        policy = hosted_vision_smoke._SpendPolicy(ref, 50, 46, "mock billing evidence")
        monkeypatch.setitem(hosted_vision_smoke._SPEND_POLICIES, route, policy)


@pytest.fixture(autouse=True)
def isolate_spend_state(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.setattr(smoke_spend, "_home_directory", lambda: tmp_path)
    return tmp_path / smoke_spend._STATE_DIR


def _completion(content: str = _GOLDEN, *, refusal: str | None = None, finish_reason: str = "stop") -> bytes:
    return json.dumps({
        "object": "chat.completion",
        "choices": [{
            "index": 0, "finish_reason": finish_reason,
            "message": {"role": "assistant", "content": content, "refusal": refusal},
        }],
    }).encode()


def _response(transport: MagicMock) -> MagicMock:
    return cast(MagicMock, transport.return_value.getresponse.return_value.__enter__.return_value)


@pytest.fixture(autouse=True)
def transport(monkeypatch: pytest.MonkeyPatch) -> Iterator[MagicMock]:
    https, local, eu = MagicMock(), MagicMock(), MagicMock()
    monkeypatch.setattr(hosted_vision_smoke, "HTTPSConnection", https)
    monkeypatch.setattr(ollama, "HTTPConnection", local)
    monkeypatch.setattr(openai, "HTTPSConnection", eu)
    response = _response(https)
    response.status = 200
    response.length = 0
    response.getheader.return_value = "identity"
    response.read.return_value = _completion()
    yield https
    local.assert_not_called()
    eu.assert_not_called()


@pytest.mark.parametrize("stale_approval", [False, True])
def test_f027_smoke_requires_recorded_authorization_for_the_exact_fixture(
    configured: None, transport: MagicMock, monkeypatch: pytest.MonkeyPatch, stale_approval: bool,
) -> None:
    if stale_approval:
        route = hosted_vision_smoke._Route(_ENDPOINT, _MODEL, _REF, "0" * 64)
        monkeypatch.setitem(hosted_vision_smoke._REVIEWED_SMOKE_ROUTES, route, "superseded mock approval")
    assert main() == 1
    transport.assert_not_called()


@pytest.mark.parametrize(("setting", "value"), [
    (_VAR_ENDPOINT, None),
    (_VAR_ENDPOINT, "https://different.example/v1/chat/completions"),
    (_VAR_MODEL, None),
    (_VAR_MODEL, _NEXT_MODEL),
    (_VAR_REF, None),
    (_VAR_REF, _NEXT_REF),
    (_REF, None),
    (_REF, "key\nheader"),
])
def test_f027_smoke_rejects_missing_or_mismatched_configuration_without_transport(
    reviewed: None, transport: MagicMock, monkeypatch: pytest.MonkeyPatch,
    setting: str, value: str | None,
) -> None:
    monkeypatch.setenv(_NEXT_REF, _NEXT_KEY)
    if value is None:
        monkeypatch.delenv(setting)
    else:
        monkeypatch.setenv(setting, value)
    assert main() == 1
    transport.assert_not_called()


@pytest.mark.parametrize("endpoint", [
    _ENDPOINT.replace("https:", "http:"),
    _ENDPOINT.replace("first.example", "credential@first.example"),
    _ENDPOINT.replace("first.example", "first.example:444"),
    _ENDPOINT.replace("first.example", "127.0.0.1"),
    _ENDPOINT.replace("/v1/", "/../"),
    _ENDPOINT + "?redirect=yes",
    _ENDPOINT + "#fragment",
    _ENDPOINT + "\n",
])
def test_f027_smoke_rejects_invalid_endpoint_syntax_even_with_an_exact_entry(
    reviewed: None, transport: MagicMock, monkeypatch: pytest.MonkeyPatch, endpoint: str,
) -> None:
    route = hosted_vision_smoke._Route(endpoint, _MODEL, _REF, RECEIVED_SHA256)
    monkeypatch.setitem(hosted_vision_smoke._REVIEWED_SMOKE_ROUTES, route, "mock approval")
    monkeypatch.setenv(_VAR_ENDPOINT, endpoint)
    assert main() == 1
    transport.assert_not_called()


def test_f027_smoke_proves_the_image_and_schema_contract_and_config_only_cutover(
    reviewed: None, transport: MagicMock, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main() == 0
    for setting, value in {_VAR_ENDPOINT: _NEXT_ENDPOINT, _VAR_MODEL: _NEXT_MODEL,
                           _VAR_REF: _NEXT_REF, _NEXT_REF: _NEXT_KEY}.items():
        monkeypatch.setenv(setting, value)
    monkeypatch.delenv(_REF)
    assert main() == 0
    assert [call.args for call in transport.call_args_list] == [("first.example",), ("second.example",)]
    assert all(call.kwargs == {"timeout": 15} for call in transport.call_args_list)
    requests = transport.return_value.request.call_args_list
    for call, path, model, key in zip(
        requests, ["/v1/chat/completions", "/dedicated/v1/chat/completions"],
        [_MODEL, _NEXT_MODEL], [_KEY, _NEXT_KEY], strict=True,
    ):
        method, sent_path, body, headers = call.args
        assert (method, sent_path) == ("POST", path)
        assert headers == {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        payload = json.loads(body)
        assert payload["model"] == model
        assert payload["store"] is False
        assert payload["n"] == 1
        assert "service_tier" not in payload
        schema = SmokeVisionExtraction.model_json_schema()
        assert payload["response_format"] == {
            "type": "json_schema",
            "json_schema": {
                "name": "vision_extraction_v1", "strict": True,
                "schema": schema,
            },
        }
        assert schema["properties"]["schema_version"]["const"] == "vision-extraction.v1"
        assert schema["properties"]["items"]["maxItems"] == 1
        assert schema["properties"]["items"]["items"] == {"$ref": "#/$defs/SmokeAddition"}
        assert json.loads(payload["messages"][0]["content"].split("\nJSON Schema: ", 1)[1]) == schema
        assert '"observed_answer":"65"' not in payload["messages"][0]["content"]
        parts = payload["messages"][1]["content"]
        assert json.loads(parts[0]["text"]) == {
            "curriculum_id": "DE-BB", "taxonomy_version": "taxonomy/v0.1",
            "topics": {"A4": "Schriftlich addieren"},
        }
        media, encoded = parts[1]["image_url"]["url"].split(",", 1)
        assert media == "data:image/png;base64"
        assert b64decode(encoded, validate=True) == _PAGE
        assert all(value.encode() not in body for value in (key, RECEIVED_SHA256))
    output = capsys.readouterr()
    assert output.out.splitlines() == ["Hosted vision smoke matched the pinned synthetic reference."] * 2
    assert output.err == ""


def test_f027_smoke_success_reserves_before_transport_and_blocks_a_second_invocation(
    reviewed: None, transport: MagicMock, isolate_spend_state: Path,
) -> None:
    def connect(host: str, *, timeout: int) -> MagicMock:
        assert (isolate_spend_state / _REF).is_file()
        return cast(MagicMock, transport.return_value)

    transport.side_effect = connect
    assert main() == 0
    assert main() == 1
    transport.assert_called_once()


def test_f027_concurrent_smoke_invocations_only_dispatch_once(reviewed: None, transport: MagicMock) -> None:
    start = Barrier(2, timeout=5)

    def run() -> int:
        start.wait()
        return main()

    with ThreadPoolExecutor(max_workers=2) as pool:
        attempts = [pool.submit(run) for _ in range(2)]
        assert sorted(attempt.result() for attempt in attempts) == [0, 1]
    transport.assert_called_once()


@pytest.mark.parametrize("project_reviewed", [False, True])
def test_f027_public_nebius_remains_inactive_without_project_and_price_evidence(
    transport: MagicMock, monkeypatch: pytest.MonkeyPatch, isolate_spend_state: Path, project_reviewed: bool,
) -> None:
    route = hosted_vision_smoke._NEBIUS_ROUTE
    policy = hosted_vision_smoke._SPEND_POLICIES[route]
    assert (policy.cap_cents, policy.attempt_cents) == (50, 16)
    error = "exact reviewed route"
    if project_reviewed:
        monkeypatch.setitem(hosted_vision_smoke._REVIEWED_SMOKE_ROUTES, route, "mock project review")
        error = "verified price bound"
    with pytest.raises(ProviderUnavailable, match=error):
        hosted_vision_smoke.HostedSmokeVisionAdapter({
            _VAR_ENDPOINT: route.endpoint, _VAR_MODEL: route.model, _VAR_REF: route.secret_ref,
            route.secret_ref: _KEY,
        })
    transport.assert_not_called()
    assert not isolate_spend_state.exists()


def test_f027_nebius_wire_pins_standard_pricing_and_one_completion(
    transport: MagicMock, monkeypatch: pytest.MonkeyPatch,
) -> None:
    route = hosted_vision_smoke._NEBIUS_ROUTE
    policies = hosted_vision_smoke._SPEND_POLICIES
    monkeypatch.setitem(hosted_vision_smoke._REVIEWED_SMOKE_ROUTES, route, "mock project review")
    monkeypatch.setitem(policies, route, replace(policies[route], billing_evidence="mock billing evidence"))
    env = {_VAR_ENDPOINT: route.endpoint, _VAR_MODEL: route.model, _VAR_REF: route.secret_ref, route.secret_ref: _KEY}
    hosted_vision_smoke_cli.smoke_hosted_vision(env)
    with pytest.raises(ProviderUnavailable, match="already reserved"):
        hosted_vision_smoke_cli.smoke_hosted_vision(env)
    transport.assert_called_once_with("api.tokenfactory.nebius.com", timeout=15)
    method, path, body, headers = transport.return_value.request.call_args.args
    assert (method, path) == ("POST", "/v1/chat/completions")
    assert headers["Authorization"] == f"Bearer {_KEY}"
    payload = json.loads(body)
    assert payload["model"] == "zai-org/GLM-5.3-Flash"
    assert payload["service_tier"] == "default"
    assert payload["max_completion_tokens"] == 1024
    assert payload["store"] is False
    assert payload["n"] == 1
    assert "reasoning_effort" not in payload


def test_f027_smoke_rejects_price_over_approved_cap(
    reviewed: None, transport: MagicMock, monkeypatch: pytest.MonkeyPatch, isolate_spend_state: Path,
) -> None:
    route = hosted_vision_smoke._Route(_ENDPOINT, _MODEL, _REF, RECEIVED_SHA256)
    policies = hosted_vision_smoke._SPEND_POLICIES
    monkeypatch.setitem(policies, route, replace(policies[route], attempt_cents=51))
    assert main() == 1
    transport.assert_not_called()
    assert not isolate_spend_state.exists()


def test_f027_smoke_cannot_dispatch_if_reservation_cannot_persist(
    reviewed: None, transport: MagicMock, monkeypatch: pytest.MonkeyPatch, isolate_spend_state: Path,
) -> None:
    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", MagicMock(side_effect=OSError(_PRIVATE)))
        assert main() == 1
    assert (isolate_spend_state / _REF).is_file()
    assert main() == 1
    transport.assert_not_called()


def test_f027_smoke_rejects_metadata_only_fixture_change_and_supplied_original_digest(
    reviewed: None, transport: MagicMock, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    changed = BytesIO()
    metadata = PngImagePlugin.PngInfo()
    metadata.add_text("comment", "synthetic metadata that must not leave the checkout")
    with Image.open(BytesIO(_PAGE)) as source:
        source.save(changed, format="PNG", pnginfo=metadata)
    page = SanitizedPage("image/png", changed.getvalue())
    assert sha256(_PAGE).hexdigest() == RECEIVED_SHA256
    assert sha256(page.content).hexdigest() != RECEIVED_SHA256
    assert matches_fixture_pixels(page)
    (tmp_path / "worksheet.png").write_bytes(page.content)
    (tmp_path / "extraction.v1.json").write_text(_GOLDEN)
    monkeypatch.setattr(hosted_vision_smoke_cli, "_FIXTURE", tmp_path)
    assert main() == 1
    with pytest.raises(ProviderUnavailable, match="pinned fixture and scope"):
        hosted_vision_smoke.HostedSmokeVisionAdapter(_ENV).extract(
            page, received_sha256=RECEIVED_SHA256, scope=hosted_vision_smoke.smoke_scope(), repair=False,
        )
    transport.assert_not_called()


def test_f027_smoke_rejects_nonfixture_scope_before_transport(reviewed: None, transport: MagicMock) -> None:
    with pytest.raises(ProviderUnavailable, match="pinned fixture and scope"):
        hosted_vision_smoke.HostedSmokeVisionAdapter(_ENV).extract(
            SanitizedPage("image/png", _PAGE), received_sha256=RECEIVED_SHA256,
            scope=ExtractionScope("DE-BB", "taxonomy/v0.1", {"A4": _PRIVATE}), repair=False,
        )
    transport.assert_not_called()


def test_f027_smoke_refuses_extra_inputs_without_echoing_them(
    reviewed: None, transport: MagicMock, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(sys, "argv", ["knowdom", _COMMAND, "--image", _PRIVATE])
    with pytest.raises(SystemExit) as failure:
        main()
    assert failure.value.code == 2
    assert _PRIVATE not in capsys.readouterr().err
    transport.assert_not_called()


@pytest.mark.parametrize("worker_setting", ["hosted-smoke", "nebius", "openai"])
def test_f027_worker_cannot_select_reviewed_smoke_route(
    reviewed: None, transport: MagicMock, monkeypatch: pytest.MonkeyPatch, worker_setting: str,
) -> None:
    monkeypatch.setenv("KNOWDOM_VISION_PROVIDER", worker_setting)
    assert synthetic_worker_provider() is None
    transport.assert_not_called()


def test_f027_smoke_route_is_not_in_application_provider_factory(reviewed: None, transport: MagicMock) -> None:
    with pytest.raises(ValueError):
        configured_model_provider("hosted-smoke", _ENV)
    transport.assert_not_called()


@pytest.mark.parametrize(("raw", "diagnostic"), [
    (_PRIVATE.encode(), "Hosted vision response rejected: invalid Chat Completions envelope."),
    (_completion(refusal=_PRIVATE), "Hosted vision response rejected: model refused the request."),
    (_completion(_PRIVATE, finish_reason="length"), "Hosted vision response rejected: completion reached its token limit."),
    (_completion(finish_reason=_PRIVATE), "Hosted vision response rejected: invalid Chat Completions envelope."),
    (_completion(_GOLDEN.replace('"A4"', '"Z999"')), "Vision provider returned an invalid extraction."),
    (_completion(_GOLDEN.replace("vision-extraction.v1", _PRIVATE)),
     "Hosted vision worksheet schema rejected: schema_version: literal_error."),
    (_completion(_GOLDEN.replace('"observed_answer": "65"', f'"{_PRIVATE}": "{_PRIVATE}"')),
     "Hosted vision worksheet schema rejected: items[].observed_answer: missing; items[]: extra_forbidden."),
    (_completion(_GOLDEN.replace('[47, 28]', '[1, 28]')),
     "Hosted vision worksheet schema rejected: worksheet: value_error."),
])
def test_f027_smoke_malformed_or_refused_response_spends_once_and_is_redacted(
    reviewed: None, transport: MagicMock, capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture, raw: bytes, diagnostic: str,
) -> None:
    caplog.set_level(logging.DEBUG)
    _response(transport).read.return_value = raw
    assert main() == 1
    transport.assert_called_once()
    output = capsys.readouterr()
    assert output.out == ""
    assert output.err == f"knowdom smoke-hosted-vision: {diagnostic}\n"
    assert caplog.text == ""
    assert main() == 1
    transport.assert_called_once()


@pytest.mark.parametrize("operation", ["getresponse", "close"])
def test_f027_smoke_transport_failures_spend_once_without_leaking_details(
    reviewed: None, transport: MagicMock, capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture,
    operation: str,
) -> None:
    caplog.set_level(logging.DEBUG)
    getattr(transport.return_value, operation).side_effect = TimeoutError(f"{_KEY} {_PRIVATE}")
    assert main() == 1
    transport.assert_called_once_with("first.example", timeout=15)
    transport.return_value.close.assert_called_once()
    output = capsys.readouterr()
    assert output.out == ""
    assert output.err == "knowdom smoke-hosted-vision: Vision provider is unavailable.\n"
    assert caplog.text == ""
    assert main() == 1
    transport.assert_called_once()


@pytest.mark.parametrize("status", [302, 307, 401, 429, 503])
def test_f027_smoke_does_not_follow_redirects_or_fall_back(
    reviewed: None, transport: MagicMock, status: int,
) -> None:
    response = _response(transport)
    response.status = status
    response.getheader.return_value = _NEXT_ENDPOINT
    assert main() == 1
    transport.assert_called_once_with("first.example", timeout=15)
    response.getheader.assert_not_called()
    response.read.assert_not_called()


def test_f027_smoke_does_not_report_success_for_a_schema_valid_wrong_answer(
    reviewed: None, transport: MagicMock, capsys: pytest.CaptureFixture[str],
) -> None:
    _response(transport).read.return_value = _completion(_GOLDEN.replace('"65"', '"75"'))
    assert main() == 1
    transport.assert_called_once()
    assert capsys.readouterr().err == (
        "knowdom smoke-hosted-vision: Hosted vision smoke did not match the synthetic reference.\n"
    )
