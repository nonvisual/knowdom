import re
from collections.abc import Mapping
from dataclasses import dataclass
from http.client import HTTPSConnection

from pydantic import SecretStr

from app.services.llm.chat_completions import TIMEOUT_SECONDS, post_vision, vision_body
from app.services.llm.provider import (
    MAX_RESPONSE_BYTES,
    ExtractionScope,
    ProviderUnavailable,
    SanitizedPage,
)

_HOST = "eu.api.openai.com"
_PATH = "/v1/chat/completions"
CHAT_ENDPOINT = f"https://{_HOST}{_PATH}"


@dataclass(frozen=True)
class _Route:
    endpoint: str
    project: str
    model: str
    secret_ref: str


# Exact deployment routes mapped to independently reviewed evidence records.
_REVIEWED_EU_ROUTES: dict[_Route, str] = {}


class OpenAIVisionAdapter:
    def __init__(self, env: Mapping[str, str]) -> None:
        route = _Route(
            endpoint=env.get("KNOWDOM_OPENAI_VISION_ENDPOINT", ""),
            project=env.get("KNOWDOM_OPENAI_VISION_PROJECT", ""),
            model=env.get("KNOWDOM_OPENAI_VISION_MODEL", ""),
            secret_ref=env.get("KNOWDOM_OPENAI_VISION_SECRET_REF", ""),
        )
        if (
            route.endpoint != CHAT_ENDPOINT
            or not re.fullmatch(r"proj_[A-Za-z0-9_-]{1,128}", route.project)
            or not re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", route.model)
            or not re.fullmatch(r"[A-Z_][A-Z0-9_]{0,127}", route.secret_ref)
            or not _REVIEWED_EU_ROUTES.get(route)
        ):
            raise ProviderUnavailable("OpenAI vision requires a reviewed EU processing route.")

        key = env.get(route.secret_ref, "")
        if not re.fullmatch(r"sk-[A-Za-z0-9_-]{1,512}", key):
            raise ProviderUnavailable("OpenAI vision credentials are missing or invalid.")
        self._route = route
        self._key = SecretStr(key)

    def extract(
        self,
        page: SanitizedPage,
        *,
        received_sha256: str,
        scope: ExtractionScope,
        repair: bool,
    ) -> bytes:
        body = vision_body(page, scope, model=self._route.model, repair=repair)
        return self._send(body)

    def _send(self, body: bytes, *, max_content_bytes: int = MAX_RESPONSE_BYTES) -> bytes:
        return post_vision(
            HTTPSConnection(_HOST, timeout=TIMEOUT_SECONDS), _PATH, body, self._key,
            project=self._route.project, provider="OpenAI", max_content_bytes=max_content_bytes,
        )
