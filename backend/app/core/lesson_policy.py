"""Teaching rules for daily curriculum practice."""

from datetime import date, timedelta
from typing import Literal

from app.core.arithmetic import FocusTopic

# Focused skills share 8 questions, leaving 4 for review when both pools
# are available. With no split, rotate across the available skills.
DAILY_LESSON_SIZE = 12
DAILY_FOCUS_QUESTIONS = 8
DAILY_FRESHNESS_WINDOW = DAILY_LESSON_SIZE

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
