import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory


def tlc(negative: bool) -> None:
    jar_path = os.environ.get("KNOWDOM_TLA2TOOLS_JAR")
    if not jar_path:
        raise ValueError("Set KNOWDOM_TLA2TOOLS_JAR to the pinned tla2tools.jar (see specs/README.md).")
    jar = Path(jar_path).expanduser().resolve()
    if not jar.is_file():
        raise ValueError(f"TLC jar does not exist: {jar}")

    config = "ArtifactPipelineStale.cfg" if negative else "ArtifactPipeline.cfg"
    with TemporaryDirectory(prefix="knowdom-tlc-") as metadata:
        subprocess.run(
            [
                "java", "-XX:+UseParallelGC", "-cp", str(jar), "tlc2.TLC",
                "-workers", "2", "-metadir", metadata, "-noGenerateSpecTE",
                "-config", config, "ArtifactPipeline.tla",
            ],
            cwd="specs",
            check=True,
        )
