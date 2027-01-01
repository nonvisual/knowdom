import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory


def tlc(negative: str | None, daily: str | None = None) -> None:
    jar_path = os.environ.get("KNOWDOM_TLA2TOOLS_JAR")
    if not jar_path:
        raise ValueError("Set KNOWDOM_TLA2TOOLS_JAR to the pinned tla2tools.jar (see specs/README.md).")
    jar = Path(jar_path).expanduser().resolve()
    if not jar.is_file():
        raise ValueError(f"TLC jar does not exist: {jar}")

    safety = ("DailyPractice", "DailyPractice")
    liveness = ("DailyPractice", "DailyPracticeLive")
    match negative:
        case "artifact":
            models = [("ArtifactPipeline", "ArtifactPipelineStale")]
        case "ledger":
            models = [("EconomyLedger", "EconomyLedgerDuplicate")]
        case "compensation":
            models = [("EconomyLedger", "EconomyLedgerUncapped")]
        case "kingdom":
            models = [("KingdomCampaign", "KingdomCampaignStale")]
        case "exercise" | "assessment" | "reward":
            models = [("DailyPractice", f"DailyPractice{negative.title()}")]
        case None if daily == "safety":
            models = [safety]
        case None if daily == "liveness":
            models = [liveness]
        case _:
            models = [
                ("ArtifactPipeline", "ArtifactPipeline"), ("EconomyLedger", "EconomyLedger"),
                safety, liveness, ("KingdomCampaign", "KingdomCampaign"),
            ]

    for spec, config in models:
        with TemporaryDirectory(prefix="knowdom-tlc-") as metadata:
            subprocess.run(
                [
                    "java", "-XX:+UseParallelGC", "-cp", str(jar), "tlc2.TLC",
                    "-workers", "2", "-metadir", metadata, "-noGenerateSpecTE",
                    "-config", f"{config}.cfg", f"{spec}.tla",
                ],
                cwd="specs",
                check=True,
            )
