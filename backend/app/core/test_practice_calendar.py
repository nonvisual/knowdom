from datetime import date

from app.core.practice_calendar import (
    ROUTINE_QUESTIONS,
    available_practice_dates,
    estimated_minutes,
)


def test_estimate_starts_at_routine_length_and_decreases() -> None:
    for minutes, questions in ((5, 6), (10, 12), (15, 18)):
        assert ROUTINE_QUESTIONS[minutes] == questions
        assert estimated_minutes(questions) == minutes
        assert estimated_minutes(questions - 3) < minutes
    assert estimated_minutes(1) == 1
    assert estimated_minutes(0) == 0


def test_available_sessions_for_a_future_deadline_exclude_past_days_and_the_test_day() -> None:
    monday = date(2026, 12, 28)
    tuesday = date(2026, 12, 29)
    wednesday = date(2026, 12, 30)
    friday = date(2027, 1, 1)
    weekdays = (1, 3, 5)
    assert available_practice_dates(monday, monday, weekdays, today_used=False) == ()
    assert available_practice_dates(monday, tuesday, weekdays, today_used=True) == ()
    assert available_practice_dates(monday, friday, weekdays, today_used=False) == (monday, wednesday)
    assert available_practice_dates(monday, friday, weekdays, today_used=True) == (wednesday,)
    assert available_practice_dates(tuesday, friday, weekdays, today_used=False) == (wednesday,)
    assert available_practice_dates(tuesday, friday, (4,), today_used=False) == (date(2026, 12, 31),)
