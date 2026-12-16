from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal
from uuid import UUID

from app.core.arithmetic import PracticeTopic

Period = Literal["morning", "afternoon", "evening"]
Direction = Literal["more", "same", "less"]
Abstention = Literal["sparse", "zero", "noTopic"]


@dataclass(frozen=True)
class PracticeAttempt:
    mission: UUID
    start_day: date
    start_hour: int
    day: date
    active_ms: int | None
    topic: PracticeTopic | None
    outcome: Literal["first", "help"] | None


@dataclass(frozen=True)
class TopicMinutes:
    topic_id: PracticeTopic
    minutes: int
    exercises: int
    help_count: int
    help_sessions: int


@dataclass(frozen=True)
class UsualTime:
    period: Period
    starts: int
    total_starts: int
    dates: int


@dataclass(frozen=True)
class PracticeAdvice:
    target_date: date
    observed_days: int
    measured_days: int
    baseline_minutes: int | None
    reason: Abstention | None
    direction: Direction | None = None
    minutes: int | None = None
    topics: tuple[TopicMinutes, ...] = ()
    focus: PracticeTopic | None = None
    usual_time: UsualTime | None = None


def _period(hour: int) -> Period:
    return "morning" if hour < 12 else "afternoon" if hour < 18 else "evening"


def _usual_time(starts: dict[UUID, tuple[date, int]]) -> UsualTime | None:
    periods: dict[Period, list[date]] = defaultdict(list)
    for day, hour in starts.values():
        periods[_period(hour)].append(day)
    for period, dates in periods.items():
        distinct = len(set(dates))
        if distinct >= 3 and len(dates) * 3 >= 2 * len(starts):
            return UsualTime(period, len(dates), len(starts), distinct)
    return None


def _baseline(timing: dict[date, list[int | None]]) -> tuple[int, int | None]:
    totals = sorted(sum(ms for ms in values if ms is not None)
                    for values in timing.values() if None not in values)
    count = len(totals)
    if count < 3:
        return count, None
    # Round the median once, half up, using exact integer arithmetic.
    twice_median = totals[(count - 1) // 2] + totals[count // 2]
    return count, (twice_median + 60_000) // 120_000


def recommend(day: date, attempts: list[PracticeAttempt]) -> PracticeAdvice:
    since = day - timedelta(days=29)
    tomorrow = day + timedelta(days=1)
    timing: dict[date, list[int | None]] = defaultdict(list)
    starts: dict[UUID, tuple[date, int]] = {}
    exercises: Counter[PracticeTopic] = Counter()
    help_counts: Counter[PracticeTopic] = Counter()
    help_sessions: dict[PracticeTopic, set[UUID]] = defaultdict(set)
    for attempt in attempts:
        if since <= attempt.start_day <= day:
            starts[attempt.mission] = (attempt.start_day, attempt.start_hour)
        if not since <= attempt.day <= day:
            continue
        timing[attempt.day].append(attempt.active_ms)
        if attempt.topic is not None and attempt.outcome is not None:
            exercises[attempt.topic] += 1
            if attempt.outcome == "help":
                help_counts[attempt.topic] += 1
                help_sessions[attempt.topic].add(attempt.mission)

    measured_days, baseline = _baseline(timing)
    if baseline is None or baseline == 0 or not exercises:
        reason: Abstention = "sparse" if baseline is None else "zero" if baseline == 0 else "noTopic"
        return PracticeAdvice(tomorrow, len(timing), measured_days, baseline, reason)

    focused = sorted(
        (topic for topic in exercises if help_counts[topic] >= 3 and len(help_sessions[topic]) >= 2),
        key=lambda topic: (-help_counts[topic], -len(help_sessions[topic]), topic),
    )
    focus = focused[0] if focused else None
    observed = sorted(exercises, key=lambda topic: (topic != focus, -exercises[topic], topic))
    total = min(10, baseline + int(baseline < 8 and focus is not None))
    direction: Direction = "more" if total > baseline else "less" if total < baseline else "same"
    chosen = observed[:min(total, 2)]
    share, leftover = divmod(total, len(chosen))
    topics = tuple(TopicMinutes(topic, share + (leftover if index == 0 else 0),
                                exercises[topic], help_counts[topic], len(help_sessions[topic]))
                   for index, topic in enumerate(chosen))
    return PracticeAdvice(tomorrow, len(timing), measured_days, baseline, None,
                          direction, total, topics, focus, _usual_time(starts))
