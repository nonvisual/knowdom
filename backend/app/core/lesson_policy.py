"""Teaching rules for daily curriculum practice."""

from datetime import date, timedelta
from typing import Literal

from app.core.arithmetic import FocusTopic

# Focused skills share two thirds by default when both pools are available.
# Tune the proportion using the quota for the default 12-question round.
DAILY_LESSON_SIZE = 12
DAILY_LESSON_SIZES = (6, DAILY_LESSON_SIZE, 18)
DAILY_FOCUS_QUESTIONS = 8
DAILY_FRESHNESS_WINDOW = DAILY_LESSON_SIZE
RETRY_HISTORY_DAYS = 30
RETRY_HISTORY_LIMIT = 24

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
