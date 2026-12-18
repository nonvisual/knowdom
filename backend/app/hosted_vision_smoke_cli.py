from collections.abc import Mapping
from hashlib import sha256
from pathlib import Path

from app.services.llm.hosted_vision_smoke import HostedSmokeVisionAdapter, smoke_scope
from app.services.llm.provider import (
    MAX_RESPONSE_BYTES,
    MalformedExtraction,
    ModelProvider,
    ProviderUnavailable,
    SanitizedPage,
    TransientProviderError,
)
from app.services.llm.schemas import SmokeVisionExtraction

_FIXTURE = Path(__file__).resolve().parents[2] / "docs/fixtures/m1-a4-single-error"
_MAX_FIXTURE_BYTES = 64 * 1024


def smoke_hosted_vision(env: Mapping[str, str]) -> None:
    provider = ModelProvider(HostedSmokeVisionAdapter(env))
    try:
        with (_FIXTURE / "worksheet.png").open("rb") as image:
            content = image.read(_MAX_FIXTURE_BYTES + 1)
        with (_FIXTURE / "extraction.v1.json").open("rb") as reference:
            raw = reference.read(MAX_RESPONSE_BYTES + 1)
        if len(content) > _MAX_FIXTURE_BYTES or len(raw) > MAX_RESPONSE_BYTES:
            raise ValueError
        expected = SmokeVisionExtraction.model_validate_json(raw)
    except (OSError, ValueError):
        raise ProviderUnavailable("Hosted vision smoke could not load its checked-in fixture.") from None
    try:
        result = provider.extract_once(
            SanitizedPage("image/png", content), received_sha256=sha256(content).hexdigest(),
            scope=smoke_scope(), repair=False, extraction_model=SmokeVisionExtraction, diagnose=True,
        )
    except TransientProviderError:
        raise ProviderUnavailable("Vision provider is unavailable.") from None
    if result != expected:
        raise MalformedExtraction("Hosted vision smoke did not match the synthetic reference.")
