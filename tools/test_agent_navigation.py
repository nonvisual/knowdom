import hashlib
import io
import json
import tarfile
import tempfile
import unittest
from pathlib import Path

from tools.agent_navigation import command, install


class NavigationTests(unittest.TestCase):
    def test_only_explicit_git_summaries_use_rtk(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            binary = Path(directory) / "rtk"
            self.assertEqual(command("diff", binary), ["git", "diff", "--stat"])
            binary.touch()
            for action in ("log", "diff", "status"):
                self.assertEqual(command(action, binary)[:3], [str(binary), "git", action])
            for action in ("check", "knowdom", "push", "test", "evidence"):
                with self.assertRaises(KeyError):
                    command(action, binary)

    def test_install_checks_archive_and_preserves_existing_binary(self) -> None:
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode="w:gz") as archive:
            for path in ("rtk", "../unexpected"):
                entry = tarfile.TarInfo(path)
                entry.size = 4
                archive.addfile(entry, io.BytesIO(b"test"))
        data = stream.getvalue()
        digest = hashlib.sha256(data).hexdigest()
        with tempfile.TemporaryDirectory() as directory:
            binary = Path(directory) / "local" / "rtk"
            with self.assertRaises(ValueError):
                install(data, "wrong", binary)
            self.assertFalse(binary.exists())
            install(data, digest, binary)
            self.assertFalse((binary.parent.parent / "unexpected").exists())
            self.assertEqual(binary.read_bytes(), b"test")
            with self.assertRaises(FileExistsError):
                install(data, digest, binary)

    def test_serena_examples_limit_the_tool_catalog(self) -> None:
        skill = Path(__file__).resolve().parents[1] / ".opencode/skills/knowdom-navigation"
        config = json.loads((skill / "opencode.example.jsonc").read_text())
        server = config["mcp"]["servers"]["serena"]
        self.assertIn("serena-agent==2.1.0", server["command"])
        self.assertEqual(server["protocol"], "legacy")
        allowed = "fixed_tools: [initial_instructions, find_symbol, find_referencing_symbols, get_symbols_overview]"
        for name in ("project.yml", "serena.yml"):
            self.assertIn(allowed, (skill / name).read_text().splitlines())
        self.assertIn("read_only: true", (skill / "project.yml").read_text().splitlines())
