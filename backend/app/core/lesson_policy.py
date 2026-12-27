"""Teaching rules for daily multiplication and division practice."""

# A single worksheet topic gets 8 questions; the other topic gets the
# remaining 4. Both topics or no focus use the regular alternating mix.
DAILY_LESSON_SIZE = 12
DAILY_FOCUS_QUESTIONS = 8
DAILY_FRESHNESS_WINDOW = DAILY_LESSON_SIZE

DAILY_TABLES = range(2, 10)
DAILY_EASY_GROUPS = range(3, 11)
DAILY_HARDER_GROUPS = range(11, 20)

# Begin each worked split with a familiar anchor fact.
DAILY_SPLIT_ANCHOR = 10
DAILY_FIVE_ANCHOR = 5
DAILY_TWO_ANCHOR = 2
