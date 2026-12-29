"""Use resolved practice to choose related questions within scheduled skills."""

from collections import Counter
from datetime import date

from app.core import lesson_policy as policy
from app.core.practice import CurriculumOutcome, Encounter
from app.services.curriculum_skills import Band, difficulty_band
from app.services.exercise_contracts import read_draft


def history_band(raw: str, *, curriculum: bool = False) -> Band | None:
    try:
        return difficulty_band(read_draft(raw), curriculum=curriculum)
    except ValueError:
        return None  # Older or unrelated exercise formats are not teaching evidence.


def difficulty_revisits(outcomes: tuple[tuple[str, CurriculumOutcome], ...]) -> Counter[Band]:
    revisits: Counter[Band] = Counter()
    cleared: set[Band] = set()
    for raw, outcome in outcomes:  # Newest first.
        band = history_band(raw, curriculum=True)
        if band is None or band in cleared:
            continue
        if outcome == "independent":
            cleared.add(band)
        else:
            revisits[band] += 1
    return revisits


def delayed_checks(history: tuple[Encounter, ...], day: date) -> dict[Band, int]:
    """A later encounter supersedes the earlier one, even if it needed help."""
    seen: set[Band] = set()
    due: dict[Band, int] = {}
    for row in history:
        age = (day - row.day).days
        # Submission order need not match practice-date order in saved history.
        if not 0 < age <= policy.DELAYED_HISTORY_DAYS:
            continue
        band = history_band(row.parameters, curriculum=True)
        if band is None or band in seen:
            continue
        seen.add(band)
        if row.outcome == "independent" and age >= policy.DELAYED_CHECK_DAYS:
            due[band] = age
    return due


def related_practice(revisits: Counter[Band]) -> set[Band]:
    related: set[Band] = set()
    for (skill, level, variant), count in revisits.items():
        if count < policy.REPEATED_DIFFICULTY:
            continue
        if skill == "division":
            related.add(("multiplication", level, variant))
        elif skill == "comparison":
            related.add((skill, max(1, level - 1), variant))
        else:
            # Keep the table or range but remove the larger factor, carry or exact boundary.
            related.add((skill, level, False))
    return related
