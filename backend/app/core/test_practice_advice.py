from dataclasses import replace
from datetime import date, timedelta
from uuid import UUID

from app.core.practice_advice import PracticeAttempt, TopicMinutes, UsualTime, recommend

DAY = date(2026, 3, 29)


def _attempt(days_ago: int, ms: int | None, *, session: int | None = None) -> PracticeAttempt:
    day = DAY - timedelta(days=days_ago)
    return PracticeAttempt(UUID(int=days_ago + 1 if session is None else session), day, 9, day, ms, "A4", "first")


def test_f003_advice_thresholds() -> None:
    for baseline, focused, total, direction in (
        (1, False, 1, "same"), (7, False, 7, "same"), (7, True, 8, "more"),
        (8, True, 8, "same"), (10, True, 10, "same"), (11, True, 10, "less"),
    ):
        records = [
            replace(_attempt(index, baseline * 60_000), outcome="help" if focused else "first")
            for index in range(3)
        ]
        records.append(replace(_attempt(2, 0), topic="A2"))
        plan = recommend(DAY, records)
        assert plan.target_date == date(2026, 3, 30)
        assert plan.baseline_minutes == baseline
        assert plan.direction == direction and plan.minutes == total
        assert plan.focus == ("A4" if focused else None)
        assert plan.topics == (
            (TopicMinutes("A4", (total + 1) // 2, 3, 3 if focused else 0, 3 if focused else 0),)
            + ((TopicMinutes("A2", total // 2, 1, 0, 0),) if total > 1 else ())
        )
        assert recommend(DAY, list(reversed(records))) == plan


def test_f003_median_uses_complete_days_and_rounds_once() -> None:
    records = [_attempt(index, ms) for index, ms in enumerate((20_000, 449_999, 450_001, 900_000))]
    records.extend([_attempt(4, None), _attempt(4, 60_000), _attempt(30, 0), _attempt(-1, None)])
    plan = recommend(DAY, records)
    assert (plan.observed_days, plan.measured_days, plan.baseline_minutes) == (5, 4, 8)


def test_f003_advice_abstains_without_enough_timed_days_or_known_topic_or_positive_time() -> None:
    missing = [_attempt(0, 60_000), _attempt(1, 60_000), _attempt(2, 60_000), _attempt(2, None)]
    assert recommend(DAY, missing).reason == "sparse"
    assert recommend(DAY, [_attempt(index, 29_999) for index in range(3)]).reason == "zero"
    unknown = [replace(_attempt(index, 30_000), topic=None) for index in range(3)]
    assert recommend(DAY, unknown).reason == "noTopic"
    assert recommend(DAY, []).topics == ()


def test_f003_focus_needs_two_sessions_and_gets_the_extra_minute() -> None:
    records = [_attempt(index, 4 * 60_000) for index in (0, 1, 29)]
    a2_help = replace(_attempt(0, 0), topic="A2", outcome="help")
    assert recommend(DAY, records + [a2_help] * 4).focus is None
    plan = recommend(DAY, records + [a2_help, a2_help, replace(a2_help, mission=UUID(int=99))])
    assert plan.minutes == 5 and plan.direction == "more"
    assert plan.topics == (TopicMinutes("A2", 3, 3, 3, 2), TopicMinutes("A4", 2, 3, 0, 0))


def test_f003_usual_time_needs_two_thirds_of_starts_and_three_matching_start_dates() -> None:
    morning = [_attempt(index, 60_000) for index in range(4)]
    afternoon = [replace(_attempt(2, 0, session=i), start_hour=13) for i in (10, 11)]
    assert recommend(DAY, morning + afternoon).usual_time == UsualTime("morning", 4, 6, 4)
    assert recommend(DAY, morning + afternoon + [replace(afternoon[0], mission=UUID(int=12))]).usual_time is None
    bunched = [replace(item, start_day=DAY) for item in morning]
    assert recommend(DAY, bunched + afternoon).usual_time is None
    old_start = replace(morning[0], start_day=DAY - timedelta(days=30))
    assert recommend(DAY, [old_start, *morning[1:]] + afternoon).usual_time is None
