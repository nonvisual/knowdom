"""Use resolved practice to choose related questions within scheduled skills."""

from collections import Counter
from dataclasses import dataclass
from datetime import date

from app.core import lesson_policy as policy
from app.core.curriculum import SkillId
from app.core.practice import CurriculumOutcome, Encounter
from app.services.curriculum_skills import Band, difficulty_band
from app.services.exercise_contracts import read_draft
from app.services.mental_progression import Regrouping


@dataclass(frozen=True)
class MentalEvidence:
    level: int
    independent: bool
    familiar_level: int | None = None


def mental_evidence(
    outcomes: tuple[tuple[str, CurriculumOutcome], ...], mistakes: tuple[str, ...],
) -> dict[SkillId, MentalEvidence]:
    """Keep the latest outcome and one earlier success to anchor an easier step."""
    evidence: dict[SkillId, MentalEvidence] = {}
    recent = (*outcomes, *((raw, "retry") for raw in mistakes))
    for raw, outcome in recent:
        band = history_band(raw, curriculum=True)
        if band is None:
            continue
        skill, magnitude, regrouping = band
        if not isinstance(regrouping, Regrouping):
            continue
        level = regrouping.level(magnitude)
        last = evidence.get(skill)
        if last is None:
            independent = outcome == "independent"
            evidence[skill] = MentalEvidence(level, independent, level if independent else None)
        elif last.familiar_level is None and outcome == "independent":
            evidence[skill] = MentalEvidence(last.level, last.independent, level)
    return evidence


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
        if count < policy.REPEATED_DIFFICULTY or isinstance(variant, Regrouping):
            # Mental arithmetic takes an easier rung after difficulty instead
            # of dropping only the ones carry while leaving other carries.
            continue
        if skill == "division":
            related.add(("multiplication", level, variant))
        elif skill == "comparison":
            related.add((skill, max(1, level - 1), variant))
        else:
            # Keep the table or range but remove the larger factor or exact boundary.
            related.add((skill, level, False))
    return related
