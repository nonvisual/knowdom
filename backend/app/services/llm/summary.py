from collections.abc import Mapping

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from app.core.progress import Language, Observation
from app.services.llm.ollama import OllamaSummary
from app.services.llm.provider import ProviderUnavailable, TransientProviderError


class Selection(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)
    indices: list[int] = Field(min_length=1, max_length=3)


def prioritize(facts: list[Observation], locale: Language, env: Mapping[str, str]) -> list[Observation]:
    if len(facts) < 2 or env.get("KNOWDOM_SUMMARY_PROVIDER", "ollama") != "ollama":
        return facts
    settings = dict(env)
    if "KNOWDOM_SUMMARY_MODEL" in env:
        settings["KNOWDOM_OLLAMA_MODEL"] = env["KNOWDOM_SUMMARY_MODEL"]
    adapter = TypeAdapter(Observation)
    prompt = (
        f"Choose up to three indices for a parent dashboard ({locale}). "
        "Prioritize recurring errors, changes and practice habits. Return only indices.\n"
        + "\n".join(f"{i}: {adapter.dump_json(fact, exclude_none=True).decode()}"
                    for i, fact in enumerate(facts[1:], 1))
    )
    try:
        raw = OllamaSummary(settings).select(prompt, Selection)
        order = Selection.model_validate_json(raw).indices
    except (ProviderUnavailable, TransientProviderError, ValueError):
        return facts
    if len(set(order)) != len(order) or not all(0 < i < len(facts) for i in order):
        return facts
    return [facts[0], *(facts[i] for i in order), *(f for i, f in enumerate(facts[1:], 1) if i not in order)]
