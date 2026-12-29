"""Teaching rules for daily curriculum practice."""

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

from app.core.arithmetic import FocusTopic

# Focused skills share two thirds by default when both pools are available.
# Tune the proportion using the quota for the default 12-question round.
DAILY_LESSON_SIZE = 12
DAILY_LESSON_SIZES = (6, DAILY_LESSON_SIZE, 18)
DAILY_FOCUS_QUESTIONS = 8
DAILY_FRESHNESS_WINDOW = DAILY_LESSON_SIZE
# Immediate support uses recent encounters. A separate lookback keeps a
# delayed check possible even after several full-length lessons.
RECENT_SUPPORT_LIMIT = 24
DELAYED_CHECK_DAYS = 3
DELAYED_HISTORY_DAYS = 30
DELAYED_HISTORY_LIMIT = DELAYED_HISTORY_DAYS * max(DAILY_LESSON_SIZES)
REPEATED_DIFFICULTY = 2
# Both evidence-based adventures use the same bounded history of resolved encounters.
SIDE_HISTORY_DAYS = 30
SIDE_HISTORY_LIMIT = 24


def side_history_cutoff(day: date) -> date:
    return day - timedelta(days=SIDE_HISTORY_DAYS)


DAILY_TABLES = range(2, 10)
DAILY_EASY_GROUPS = range(3, 11)
DAILY_HARDER_GROUPS = range(11, 20)

# Use shorter numbers on the first comparison, and targets near the start
# of a number line on the first neighbouring-multiples task.
DAILY_COMPARISON_EASY_DIGITS = (1, 2)
DAILY_COMPARISON_HARDER_DIGITS = (3, 4)
DAILY_NEIGHBOUR_EASY_INTERVALS = 4
DAILY_NUMBER_SAMPLE_SIZE = 24
DAILY_MENTAL_EASY_MAX = 100
DAILY_MENTAL_MAX = 1_000

DAILY_OPENING_SKILLS: tuple[FocusTopic, ...] = ("multiplication", "division")
TOPIC_PAUSE_DAYS = 14
TOPIC_RETURN_QUESTIONS = 1
TOPIC_RETURN_GROUPS = DAILY_EASY_GROUPS
TopicMode = Literal["normal", "paused", "return"]

PRACTICE_MINUTES = (5, 10, 15)
DEFAULT_PRACTICE_MINUTES = 10
MIN_PRACTICE_BUDGET = PRACTICE_MINUTES[0]
MAX_PRACTICE_BUDGET = 24 * 60
PLAN_HISTORY_SIZE = 3
UNFINISHED_FOR_SHORTER = 2
PlanReason = Literal["starting", "current", "within_limit", "unfinished"]


@dataclass(frozen=True)
class MainDay:
    day: date
    finished: bool


@dataclass(frozen=True)
class ShorterEvidence:
    unfinished: int
    considered: int
    latest_unfinished: date


@dataclass(frozen=True)
class PlanRecommendation:
    minutes: int
    choices: tuple[int, ...]
    reason: PlanReason
    evidence: ShorterEvidence | None = None


def recommend_plan(
    limit_minutes: int, current_minutes: int | None = None,
    history: tuple[MainDay, ...] = (), used_through: date | None = None,
) -> PlanRecommendation:
    """History is one started main per earlier Berlin day, newest first."""
    choices = tuple(minutes for minutes in PRACTICE_MINUTES if minutes <= limit_minutes)
    baseline = DEFAULT_PRACTICE_MINUTES if current_minutes is None else current_minutes
    minutes = max(choice for choice in choices if choice <= baseline)
    if current_minutes is not None and current_minutes > MIN_PRACTICE_BUDGET:
        shorter = PRACTICE_MINUTES[PRACTICE_MINUTES.index(current_minutes) - 1]
        recent = history[:PLAN_HISTORY_SIZE]
        unfinished = tuple(row.day for row in recent if not row.finished)
        if (shorter <= minutes and len(unfinished) >= UNFINISHED_FOR_SHORTER
                and (used_through is None or unfinished[0] > used_through)):
            return PlanRecommendation(
                shorter, choices, "unfinished", ShorterEvidence(len(unfinished), len(recent), unfinished[0]),
            )
    reason: PlanReason = "starting" if current_minutes is None else "current"
    return PlanRecommendation(minutes, choices, "within_limit" if minutes < baseline else reason)


def daily_focus_quota(lesson_size: int) -> int:
    if not 1 <= DAILY_FOCUS_QUESTIONS < DAILY_LESSON_SIZE:
        raise ValueError("The daily focus quota must leave questions for review.")
    scaled = (DAILY_FOCUS_QUESTIONS * lesson_size + DAILY_LESSON_SIZE // 2) // DAILY_LESSON_SIZE
    return max(1, min(scaled, lesson_size - 1))


def topic_returns_on(day: date) -> date:
    """The caller supplies the pause date in Berlin, not an elapsed duration."""
    return day + timedelta(days=TOPIC_PAUSE_DAYS)


def topic_mode(day: date, returns_on: date | None) -> TopicMode:
    if returns_on is None:
        return "normal"
    return "return" if day >= returns_on else "paused"


# Begin each worked split with a familiar anchor fact.
DAILY_SPLIT_ANCHOR = 10
DAILY_FIVE_ANCHOR = 5
DAILY_TWO_ANCHOR = 2
