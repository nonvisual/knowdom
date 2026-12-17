import json
from collections import deque
from typing import TypeVar

import pytest
from pydantic import BaseModel

from app import teacher_word_eval
from app.services.llm.teacher import TeacherUnavailable

Response = TypeVar("Response", bound=BaseModel)


def _meaning(total: int, capacity: int, requested: str) -> dict[str, object]:
    return {"total": total, "capacity": capacity, "requested": requested}


@pytest.mark.parametrize("unavailable_role", [None, "generator", "reviewer"])
def test_f020_word_scorecard_blinds_reviewer_and_counts_meaning_not_answer(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], unavailable_role: str | None,
) -> None:
    de_draft = "27 Kinder fahren mit. In jeden Bus passen 8 Kinder. Wie viele Busse brauchen alle Kinder?"
    en_draft = "There are 27 children. Each bus seats 8. How many buses can be filled completely?"
    needed = _meaning(27, 8, "groups_needed")
    full = _meaning(27, 8, "full_groups")
    cases = deque([
        ("de", "24 Kinder fahren mit. In jeden Bus passen 6 Kinder. Wie viele Busse sind ganz voll?",
         _meaning(24, 6, "groups_needed")),
        ("de", "24 Kinder fahren mit. In jeden Bus passen 6 Kinder. Wie viele Busse brauchen alle Kinder zusammen?",
         _meaning(24, 6, "groups_needed")),
        ("de", "21 Kinder bilden volle Gruppen mit je 5 Kindern. Wie viele Kinder bleiben übrig?",
         _meaning(21, 5, "left_over")),
        ("de", "In jeden Bus passen 6 Kinder. Einige Kinder kommen später. Wie viele Busse brauchen wir?", None),
        ("en", "There are 30 children and each bus seats 8. How many buses can be filled completely?",
         _meaning(30, 8, "full_groups")),
        ("en", "There are 30 children and each bus seats 8. How many buses are needed for every child?",
         _meaning(30, 8, "groups_needed")),
        ("en", "Each bus seats 8 children. How many buses are needed for the trip?", _meaning(30, 8, "groups_needed")),
    ])
    opened = 0

    class Run:
        provenance = "synthetic-word-scorecard"

        def __init__(self, index: int) -> None:
            self.index = index

        def ask(self, role: str, instructions: str, payload: str, schema: type[Response]) -> Response:
            request = json.loads(payload)
            if role == "generator":
                assert self.index < 2 and schema is teacher_word_eval.Draft and instructions == teacher_word_eval.AUTHOR
                locale, story, objective = (("de", de_draft, needed), ("en", en_draft, full))[self.index]
                assert request == {"locale": locale, "objective": objective}
                if self.index == 0 and unavailable_role == "generator":
                    raise TeacherUnavailable("unavailable")
                return schema.model_validate({"story": story, "meaning": objective})
            assert role == "reviewer" and schema is teacher_word_eval.Interpretation
            assert instructions == teacher_word_eval.INTERPRET
            assert set(request) == {"locale", "story"}
            meaning: dict[str, object] | None
            if self.index < 2:
                locale, story = (("de", de_draft), ("en", en_draft))[self.index]
                assert request == {"locale": locale, "story": story}
                assert not (self.index == 0 and unavailable_role == "generator")
                if self.index == 0 and unavailable_role == "reviewer":
                    raise TeacherUnavailable("unavailable")
                meaning = full  # Only the English draft actually asks for full groups.
            else:
                locale, story, meaning = cases.popleft()
                assert request == {"locale": locale, "story": story}
                if story.endswith("for every child?") and unavailable_role == "reviewer":
                    raise TeacherUnavailable("unavailable")
            return schema.model_validate({"meaning": meaning})

    class Teacher:
        def __init__(self, *_args: object) -> None:
            pass

        def open(self) -> Run:
            nonlocal opened
            run = Run(opened)
            opened += 1
            return run

    monkeypatch.setattr(teacher_word_eval, "LocalTeacher", Teacher)
    teacher_word_eval.word_eval()
    de_workflow, en_workflow, de_score, en_score = map(json.loads, capsys.readouterr().out.splitlines())
    assert not cases and opened == 4
    common = {"suite": "word-semantics-development.v1", "manifest": Run.provenance}
    assert de_workflow == {**common, "role": "workflow", "locale": "de", "semantic_match": False}
    assert en_workflow == {**common, "role": "workflow", "locale": "en", "semantic_match": True}
    assert de_score == {**common, "role": "reviewer", "locale": "de", "valid": 3, "invalid": 1,
                        "false_rejects": 1, "false_accepts": 0, "abstentions": 1, "failures": 0,
                        "same_answer_wrong_meaning": 1}
    failure = int(unavailable_role == "reviewer")
    assert en_score == {**common, "role": "reviewer", "locale": "en", "valid": 2, "invalid": 1,
                        "false_rejects": failure, "false_accepts": 1, "abstentions": 0, "failures": failure,
                        "same_answer_wrong_meaning": 0}
