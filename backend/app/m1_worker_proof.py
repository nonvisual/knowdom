"""Observe the actual worker's adapter calls without substituting a response."""
from unittest.mock import patch

from app.cli import main
from app.integration_support import require
from app.services.llm.fake import FakeVisionAdapter
from app.services.llm.ollama import OllamaVisionAdapter

if __name__ == "__main__":
    with (
        patch.object(OllamaVisionAdapter, "extract", autospec=True, side_effect=OllamaVisionAdapter.extract) as real,
        patch.object(FakeVisionAdapter, "extract", side_effect=RuntimeError("Fake extraction in M1")) as fake,
    ):
        status = main()
        require(real.called and not fake.called, "M1 requires real Ollama extraction only.")
        raise SystemExit(status)
