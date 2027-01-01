"""Build the versioned synthetic corpus and identify the exact inputs."""

import json
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal, Never

from pydantic import Field, StringConstraints

from app.benchmarks.worksheet.dense import division, mixed, photographed, shadowed
from app.benchmarks.worksheet.scoring import EvidenceModel, Reference
from app.benchmarks.worksheet.synthetic import SHEETS, render
from app.services.llm.provider import SanitizedPage
from app.services.photo_sanitization import sanitize_photo

CORPUS_VERSION: Literal["worksheet-review/v2"] = "worksheet-review/v2"
Digest = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
Corpus = Literal[
    "worksheet-review/v2", "dense-tune/v1", "dense-photo/v1", "dense-holdout/v1", "dense-shadow/v1", "dense-validation/v1",
]
CaseId = Annotated[str, StringConstraints(
    pattern=r"^(?:synthetic-(?:0[1-9]|1[0-8])|dense-(?:tune|photo|shadow|validation|holdout|grid|split|plain))$",
)]


def digest(data: bytes) -> str:
    return sha256(data).hexdigest()


def checked_json(raw: bytes) -> bytes:
    def object_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
        if len(dict(pairs)) != len(pairs):
            raise ValueError("Duplicate worksheet evidence field.")
        return dict(pairs)

    def reject(_: str) -> Never:
        raise ValueError("Non-finite worksheet evidence value.")

    json.loads(raw, object_pairs_hook=object_pairs, parse_constant=reject)
    return raw


class Labels(EvidenceModel):
    version: Literal[1] = 1
    rows: Annotated[tuple[Reference, ...], Field(min_length=1, max_length=64)]
    coverage: Literal["complete", "incomplete"] = "complete"


class InputIdentity(EvidenceModel):
    id: CaseId
    media_type: Literal["image/png"]
    image_sha256: Digest
    prepared_sha256: Digest
    labels_sha256: Digest
    reference_sha256: Digest


@dataclass(frozen=True)
class Case:
    identity: InputIdentity
    page: SanitizedPage
    labels: Labels


def private_directory(path: Path, repo: Path) -> Path:
    resolved = path.resolve()
    if resolved.is_relative_to(repo.resolve()):
        raise ValueError("Private worksheet data and reports must stay outside the repository.")
    resolved.mkdir(mode=0o700, parents=True, exist_ok=True)
    if resolved.stat().st_mode & 0o077:
        raise ValueError("Private worksheet directories must be owner-only.")
    return resolved


def _case(identifier: str, raw_image: bytes, labels: Labels) -> Case:
    media_type: Literal["image/png"] = "image/png"
    labels_sha256 = digest(labels.model_dump_json().encode())
    prepared = sanitize_photo(raw_image, media_type)
    return Case(InputIdentity(
        id=identifier, media_type=media_type, image_sha256=digest(raw_image),
        prepared_sha256=digest(prepared), labels_sha256=labels_sha256, reference_sha256=labels_sha256,
    ), SanitizedPage(media_type, prepared), labels)


SYNTHETIC_IDS = tuple(f"synthetic-{index:02}" for index in range(1, 19))
MANIFESTS: dict[Corpus, tuple[str, ...]] = {
    CORPUS_VERSION: SYNTHETIC_IDS,
    "dense-tune/v1": ("dense-tune",),
    "dense-photo/v1": ("dense-photo",),
    "dense-shadow/v1": ("dense-shadow",),
    "dense-validation/v1": ("dense-validation",),
    "dense-holdout/v1": ("dense-holdout", "dense-grid", "dense-split", "dense-plain"),
}


def dense_cases(corpus: Corpus) -> tuple[Case, ...]:
    if corpus in ("dense-shadow/v1", "dense-validation/v1"):
        pages = [shadowed(validation=corpus == "dense-validation/v1")]
    elif corpus == "dense-tune/v1":
        pages = [mixed(held_out=False)]
    else:
        pages = [photographed(held_out=corpus == "dense-holdout/v1")]
    if corpus == "dense-holdout/v1":
        pages.extend((mixed(held_out=True, grid_only=True), division(linked=True), division(linked=False)))
    return tuple(
        _case(identifier, image, Labels(rows=rows))
        for identifier, (image, rows) in zip(MANIFESTS[corpus], pages, strict=True)
    )


def synthetic_cases() -> tuple[Case, ...]:
    return tuple(
        _case(identifier, render(sheet), Labels(rows=sheet.references))
        for identifier, sheet in zip(SYNTHETIC_IDS, SHEETS, strict=True)
    )
