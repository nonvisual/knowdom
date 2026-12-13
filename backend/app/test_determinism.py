from datetime import UTC, datetime, timedelta
from hashlib import sha256
from random import Random

from hypothesis import given
from hypothesis import strategies as st

from app.determinism import frozen_clock


def test_hypothesis_fast_profile() -> None:
    draws: list[tuple[int, int]] = []

    @given(st.integers(0, 3600), st.integers(0, 2**31 - 1))
    def replay(offset: int, seed: int) -> None:
        instant = datetime(2026, 1, 1, tzinfo=UTC) + timedelta(seconds=offset)
        clock = frozen_clock(instant)
        left, right = Random(seed), Random(seed)
        assert clock() == clock() == instant
        assert left.getrandbits(64) == right.getrandbits(64)
        draws.append((offset, seed))

    replay()
    assert len(draws) > 1
    print(f"Hypothesis sample fingerprint: {sha256(repr(draws).encode()).hexdigest()}")
