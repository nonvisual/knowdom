from collections.abc import Callable
from datetime import datetime

Clock = Callable[[], datetime]


def frozen_clock(instant: datetime) -> Clock:
    return lambda: instant
