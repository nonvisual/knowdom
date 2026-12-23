"""Structured Chat Completions transport for pinned synthetic pages only."""

import json
import re
from collections.abc import Callable, Mapping
from hashlib import sha256
from http.client import HTTPSConnection
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError
from pydantic.json_schema import GenerateJsonSchema

from app.services.llm.chat_completions import (
    ChatCompletionsSchema,
    post_vision,
    vision_body,
)
from app.services.llm.provider import (
    ExtractionScope,
    MalformedExtraction,
    ProviderUnavailable,
    SanitizedPage,
    UnsupportedFixture,
)
from app.services.llm.worksheet_reader import read_worksheet
from app.services.llm.worksheet_rows import Transcription

CHAT_ENDPOINT = "https://api.openai.com/v1/chat/completions"
TIMEOUT_SECONDS = 480


class ChatProfile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    provider: Literal["openai"]
    model: Annotated[str, Field(pattern=r"^[A-Za-z0-9._:-]{1,128}$")]
    max_completion_tokens: Annotated[int, Field(ge=1, le=32768)]
    temperature: Annotated[int, Field(ge=0, le=2)] | None = None
    request_cents: Annotated[int, Field(ge=1, le=2000)]

    def options(self) -> dict[str, int | str]:
        return {"service_tier": "default", "max_completion_tokens": self.max_completion_tokens,
                **({} if self.temperature is None else {"temperature": self.temperature})}


class TranscriptionSchema(ChatCompletionsSchema):
    # Preserve the actual numeric, string and array constraints for Structured Outputs.
    class ValidationsMapping(ChatCompletionsSchema.ValidationsMapping):
        numeric = GenerateJsonSchema.ValidationsMapping.numeric
        string = GenerateJsonSchema.ValidationsMapping.string
        array = GenerateJsonSchema.ValidationsMapping.array


class OpenAITranscriptionAdapter:
    def __init__(
        self, env: Mapping[str, str], *, profile: ChatProfile, prompts: tuple[str, str],
        inputs: frozenset[tuple[str, str]], reserve_request: Callable[[], None],
    ) -> None:
        self._project = env.get("KNOWDOM_OPENAI_VISION_PROJECT", "")
        key = env.get("OPENAI_API_KEY", "")
        if (
            env.get("KNOWDOM_SYNTHETIC_OPENAI_ENDPOINT") != CHAT_ENDPOINT
            or env.get("KNOWDOM_OPENAI_VISION_SECRET_REF") != "OPENAI_API_KEY"
            or not re.fullmatch(r"proj_[A-Za-z0-9_-]{1,128}", self._project)
            or not re.fullmatch(r"sk-[A-Za-z0-9_-]{1,512}", key)
        ):
            raise ProviderUnavailable("Invalid synthetic OpenAI trial settings.")
        self._key = SecretStr(key)
        self.profile = profile
        self.usage: list[dict[str, int]] = []
        self._prompts = prompts
        self._inputs = inputs
        self._reserve_request = reserve_request

    def extract(
        self, page: SanitizedPage, *, received_sha256: str, scope: ExtractionScope, repair: bool,
    ) -> bytes:
        if page.media_type != "image/png" or (received_sha256, sha256(page.content).hexdigest()) not in self._inputs:
            raise UnsupportedFixture("OpenAI benchmarking requires a pinned synthetic worksheet image.")

        def transcribe(instructions: str, context: str) -> Transcription:
            body = vision_body(
                page, scope, model=self.profile.model, repair=False, instructions=instructions,
                schema=Transcription, schema_generator=TranscriptionSchema,
                max_completion_tokens=self.profile.max_completion_tokens, user_context=context,
            )
            payload = json.loads(body)
            payload.update(self.profile.options())
            text_size = len(json.dumps(payload["response_format"])) + len(instructions.encode()) + len(context.encode())
            if text_size > 32000:
                raise ProviderUnavailable("Trial text exceeds budgeted size.")
            self._reserve_request()
            raw = post_vision(
                HTTPSConnection("api.openai.com", timeout=TIMEOUT_SECONDS), "/v1/chat/completions",
                json.dumps(payload).encode("ascii"), self._key, project=self._project,
                provider="OpenAI", diagnose=True, max_content_bytes=32 * 1024, usage=self.usage,
            )
            return Transcription.model_validate_json(raw)

        try:
            rows = read_worksheet(transcribe, self._prompts, repair=repair)
            return rows.draft(scope).model_dump_json().encode()
        except ValidationError as exc:
            print("Validation codes:", [d["type"] for d in exc.errors(include_input=False)][:4], flush=True)
            raise MalformedExtraction("Invalid OpenAI worksheet transcription.") from None
