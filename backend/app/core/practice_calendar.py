"""Berlin-date practice routine calculations. Callers supply the local date."""

from datetime import date, timedelta

ROUTINE_QUESTIONS = {5: 6, 10: 12, 15: 18}
_SECONDS_PER_QUESTION = 50


def estimated_minutes(remaining: int) -> int:
    """Estimate from unresolved questions, rounded up to a whole minute."""
    return (remaining * _SECONDS_PER_QUESTION + 59) // 60


def available_practice_dates(
    today: date, before: date, weekdays: tuple[int, ...], *, today_used: bool,
) -> tuple[date, ...]:
    """Scheduled dates before a deadline, not including past or used sessions."""
    return tuple(
        day for offset in range(int(today_used), (before - today).days)
        if (day := today + timedelta(days=offset)).isoweekday() in weekdays
    )
