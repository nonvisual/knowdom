"""Data-only model profiles and independent two-pass prompt variants."""

import tomllib
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from app.benchmarks.worksheet.scoring import EvidenceModel
from app.services.llm.openai_transcription import ChatProfile
from app.services.llm.worksheet_reader import ANCHORED_VISION_PROMPTS

CONFIG_DIR = Path(__file__).resolve().parents[4] / "benchmarks/worksheet"
Name = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,62}$")]


class LocalProfile(EvidenceModel):
    provider: Literal["ollama"]
    model: Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9._-]{0,62}:[a-zA-Z0-9][a-zA-Z0-9._-]{0,62}$")]


Profile = LocalProfile | ChatProfile


class Variant(EvidenceModel):
    initial: str | None = None
    reread: str | None = None
    suffix: str | None = None
    append: list[Name] = Field(default_factory=list)


class Catalog(EvidenceModel):
    models: dict[Name, Profile]
    prompts: dict[Name, Variant]

    @model_validator(mode="after")
    def validate_variants(self) -> Self:
        if "production" in self.prompts:
            raise ValueError("Production always uses the application reader.")
        for name in self.prompts:
            if self.texts(name) == ANCHORED_VISION_PROMPTS:
                raise ValueError("A prompt variant must change the production instructions.")
        return self

    def texts(self, name: str) -> tuple[str, str]:
        if name == "production":
            return ANCHORED_VISION_PROMPTS
        if name not in self.prompts:
            raise ValueError("Unknown worksheet prompt.")
        variant = self.prompts[name]
        initial, reread = ANCHORED_VISION_PROMPTS
        pieces = [variant.initial if variant.initial is not None else initial]
        for other in variant.append:
            part = self.prompts.get(other)
            if not part or not part.suffix or part.initial or part.reread or part.append:
                raise ValueError("Only standalone suffixes can be composed.")
            pieces.append(part.suffix)
        if variant.suffix is not None:
            pieces.append(variant.suffix)
        if variant.reread is not None:
            reread = variant.reread
        if not reread.strip() or not all(piece.strip() for piece in pieces):
            raise ValueError("Empty worksheet instruction.")
        return " ".join(pieces), reread


def load_catalog() -> Catalog:
    return Catalog(
        models=tomllib.loads((CONFIG_DIR / "models.toml").read_text(encoding="utf-8")),
        prompts=tomllib.loads((CONFIG_DIR / "prompts.toml").read_text(encoding="utf-8")),
    )
