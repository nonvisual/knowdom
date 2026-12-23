"""OpenAI transport for a caller-supplied, pinned synthetic worksheet benchmark."""

from collections.abc import Callable, Mapping
from hashlib import sha256

from pydantic import ValidationError

from app.services.llm.chat_completions import ChatCompletionsSchema, vision_body
from app.services.llm.openai import OpenAIVisionAdapter
from app.services.llm.provider import (
    ExtractionScope,
    MalformedExtraction,
    SanitizedPage,
    UnsupportedFixture,
)
from app.services.llm.worksheet_reader import read_worksheet
from app.services.llm.worksheet_rows import Transcription

MAX_COMPLETION_TOKENS = 6144


class OpenAIWorksheetBenchmarkAdapter(OpenAIVisionAdapter):
    def __init__(
        self, env: Mapping[str, str], *, prompts: tuple[str, str],
        inputs: frozenset[tuple[str, str]], reserve_request: Callable[[], None],
    ) -> None:
        super().__init__(env)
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
                page, scope, model=self._route.model, repair=False, instructions=instructions,
                schema=Transcription, schema_generator=ChatCompletionsSchema,
                max_completion_tokens=MAX_COMPLETION_TOKENS, user_context=context,
            )
            self._reserve_request()
            return Transcription.model_validate_json(self._send(body, max_content_bytes=32 * 1024))

        try:
            rows = read_worksheet(transcribe, self._prompts, repair=repair)
            return rows.draft(scope).model_dump_json().encode()
        except ValidationError:
            raise MalformedExtraction("Invalid OpenAI worksheet transcription.") from None
