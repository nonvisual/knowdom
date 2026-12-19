from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal
from uuid import UUID

from app.core.arithmetic import BlankPosition, Layout, Operation, PracticeTopic
from app.core.practice_advice import PracticeAdvice
from app.core.progress_band import TaskBand, task_band

Language = Literal["de", "en"]
Kind = Literal[
    "solved", "finished", "first", "help", "offOne", "offTen", "remainder",
    "improved", "declined", "endingUp", "endingDown", "days", "morning", "afternoon",
    "evening", "seconds",
]


@dataclass(frozen=True)
class Exercise:
    mission: UUID
    day: date
    hour: int
    operation: Operation | None
    topic: PracticeTopic | None
    position: int
    length: int
    answer: str
    solution: str
    first: bool
    solved: bool
    active_ms: int | None
    layout: Layout | None
    operands: list[int] | None
    blank_position: BlankPosition = "result"


@dataclass(frozen=True, kw_only=True)
class Observation:
    kind: Kind
    operation: Operation | None = None
    topic_id: PracticeTopic | None = None
    count: int
    total: int
    sessions: int
    previous: int | None = None
    previous_total: int | None = None
    previous_sessions: int | None = None
    band: TaskBand | None = None


@dataclass(frozen=True)
class Progress:
    updating: bool
    observations: list[Observation]
    through_practice_date: date | None
    through_mission_id: UUID | None
    advice: PracticeAdvice | None
    tomorrow: date
    through_sequence: int | None = None


@dataclass(frozen=True)
class SavedProgress:
    mission_id: UUID
    day: date
    created_at: datetime
    observations: list[Observation]
    advice: PracticeAdvice | None


@dataclass(frozen=True)
class ProgressArchive:
    entries: list[SavedProgress]
    has_older: bool


def _sessions(items: list[Exercise]) -> int:
    return len({item.mission for item in items})


def _compare(
    before: list[Exercise], after: list[Exercise], up: Kind, down: Kind, band: TaskBand,
) -> list[Observation]:
    if min(len(before), len(after)) < 10 or min(_sessions(before), _sessions(after)) < 3:
        return []
    old = sum(e.first for e in before)
    new = sum(e.first for e in after)
    gap = new * len(before) - old * len(after)
    if abs(gap) * 5 < len(before) * len(after):
        return []
    return [Observation(
        kind=up if gap > 0 else down, operation=after[0].operation, topic_id=after[0].topic,
        count=new, total=len(after), sessions=_sessions(after),
        previous=old, previous_total=len(before), previous_sessions=_sessions(before),
        band=band,
    )]


def _error(item: Exercise) -> Kind | None:
    if item.first:
        return None
    answer, _, remainder = item.answer.partition("R")
    solution, _, expected = item.solution.partition("R")
    if answer == solution and remainder != expected:
        return "remainder"
    if remainder == expected and answer.isdecimal() and solution.isdecimal():
        gap = abs(int(answer) - int(solution))
        if gap == 1:
            return "offOne"
        if gap == 10:
            return "offTen"
    return None


def observations(items: list[Exercise]) -> list[Observation]:
    if not items:
        return []
    result: list[Observation] = []

    def add(kind: Kind, count: int, total: int, sample: list[Exercise],
            operation: Operation | None = None) -> None:
        result.append(Observation(kind=kind, count=count, total=total,
                                  sessions=_sessions(sample), operation=operation))

    solved = sum(item.solved for item in items)
    add("solved" if solved else "finished", solved or len(items), len(items), items)
    operations: dict[Operation | None, list[Exercise]] = defaultdict(list)
    bands: dict[tuple[Operation | None, PracticeTopic | None, TaskBand], list[Exercise]] = defaultdict(list)
    starts: dict[UUID, Exercise] = {}
    for item in items:
        operations[item.operation].append(item)
        if item.blank_position == "result":
            band = task_band(item.operation, item.topic, item.layout, item.operands)
            if band is not None:
                bands[item.operation, item.topic, band].append(item)
        starts[item.mission] = item
    for operation, group in operations.items():
        first = sum(e.first for e in group)
        if first:
            add("first", first, len(group), group, operation)
        if first < len(group):
            add("help", len(group) - first, len(group), group, operation)
        errors: dict[Kind, list[Exercise]] = defaultdict(list)
        for exercise in group:
            error = _error(exercise)
            if error:
                errors[error].append(exercise)
        for kind, matches in errors.items():
            if len(matches) >= 3 and _sessions(matches) >= 2:
                add(kind, len(matches), len(group), matches, operation)

    for (_, _, band), group in bands.items():
        missions = list(dict.fromkeys(e.mission for e in group))
        earlier = set(missions[:len(missions) // 2])
        result.extend(_compare([e for e in group if e.mission in earlier],
                               [e for e in group if e.mission not in earlier], "improved", "declined", band))
        start = [e for e in group if e.position <= e.length // 2]
        end = [e for e in group if e.position > (e.length + 1) // 2]
        paired = {e.mission for e in start} & {e.mission for e in end}
        result.extend(_compare([e for e in start if e.mission in paired],
                               [e for e in end if e.mission in paired], "endingUp", "endingDown", band))

    days = sorted({item.day for item in items})
    streak = longest = 1
    for previous, current in zip(days, days[1:], strict=False):
        streak = streak + 1 if (current - previous).days == 1 else 1
        longest = max(streak, longest)
    add("days", len(days), longest, items)
    periods: dict[Kind, int] = defaultdict(int)
    for item in starts.values():
        periods["morning" if item.hour < 12 else "afternoon" if item.hour < 18 else "evening"] += 1
    for period, count in periods.items():
        add(period, count, len(starts), items)
    timed = [e for e in items if e.active_ms is not None]
    if timed:
        milliseconds = sum(e.active_ms for e in timed if e.active_ms is not None)
        add("seconds", (milliseconds + 500 * len(timed)) // (1000 * len(timed)), len(timed), timed)
    return result
