"""OpenAI transport for a caller-supplied, pinned synthetic worksheet benchmark."""

import json
import re
from collections.abc import Callable, Mapping
from hashlib import sha256
from http.client import HTTPSConnection

from pydantic import SecretStr, ValidationError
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
from app.services.llm.worksheet_reader import (
    ANCHORED_VISION_PROMPTS,
    BENCHMARK_SUFFIXES,
    read_worksheet,
)
from app.services.llm.worksheet_rows import Transcription

MAX_COMPLETION_TOKENS = 6144
MODEL = "gpt-4.1-mini-2025-04-14"
CHAT_ENDPOINT = "https://api.openai.com/v1/chat/completions"
TIMEOUT_SECONDS = 480


class TrialSchema(ChatCompletionsSchema):
    # Preserve the actual numeric, string and array constraints for Structured Outputs.
    class ValidationsMapping(ChatCompletionsSchema.ValidationsMapping):
        numeric = GenerateJsonSchema.ValidationsMapping.numeric
        string = GenerateJsonSchema.ValidationsMapping.string
        array = GenerateJsonSchema.ValidationsMapping.array


class OpenAIWorksheetBenchmarkAdapter:
    def __init__(
        self, env: Mapping[str, str], *, prompts: tuple[str, str],
        inputs: frozenset[tuple[str, str]], reserve_request: Callable[[], None],
    ) -> None:
        self._project = env.get("KNOWDOM_OPENAI_VISION_PROJECT", "")
        key = env.get("OPENAI_API_KEY", "")
        initial, reread = ANCHORED_VISION_PROMPTS
        if (
            env.get("KNOWDOM_SYNTHETIC_OPENAI_ENDPOINT") != CHAT_ENDPOINT
            or env.get("KNOWDOM_OPENAI_VISION_MODEL") != MODEL
            or env.get("KNOWDOM_OPENAI_VISION_SECRET_REF") != "OPENAI_API_KEY"
            or not re.fullmatch(r"proj_[A-Za-z0-9_-]{1,128}", self._project)
            or not re.fullmatch(r"sk-[A-Za-z0-9_-]{1,512}", key)
            or prompts not in {(initial + suffix, reread) for suffix in ("", *BENCHMARK_SUFFIXES.values())}
        ):
            raise ProviderUnavailable("Invalid synthetic OpenAI trial settings.")
        self._key = SecretStr(key)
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
                page, scope, model=MODEL, repair=False, instructions=instructions,
                schema=Transcription, schema_generator=TrialSchema,
                max_completion_tokens=MAX_COMPLETION_TOKENS, user_context=context,
            )
            payload = json.loads(body)
            payload.update(temperature=0, service_tier="default")
            text_size = len(json.dumps(payload["response_format"])) + len(instructions.encode()) + len(context.encode())
            if text_size > 32000:
                raise ProviderUnavailable("Trial text exceeds budgeted size.")
            self._reserve_request()
            try:
                raw = post_vision(
                    HTTPSConnection("api.openai.com", timeout=TIMEOUT_SECONDS), "/v1/chat/completions",
                    json.dumps(payload).encode("ascii"), self._key, project=self._project,
                    provider="OpenAI", diagnose=True, max_content_bytes=32 * 1024, usage=self.usage,
                )
            except ProviderUnavailable as exc:
                print(str(exc), flush=True)
                raise
            return Transcription.model_validate_json(raw)

        try:
            rows = read_worksheet(transcribe, self._prompts, repair=repair)
            return rows.draft(scope).model_dump_json().encode()
        except ValidationError as exc:
            print("Validation codes:", [d["type"] for d in exc.errors(include_input=False)][:4], flush=True)
            raise MalformedExtraction("Invalid OpenAI worksheet transcription.") from None
