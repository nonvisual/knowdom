import os

from app.services.llm.configuration import configured_model_provider
from app.services.llm.provider import ExtractionScope, ModelProvider, SanitizedPage
from app.services.llm.schemas import VisionExtraction
from app.taxonomy.catalog import load_taxonomy


def extract_worksheet(
    page: SanitizedPage,
    *,
    received_sha256: str,
    curriculum_id: str,
    taxonomy_version: str,
) -> VisionExtraction:
    provider = configured_model_provider(os.environ.get("KNOWDOM_VISION_PROVIDER"), os.environ)
    scope = extraction_scope(curriculum_id, taxonomy_version)
    return provider.vision_extractor(page, received_sha256=received_sha256, scope=scope)


def synthetic_worker_provider() -> ModelProvider | None:
    selected = os.environ.get("KNOWDOM_VISION_PROVIDER")
    if selected in ("fake", "ollama"):
        return configured_model_provider(selected, os.environ)
    return None


def extraction_scope(curriculum_id: str, taxonomy_version: str) -> ExtractionScope:
    taxonomy = load_taxonomy(curriculum_id, taxonomy_version)
    return ExtractionScope(
        taxonomy.jurisdiction, taxonomy.version, {topic.id: topic.name_de for topic in taxonomy.topics}
    )
