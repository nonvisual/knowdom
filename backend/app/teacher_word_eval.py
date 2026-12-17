import json
import os
from dataclasses import dataclass
from time import monotonic
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from app.services.adaptive_practice import Contract
from app.services.llm.teacher import LocalTeacher, TeacherUnavailable

Locale = Literal["de", "en"]
Question = Literal["full_groups", "groups_needed", "left_over"]
Amount = Annotated[int, Field(ge=1, le=999)]
INTERPRET = (
    "Independently interpret the localized elementary arithmetic story. For a grouping story, return "
    "the total people, capacity per vehicle, and what is asked: full_groups, groups_needed, or left_over "
    "(people left without a full group). If any fact or requested quantity is missing or ambiguous, "
    "return null in meaning. Use null if the story is outside the stated language or not a grouping story. "
    "Do not give an arithmetic answer."
)
AUTHOR = (
    "Draft a short elementary-school grouping story in the stated language. Use the specified quantities, "
    "unit context (children and buses), and requested quantity. Return the story and its structured meaning. "
    "Do not give a solution, answer key, names or instructions."
)


class Meaning(Contract):
    total: Amount
    capacity: Amount
    requested: Question

    def exact(self) -> tuple[int, str]:
        whole, left = divmod(self.total, self.capacity)
        if self.requested == "left_over":
            return left, "people"
        return (whole + 1 if self.requested == "groups_needed" and left else whole), "vehicles"


class Interpretation(Contract):
    meaning: Meaning | None


class Draft(Contract):
    story: Annotated[str, StringConstraints(min_length=12, max_length=300)]
    meaning: Meaning


@dataclass(frozen=True)
class Case:
    locale: Locale
    story: str
    meaning: Meaning | None


def _meaning(total: int, capacity: int, requested: Question) -> Meaning:
    return Meaning(total=total, capacity=capacity, requested=requested)


_CASES = (
    Case("en", "There are 30 children and each bus seats 8. How many buses can be filled completely?",
         _meaning(30, 8, "full_groups")),
    Case("en", "There are 30 children and each bus seats 8. How many buses are needed for every child?",
         _meaning(30, 8, "groups_needed")),
    Case("en", "Each bus seats 8 children. How many buses are needed for the trip?", None),
    Case("de", "24 Kinder fahren mit. In jeden Bus passen 6 Kinder. Wie viele Busse sind ganz voll?",
         _meaning(24, 6, "full_groups")),
    Case("de", "24 Kinder fahren mit. In jeden Bus passen 6 Kinder. Wie viele Busse brauchen alle Kinder zusammen?",
         _meaning(24, 6, "groups_needed")),
    Case("de", "21 Kinder bilden volle Gruppen mit je 5 Kindern. Wie viele Kinder bleiben übrig?",
         _meaning(21, 5, "left_over")),
    Case("de", "In jeden Bus passen 6 Kinder. Einige Kinder kommen später. Wie viele Busse brauchen wir?", None),
)


def word_eval() -> None:
    teacher = LocalTeacher(os.environ, monotonic)
    examples: tuple[tuple[Locale, Question], ...] = (("de", "groups_needed"), ("en", "full_groups"))
    for locale, requested in examples:
        run = teacher.open()
        truth = _meaning(27, 8, requested)
        try:
            draft = run.ask("generator", AUTHOR, json.dumps({
                "locale": locale, "objective": truth.model_dump(),
            }), Draft)
            blind = run.ask("reviewer", INTERPRET, json.dumps({
                "locale": locale, "story": draft.story,
            }), Interpretation)
            matched = blind.meaning == draft.meaning == truth
        except TeacherUnavailable:
            matched = False
        print(json.dumps({"suite": "word-semantics-development.v1", "role": "workflow", "locale": locale,
                          "semantic_match": matched, "manifest": run.provenance}), flush=True)
    for language in ("de", "en"):
        run = teacher.open()
        valid = invalid = rejected = accepted = abstentions = failures = equal_answer_mismatches = 0
        for case in (case for case in _CASES if case.locale == language):
            valid += case.meaning is not None
            invalid += case.meaning is None
            try:
                found = run.ask("reviewer", INTERPRET, json.dumps({
                    "locale": case.locale, "story": case.story,
                }), Interpretation).meaning
            except TeacherUnavailable:
                failures += 1
                rejected += case.meaning is not None
                continue
            abstentions += found is None
            rejected += case.meaning is not None and found != case.meaning
            accepted += case.meaning is None and found is not None
            equal_answer_mismatches += bool(
                found and case.meaning and found != case.meaning and found.exact() == case.meaning.exact()
            )
        print(json.dumps({"suite": "word-semantics-development.v1", "role": "reviewer", "locale": language,
                          "valid": valid, "invalid": invalid, "false_rejects": rejected, "false_accepts": accepted,
                          "abstentions": abstentions, "failures": failures,
                          "same_answer_wrong_meaning": equal_answer_mismatches, "manifest": run.provenance}),
              flush=True)
