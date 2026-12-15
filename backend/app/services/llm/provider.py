from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

from pydantic import ValidationError

from app.services.llm.schemas import VisionExtraction

MAX_ATTEMPTS = 3
MAX_RESPONSE_BYTES = 4096


@dataclass(frozen=True)
class SanitizedPage:
    media_type: str
    content: bytes


@dataclass(frozen=True)
class ExtractionScope:
    curriculum_id: str
    taxonomy_version: str
    topics: Mapping[str, str]


class ExtractionError(RuntimeError):
    """A terminal extraction failure with a message safe to surface."""


class UnsupportedFixture(ExtractionError):
    pass


class MalformedExtraction(ExtractionError):
    pass


class ProviderUnavailable(ExtractionError):
    pass


class TransientProviderError(RuntimeError):
    """An adapter failure eligible for retry."""


class VisionAdapter(Protocol):
    def extract(
        self,
        page: SanitizedPage,
        *,
        received_sha256: str,
        scope: ExtractionScope,
        repair: bool,
    ) -> bytes: ...


class ModelProvider:
    def __init__(self, adapter: VisionAdapter) -> None:
        self._adapter = adapter

    def vision_extractor(
        self, page: SanitizedPage, *, received_sha256: str, scope: ExtractionScope
    ) -> VisionExtraction:
        repair = False
        for _ in range(MAX_ATTEMPTS):
            try:
                return self.extract_once(
                    page, received_sha256=received_sha256, scope=scope, repair=repair,
                )
            except TransientProviderError:
                failure: ExtractionError = ProviderUnavailable("Vision provider is unavailable.")
            except MalformedExtraction as error:
                repair = True
                failure = error
        raise failure

    def extract_once(
        self, page: SanitizedPage, *, received_sha256: str, scope: ExtractionScope, repair: bool,
    ) -> VisionExtraction:
        raw = self._adapter.extract(
            page, received_sha256=received_sha256, scope=scope, repair=repair,
        )
        if len(raw) <= 32 * 1024:
            try:
                result = VisionExtraction.model_validate_json(raw)
            except ValidationError:
                pass
            else:
                if (
                    result.curriculum_id == scope.curriculum_id
                    and (len(raw) <= MAX_RESPONSE_BYTES or result.schema_version == "vision-extraction.v2")
                    and result.taxonomy_version == scope.taxonomy_version
                    and all(item.topic_id is None or item.topic_id in scope.topics
                            for item in result.items)
                ):
                    return result
        raise MalformedExtraction("Vision provider returned an invalid extraction.")
