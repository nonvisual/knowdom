"""Capture the fixed side of a local worksheet prompt experiment."""

import platform
import subprocess
from dataclasses import asdict
from importlib.metadata import version
from pathlib import Path

from PIL import features

from app.services.extraction import extraction_scope
from app.services.llm import ollama
from app.services.llm.provider import MAX_ATTEMPTS
from app.services.llm.worksheet_rows import Transcription
from app.worksheet_corpus_dataset import Case, digest
from app.worksheet_corpus_report import Pipeline, Provenance, Runtime, canonical
from app.worksheet_corpus_scoring import ScoringConfig


def repo_root() -> Path:
    return Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True).strip())


def _fingerprint(root: Path, paths: list[Path]) -> str:
    files = {
        str(path.relative_to(root)): digest(path.read_bytes())
        for path in paths if path.is_file() and not path.name.startswith("test_")
    }
    return digest(canonical(files))


def capture_provenance(
    root: Path, port: int, identity: ollama.OllamaIdentity, cases: tuple[Case, ...], scoring: ScoringConfig,
) -> Provenance:
    app = root / "backend/app"
    if app.resolve() != Path(__file__).resolve().parent:
        raise ValueError("Run worksheet evaluation from the checkout supplying the parser and scorer code.")
    taxonomy = app / "taxonomy"
    services = app / "services"
    pipeline_sources = [
        path for base in (services / "llm", services / "verification", app / "core", taxonomy)
        for path in base.rglob("*.py")
    ] + [
        services / file for file in ("extraction.py", "photo_sanitization.py", "worksheet_review.py", "exercise_contracts.py")
    ] + [
        app / file for file in (
            "worksheet_corpus.py", "worksheet_corpus_evals.py", "worksheet_corpus_report.py",
            "worksheet_corpus_provenance.py",
        )
    ] + [root / "uv.lock"]
    revision = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    return Provenance(
        revision=revision, scoring=scoring,
        scorer_sha256=_fingerprint(root, [app / "worksheet_corpus_scoring.py"]),
        dataset_source_sha256=_fingerprint(root, [
            app / "worksheet_corpus_dataset.py", app / "worksheet_corpus_synthetic.py",
        ]),
        inputs=tuple(case.identity for case in cases),
        pipeline=Pipeline(
            source_sha256=_fingerprint(root, pipeline_sources),
            taxonomy_sha256=_fingerprint(root, list(taxonomy.rglob("*.json"))),
            scope=asdict(extraction_scope("DE-BB", "taxonomy/v0.1")),
            transcription_schema=Transcription.model_json_schema(),
            options=ollama.VISION_OPTIONS, initial_context=ollama.VISION_INITIAL_CONTEXT,
            reread_context=ollama.VISION_REREAD_CONTEXT, repair_suffix=ollama.VISION_REPAIR_SUFFIX,
            timeout_seconds=ollama.VISION_TIMEOUT_SECONDS, max_attempts=MAX_ATTEMPTS,
        ),
        runtime=Runtime(
            version=identity.version, model=identity.model, model_digest=identity.digest, port=port,
            platform=f"{platform.system()} {platform.release()} {platform.machine()}",
            python=platform.python_version(), pillow=version("pillow"), pydantic=version("pydantic"),
            freetype=features.version("freetype2"), zlib=features.version("zlib"),
            pydantic_evals=version("pydantic-evals"),
        ),
    )
