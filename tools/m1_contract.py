"""Schema validation for the synthetic M1 handoff."""

import json
from pathlib import Path

from jsonschema import Draft202012Validator

FIXTURE = Path(__file__).resolve().parents[1] / "docs/fixtures/m1-a4-single-error"


def extraction_validator() -> Draft202012Validator:
    schema = json.loads((FIXTURE / "extraction.schema.v1.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)
