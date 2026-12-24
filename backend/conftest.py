from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from hypothesis import settings

if TYPE_CHECKING:
    from app.benchmarks.worksheet.dataset import Case

settings.register_profile("fast", max_examples=25, database=None, derandomize=False)
settings.register_profile("exercises", max_examples=1_000, database=None)


@pytest.fixture(scope="session")
def generated_worksheet_cases() -> tuple[Case, ...]:
    from app.benchmarks.worksheet.dataset import synthetic_cases

    return synthetic_cases()
