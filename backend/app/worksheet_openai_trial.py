"""One explicitly requested OpenAI run; never accept external images or labels."""

import os
import subprocess
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path

from PIL import Image

from app.services.llm.openai_worksheet_benchmark import (
    CHAT_ENDPOINT,
    MAX_COMPLETION_TOKENS,
    MODEL,
    TIMEOUT_SECONDS,
    OpenAIWorksheetBenchmarkAdapter,
    TrialSchema,
)
from app.services.llm.provider import MAX_ATTEMPTS, ModelProvider, ProviderUnavailable
from app.services.llm.smoke_spend import reserve_once
from app.services.llm.worksheet_reader import (
    VISION_INITIAL_CONTEXT,
    VISION_REPAIR_SUFFIX,
    VISION_REREAD_CONTEXT,
)
from app.services.llm.worksheet_rows import Transcription
from app.worksheet_corpus import _prompt, evaluate_case
from app.worksheet_corpus_dataset import (
    CORPUS_VERSION,
    private_directory,
    synthetic_cases,
)
from app.worksheet_corpus_evals import run_evaluation
from app.worksheet_corpus_provenance import repo_root
from app.worksheet_corpus_report import (
    CaseEvidence,
    Preset,
    canonical,
    immutable_write,
    snapshot_scores,
)
from app.worksheet_corpus_scoring import ScoringConfig

# Standard pricing, USD per million tokens: $0.40 input / $1.60 output.
# Reserve in 50-cent blocks compatible with the original one-call reservations.
# 32k text bytes + 34*47 image patches at 1.62 + framing < 45k input tokens.
# (45,000 * $0.40 + 6,144 * $1.60) / 1M < $0.03. Sixteen calls per block.
CAP_CENTS = 2000
BLOCK_CENTS = 50
CALLS_PER_BLOCK = 16


def run_trial(output: Path, preset: Preset = "production") -> None:
    root = repo_root()
    target = private_directory(output.parent, root) / output.name
    if target.exists() or target.is_symlink():
        raise ValueError("Use a new output file.")
    if os.environ.get("KNOWDOM_OPENAI_VISION_MODEL") != MODEL:
        raise ProviderUnavailable("This trial only covers GPT-4.1 mini (2025-04-14).")
    if preset not in ("production", "literal-final", "adjacent-marks", "combined"):
        raise ValueError("Unknown trial preset.")
    prompt = _prompt(preset)
    scoring = ScoringConfig()
    cases = {case.identity.id: case for case in synthetic_cases()}
    for case in cases.values():
        with Image.open(BytesIO(case.page.content)) as image:
            if image.size != (1060, 1500):
                raise ProviderUnavailable("Unbudgeted worksheet dimensions.")
    requests = 0

    prefix = "i182-openai-synthetic-20261223"
    blocks = CAP_CENTS // BLOCK_CENTS
    if preset != "production":
        # DEC-I182-openai-prompt-pair and DEC-I182-openai-combined: 48 attempts each.
        prefix += f"-{preset}"
        blocks = min(blocks, 3)
    slots = iter(range(1, blocks + 1))

    def reserve() -> None:
        nonlocal requests
        if requests % CALLS_PER_BLOCK:
            requests += 1
            return
        for slot in slots:
            try:
                reserve_once(f"{prefix}-{slot}")
            except ProviderUnavailable as exc:
                if "already reserved" in str(exc):
                    continue
                raise
            requests += 1
            return
        raise ProviderUnavailable("OpenAI trial request budget exhausted.")

    adapter = OpenAIWorksheetBenchmarkAdapter(
        os.environ, prompts=prompt.texts, reserve_request=reserve,
        inputs=frozenset((case.identity.image_sha256, case.identity.prepared_sha256) for case in cases.values()),
    )
    provider = ModelProvider(adapter)
    started = datetime.now(UTC)
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    failed = False

    def task(identifier: str) -> CaseEvidence:
        nonlocal failed
        if failed and not adapter.usage:
            raise ProviderUnavailable("No successful OpenAI responses; stopping the trial.")
        result = evaluate_case(provider, cases[identifier])
        failed |= result.outcome in ("unavailable", "malformed")
        immutable_write(target.with_suffix(f".{identifier}.json"), canonical({
            "case": result.model_dump(mode="json"), "usage_to_date": adapter.usage, "requests": requests,
        }))
        print(f"{identifier}: {result.outcome}, {result.seconds:.2f}s", flush=True)
        return result

    pages, evaluation = run_evaluation(
        CORPUS_VERSION, tuple(cases), task, scoring,
        {"provider": "openai", "model": MODEL, **prompt.metadata()},
    )
    immutable_write(target, canonical({
        "format": "openai-synthetic-trial/v1", "revision": revision, "started": started.isoformat(),
        "model": MODEL, "endpoint": CHAT_ENDPOINT, "prompt": prompt.model_dump(mode="json"),
        "contexts": [VISION_INITIAL_CONTEXT, VISION_REREAD_CONTEXT], "repair_suffix": VISION_REPAIR_SUFFIX,
        "temperature": 0, "service_tier": "default", "usage": adapter.usage,
        "schema": Transcription.model_json_schema(schema_generator=TrialSchema),
        "max_completion_tokens": MAX_COMPLETION_TOKENS, "timeout_seconds": TIMEOUT_SECONDS,
        "max_attempts": MAX_ATTEMPTS, "requests": requests, "spend_upper_bound_cents": 3 * requests,
        "corpus": CORPUS_VERSION, "scoring": scoring.model_dump(mode="json"),
        "pages": [page.model_dump(mode="json") for page in pages],
        "scores": snapshot_scores(pages, scoring).model_dump(mode="json"), "evaluation": evaluation,
    }))
    if failed:
        raise ProviderUnavailable("The diagnostic report contains an incomplete page.")
