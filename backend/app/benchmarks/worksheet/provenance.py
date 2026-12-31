"""Capture the fixed side of a worksheet prompt experiment."""

import platform
import subprocess
from dataclasses import asdict
from importlib.metadata import version
from pathlib import Path

from PIL import features

from app.benchmarks.worksheet.dataset import CORPUS_VERSION, Case, Corpus, digest
from app.benchmarks.worksheet.report import (
    Environment,
    HostedRuntime,
    Pipeline,
    Provenance,
    Runtime,
    canonical,
)
from app.benchmarks.worksheet.scoring import ScoringConfig
from app.services.extraction import extraction_scope
from app.services.llm import ollama, openai_transcription, worksheet_reader
from app.services.llm.chat_completions import TranscriptionSchema
from app.services.llm.openai_transcription import ChatProfile
from app.services.llm.provider import MAX_ATTEMPTS
from app.services.llm.worksheet_image import Preparation
from app.services.llm.worksheet_rows import Transcription


def repo_root() -> Path:
    return Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True).strip())


def _fingerprint(root: Path, paths: list[Path]) -> str:
    files = {
        str(path.relative_to(root)): digest(path.read_bytes())
        for path in paths if path.is_file() and not path.name.startswith("test_")
    }
    return digest(canonical(files))


def capture_provenance(
    root: Path, identity: ollama.OllamaIdentity | ChatProfile, cases: tuple[Case, ...],
    scoring: ScoringConfig, *, port: int | None = None, corpus: Corpus = CORPUS_VERSION,
) -> Provenance:
    app = root / "backend/app"
    benchmark = app / "benchmarks/worksheet"
    if benchmark.resolve() != Path(__file__).resolve().parent:
        raise ValueError("Run worksheet evaluation from the checkout supplying the parser and scorer code.")
    taxonomy = app / "taxonomy"
    services = app / "services"
    pipeline_sources = [
        path for base in (services / "llm", services / "verification", app / "core", taxonomy)
        for path in base.rglob("*.py")
    ] + [
        services / file for file in ("extraction.py", "photo_sanitization.py", "worksheet_review.py", "exercise_contracts.py")
    ] + [
        benchmark / file for file in ("runner.py", "evaluators.py", "report.py", "provenance.py", "config.py", "experiments.py")
    ] + [root / "uv.lock"]
    revision = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    environment = Environment(
        platform=f"{platform.system()} {platform.release()} {platform.machine()}",
        python=platform.python_version(), pillow=version("pillow"), pydantic=version("pydantic"),
        freetype=features.version("freetype2"), zlib=features.version("zlib"),
        pydantic_evals=version("pydantic-evals"),
    )
    runtime: Runtime | HostedRuntime
    if isinstance(identity, ChatProfile):
        runtime = HostedRuntime(
            **environment.model_dump(), provider=identity.provider, model=identity.model,
            endpoint=openai_transcription.CHAT_ENDPOINT, request_cents=identity.request_cents,
        )
        schema = Transcription.model_json_schema(schema_generator=TranscriptionSchema)
        options = identity.options()
        timeout = openai_transcription.TIMEOUT_SECONDS
    else:
        assert port is not None
        runtime = Runtime(
            **environment.model_dump(), version=identity.version, model=identity.model,
            model_digest=identity.digest, port=port,
        )
        schema = Transcription.model_json_schema()
        options = dict(ollama.VISION_OPTIONS)
        timeout = ollama.VISION_TIMEOUT_SECONDS
    modes: tuple[Preparation, ...] = ("levelled", "shaded")
    local = not isinstance(identity, ChatProfile)
    return Provenance(
        revision=revision, scoring=scoring, corpus=corpus,
        scorer_sha256=_fingerprint(root, [benchmark / "scoring.py"]),
        dataset_source_sha256=_fingerprint(root, [benchmark / "dataset.py", benchmark / "synthetic.py",
                                                  benchmark / "dense.py"]),
        inputs=tuple(case.identity for case in cases),
        pipeline=Pipeline(
            preprocessing="local-full-page/v2" if local else "production-sanitize-photo/v1",
            photo_suffixes={mode: (
                worksheet_reader.photo_instructions(mode, reread=False),
                worksheet_reader.photo_instructions(mode, reread=True),
            ) for mode in modes} if local else {},
            source_sha256=_fingerprint(root, pipeline_sources),
            taxonomy_sha256=_fingerprint(root, list(taxonomy.rglob("*.json"))),
            scope=asdict(extraction_scope("DE-BB", "taxonomy/v0.1")),
            transcription_schema=schema, options=options, initial_context=worksheet_reader.VISION_INITIAL_CONTEXT,
            reread_context=worksheet_reader.VISION_REREAD_CONTEXT, repair_suffix=worksheet_reader.VISION_REPAIR_SUFFIX,
            timeout_seconds=timeout, max_attempts=MAX_ATTEMPTS,
        ),
        runtime=runtime,
    )
