"""Versioned synthetic fixture recipes and local authentic page intake."""

import json
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal, Never, Self

from pydantic import Field, StringConstraints, model_validator

from app.services.llm.provider import SanitizedPage
from app.services.photo_sanitization import MAX_UPLOAD_BYTES, sanitize_photo
from app.worksheet_corpus_scoring import EvidenceModel, Reference
from app.worksheet_corpus_synthetic import SHEETS, render

CORPUS_VERSION: Literal["worksheet-review/v2"] = "worksheet-review/v2"
CorpusVersion = Literal["worksheet-review/v1", "worksheet-review/v2"]
Group = Literal["synthetic", "authentic"]
Digest = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
CaseId = Annotated[str, StringConstraints(pattern=r"^(synthetic-[0-9]{2}|authentic-0[12])$")]
MediaType = Literal["image/png", "image/webp"]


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
    group: Group
    media_type: MediaType
    image_sha256: Digest
    prepared_sha256: Digest
    labels_sha256: Digest
    reference_sha256: Digest
    human_attested: bool

    @model_validator(mode="after")
    def attestation_matches_group(self) -> Self:
        if self.human_attested != (self.group == "authentic"):
            raise ValueError("Authentic inputs require a human attestation.")
        return self


@dataclass(frozen=True)
class Case:
    identity: InputIdentity
    page: SanitizedPage
    labels: Labels


class AuthenticPin(EvidenceModel):
    media_type: MediaType
    image_sha256: Digest
    labels_sha256: Digest
    attestation: bool

    @model_validator(mode="after")
    def approved(self) -> Self:
        if not self.attestation:
            raise ValueError("Both authentic worksheet pins require human approval.")
        return self


class AuthenticManifest(EvidenceModel):
    version: Literal[1]
    authentic_01: AuthenticPin
    authentic_02: AuthenticPin


def private_directory(path: Path, repo: Path) -> Path:
    resolved = path.resolve()
    if resolved.is_relative_to(repo.resolve()):
        raise ValueError("Private worksheet data and reports must stay outside the repository.")
    resolved.mkdir(mode=0o700, parents=True, exist_ok=True)
    if resolved.stat().st_mode & 0o077:
        raise ValueError("Private worksheet directories must be owner-only.")
    return resolved


def _case(
    identifier: str, group: Group, media_type: MediaType, raw_image: bytes, raw_labels: bytes,
) -> Case:
    labels = Labels.model_validate_json(checked_json(raw_labels))
    prepared = sanitize_photo(raw_image, media_type)
    return Case(InputIdentity(
        id=identifier, group=group, media_type=media_type, image_sha256=digest(raw_image),
        prepared_sha256=digest(prepared), labels_sha256=digest(raw_labels),
        reference_sha256=digest(labels.model_dump_json().encode()), human_attested=group == "authentic",
    ), SanitizedPage(media_type, prepared), labels)


def _private_bytes(directory: Path, name: str, limit: int) -> bytes:
    path = directory / name
    if path.is_symlink() or not path.is_file() or path.stat().st_mode & 0o077:
        raise ValueError("Authentic inputs must be local owner-only regular files.")
    with path.open("rb") as file:
        content = file.read(limit + 1)
    if len(content) > limit:
        raise ValueError("Private worksheet file exceeds the allowed size.")
    return content


def authentic_cases(directory: Path, repo: Path) -> tuple[Case, ...]:
    location = private_directory(directory, repo)
    manifest = AuthenticManifest.model_validate_json(checked_json(_private_bytes(location, "manifest.json", 8192)))
    pins = (manifest.authentic_01, manifest.authentic_02)
    if len({pin.image_sha256 for pin in pins}) != 2:
        raise ValueError("The two authentic slots require distinct worksheet images.")
    cases = []
    for index, pin in enumerate(pins, 1):
        identifier = f"authentic-{index:02}"
        labels = _private_bytes(location, f"{identifier}.labels.json", 65536)
        if digest(labels) != pin.labels_sha256:
            raise ValueError("Authentic labels differ from the human-attested bytes.")
        extension = pin.media_type.split("/")[1]
        raw = _private_bytes(location, f"{identifier}.{extension}", MAX_UPLOAD_BYTES)
        if digest(raw) != pin.image_sha256:
            raise ValueError("Authentic image differs from the human-attested bytes.")
        cases.append(_case(identifier, "authentic", pin.media_type, raw, labels))
    return tuple(cases)


SYNTHETIC_IDS = tuple(f"synthetic-{index:02}" for index in range(1, len(SHEETS) + 1))
AUTHENTIC_IDS = ("authentic-01", "authentic-02")


def synthetic_cases() -> tuple[Case, ...]:
    return tuple(
        _case(identifier, "synthetic", "image/png", render(sheet),
              Labels(rows=sheet.references).model_dump_json().encode())
        for identifier, sheet in zip(SYNTHETIC_IDS, SHEETS, strict=True)
    )
