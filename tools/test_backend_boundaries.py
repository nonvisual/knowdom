import unittest
from pathlib import Path

from tools.backend_boundaries import diagnostics
from tools.python_source import PythonSource


class BackendBoundariesTest(unittest.TestCase):
    def test_rejects_banned_patterns_with_guidance(self) -> None:
        cases = (
            ("services/extract.py", "import openai as provider", "provider method"),
            ("services/extract.py", "from google import genai", "provider method"),
            ("services/extract.py", "import_module('x')\nimport openai", "provider method"),
            ("services/extract.py", """
import httpx
url = "https://api.openai.com" + "/v1/responses"
httpx.post(url)
""", "provider method"),
            ("core/scheduling.py", "import sqlalchemy", "standard library"),
            ("core/scheduling.py", "from .. import api", "standard library"),
            ("core/scheduling.py", "open('schedule.txt')", "Keep IO"),
            ("core/scheduling.py", "from os import getenv", "Keep IO"),
            ("services/missions.py", "from datetime import datetime as Date\nDate.utcnow()", "Clock"),
            ("core/scheduling.py", "import datetime\ndatetime.date.today()", "Clock"),
            ("core/rules.py", "import random as r\nr.choice([1, 2])", "seeded random"),
            ("services/generation/tasks.py", "from random import Random\nRandom(None)", "seeded random"),
            ("core/rules.py", "from random import Random as Rng\nRng()", "seeded random"),
            ("services/grading/rules.py", "key = 0.5", "exact arithmetic"),
            ("services/grading/rules.py", "from builtins import float as floating\nfloating(1)", "exact arithmetic"),
            ("core/grading.py", "key = 1 / 2", "exact arithmetic"),
            ("services/verification/rules.py", "value = 1\nvalue /= 2", "exact arithmetic"),
            ("services/digest.py", "from sqlalchemy import text as sql\nsql('DELETE FROM digest')", "repository"),
            ("services/digest.py", "query = 'SELECT id FROM digest'\nconnection.execute(query)", "repository"),
            ("services/digest.py", "connection.exec_driver_sql(query)", "repository"),
            ("schemas/example.py", "from typing import Any as Unknown", "concrete type"),
            ("schemas/example.py", "import typing as t\nfield: t.Any", "concrete type"),
            ("schemas/example.py", "field = thing  # type: ignore[attr-defined]", "concrete type"),
            ("services/llm/client.py", "from app import repositories", "isolated"),
            ("services/grading/rules.py", "from app.services.llm import provider", "isolated"),
            ("api.py", "from app.db.models import Kid", "call a service"),
        )
        for path, code, message in cases:
            with self.subTest(path=path, code=code):
                result = list(diagnostics(PythonSource(Path("app") / path, code)))
                self.assertTrue(any(line > 0 and message in found for line, found in result), result)

    def test_allows_layer_appropriate_operations(self) -> None:
        cases = (
            ("services/llm/client.py", "import openai\nfrom app.schemas import drafts"),
            ("services/digest.py", "import httpx\nhttpx.post('https://mail.example.test/messages')"),
            ("services/digest.py", "from app.repositories import digest\nclock.now()"),
            ("core/scheduling.py", "from app.core import helpers\nfrom fractions import Fraction"),
            ("core/rules.py", "from random import Random as Rng\nRng(42)"),
            ("services/generation/tasks.py", "rng.choice([1, 2])"),
            ("services/grading/rules.py", """
from fractions import Fraction
def answer(denominator: int, numerator: Fraction) -> Fraction:
    return numerator / denominator
"""),
            ("services/verification/rules.py", "from sympy import Rational\nkey = Rational(1, 2) / 2"),
            ("repositories/example.py", "from sqlalchemy import text\nconnection.execute(text('SELECT 1'))"),
            ("api.py", "from app.services import readiness\nseconds = 0.5"),
            ("schemas/example.py", 'content = "# type: ignore is a documentation string"'),
        )
        for path, code in cases:
            with self.subTest(path=path, code=code):
                self.assertEqual(list(diagnostics(PythonSource(Path("app") / path, code))), [])
