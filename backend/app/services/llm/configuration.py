from collections.abc import Mapping

from app.services.llm.fake import FakeVisionAdapter
from app.services.llm.ollama import OllamaVisionAdapter
from app.services.llm.openai import OpenAIVisionAdapter
from app.services.llm.provider import ModelProvider
from app.services.llm.remote_vision import RemoteVisionAdapter


def configured_model_provider(vision_provider: str | None, env: Mapping[str, str]) -> ModelProvider:
    if vision_provider == "fake":
        return ModelProvider(FakeVisionAdapter())
    if vision_provider == "openai":
        return ModelProvider(OpenAIVisionAdapter(env))
    if vision_provider in ("local", "ollama"):
        return ModelProvider(OllamaVisionAdapter(env))
    if vision_provider == "remote":
        return ModelProvider(RemoteVisionAdapter(env))
    raise ValueError("Set KNOWDOM_VISION_PROVIDER=fake, local, or remote for worksheet extraction.")
