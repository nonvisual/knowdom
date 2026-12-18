import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from hashlib import sha256
from http.client import HTTPSConnection

from pydantic import SecretStr, ValidationError

from app.services.llm.chat_completions import (
    ADDITION_INSTRUCTIONS,
    TIMEOUT_SECONDS,
    VISION_MAX_COMPLETION_TOKENS,
    post_vision,
    vision_body,
)
from app.services.llm.provider import (
    ExtractionScope,
    MalformedExtraction,
    ProviderUnavailable,
    SanitizedPage,
    TransientProviderError,
)
from app.services.llm.schemas import ExtractedItem, SmokeVisionExtraction
from app.services.llm.smoke_spend import reserve_once
from app.services.llm.synthetic_fixture import RECEIVED_SHA256

_INSTRUCTIONS = (
    ADDITION_INSTRUCTIONS
    + " Return only one JSON object matching the schema below. Copy curriculum_id and "
    "taxonomy_version from the supplied scope. Store the written answer as a string, "
    "and use null for an unavailable answer. Use an empty issues array for complete "
    "coverage and at least one issue for incomplete coverage.\nJSON Schema: "
    + json.dumps(SmokeVisionExtraction.model_json_schema(), separators=(",", ":"))
)
_DNS_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_ENDPOINT = re.compile(
    rf"https://(?P<host>(?:{_DNS_LABEL}\.)+[a-z](?:[a-z0-9-]{{0,61}}[a-z0-9])?)"
    r"(?P<path>(?:/[A-Za-z0-9][A-Za-z0-9._-]*)*/chat/completions)"
)


@dataclass(frozen=True)
class _Route:
    endpoint: str
    model: str
    secret_ref: str
    fixture_sha256: str


@dataclass(frozen=True)
class _SpendPolicy:
    marker: str
    cap_cents: int
    attempt_cents: int
    billing_evidence: str = ""


_NEBIUS_ROUTE = _Route(
    "https://api.tokenfactory.nebius.com/v1/chat/completions",
    "zai-org/GLM-5.3-Flash",
    "NEBIUS_API_KEY",
    RECEIVED_SHA256,
)
_TOKENS_PER_MILLION = 1_000_000
_NEBIUS_PUBLIC_RATE_ESTIMATE_CENTS = (
    1_048_576 * 15 + VISION_MAX_COMPLETION_TOKENS * 50 + _TOKENS_PER_MILLION - 1
) // _TOKENS_PER_MILLION
_SPEND_POLICIES = {
    _NEBIUS_ROUTE: _SpendPolicy("dec-i173-nebius-once", 50, _NEBIUS_PUBLIC_RATE_ESTIMATE_CENTS),
}

# Exact smoke routes mapped to recorded approvals; never consumed by application traffic.
_REVIEWED_SMOKE_ROUTES: dict[_Route, str] = {}


def smoke_scope() -> ExtractionScope:
    return ExtractionScope("DE-BB", "taxonomy/v0.1", {"A4": "Schriftlich addieren"})


class HostedSmokeVisionAdapter:
    def __init__(self, env: Mapping[str, str]) -> None:
        route = _Route(
            env.get("KNOWDOM_SMOKE_VISION_ENDPOINT", ""),
            env.get("KNOWDOM_SMOKE_VISION_MODEL", ""),
            env.get("KNOWDOM_SMOKE_VISION_SECRET_REF", ""),
            RECEIVED_SHA256,
        )
        endpoint = _ENDPOINT.fullmatch(route.endpoint) if len(route.endpoint) <= 512 else None
        if (
            endpoint is None
            or len(endpoint["host"]) > 253
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}", route.model)
            or not re.fullmatch(r"[A-Z_][A-Z0-9_]{0,127}", route.secret_ref)
            or not _REVIEWED_SMOKE_ROUTES.get(route)
        ):
            raise ProviderUnavailable("Hosted vision smoke requires an exact reviewed route.")

        spend = _SPEND_POLICIES.get(route)
        if spend is None or not spend.billing_evidence or not 0 < spend.attempt_cents <= spend.cap_cents:
            raise ProviderUnavailable("Hosted vision smoke requires a verified price bound within its spend cap.")

        key = env.get(route.secret_ref, "")
        if len(key) > 1024 or not re.fullmatch(r"[A-Za-z0-9._~+/-]+=*", key):
            raise ProviderUnavailable("Hosted vision smoke credentials are missing or invalid.")

        self._route = route
        self._host = endpoint["host"]
        self._path = endpoint["path"]
        self._key = SecretStr(key)
        self._spend = spend

    def extract(
        self,
        page: SanitizedPage,
        *,
        received_sha256: str,
        scope: ExtractionScope,
        repair: bool,
    ) -> bytes:
        fixed_scope = smoke_scope()
        if (
            page.media_type != "image/png"
            or received_sha256 != self._route.fixture_sha256
            or sha256(page.content).hexdigest() != self._route.fixture_sha256
            or scope != fixed_scope
        ):
            raise ProviderUnavailable("Hosted vision smoke requires the pinned fixture and scope.")
        body = vision_body(
            page, fixed_scope, model=self._route.model, repair=repair,
            service_tier="default" if self._route == _NEBIUS_ROUTE else None,
            instructions=_INSTRUCTIONS, schema=SmokeVisionExtraction,
        )
        reserve_once(self._spend.marker)
        try:
            connection = HTTPSConnection(self._host, timeout=TIMEOUT_SECONDS)
            raw = post_vision(connection, self._path, body, self._key, provider="Hosted", diagnose=True)
        except OSError:
            raise TransientProviderError("Hosted vision transport failed.") from None
        try:
            SmokeVisionExtraction.model_validate_json(raw)
        except ValidationError as error:
            diagnostic = _schema_diagnostic(error)
            raise MalformedExtraction(f"Hosted vision worksheet schema rejected: {diagnostic}.") from None
        return raw


def _schema_diagnostic(error: ValidationError) -> str:
    failures: set[str] = set()
    for detail in error.errors(include_input=False, include_context=False, include_url=False):
        location = detail["loc"]
        code = detail["type"]
        if code == "extra_forbidden":
            location = location[:-1]
        match location:
            case ("items", int(), field, *_) if field in ExtractedItem.model_fields:
                path = f"items[].{field}"
            case ("items", int(), *_):
                path = "items[]"
            case (field, *_) if field in SmokeVisionExtraction.model_fields:
                path = field
            case _:
                path = "worksheet"
        failures.add(f"{path}: {code}")
    return "; ".join(sorted(failures))
