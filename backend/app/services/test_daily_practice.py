from collections import Counter

import pytest

from app.core import lesson_policy
from app.core.arithmetic import FocusTopic
from app.core.numeric_grading import DIVISION_ANSWER, INTEGER_ANSWER
from app.core.practice import CurriculumOutcome
from app.services import daily_practice
from app.services.daily_practice import daily_exercises, daily_help
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.verification.arithmetic import VerifiedArithmetic, verify
from app.taxonomy.catalog import Taxonomy, load_taxonomy


def test_f020_fortnight_from_empty_with_daily_recovery_and_fresh_checks() -> None:
    history: tuple[str, ...] = ()
    recent: list[set[tuple[int, int]]] = []
    for day in range(14):
        lesson = daily_exercises(seed=str(day), previous=history)
        assert len(lesson) == 12
        assert lesson[0].draft.operation == "multiplication"
        assert max(lesson[0].draft.operands) <= 10
        today: set[tuple[int, int]] = set()
        methods: list[tuple[str, bool]] = []
        for item in lesson:
            draft = item.draft
            assert draft.layout == "inline" and draft.blank_position == "result"
            a, b = draft.operands
            if draft.operation == "division":
                assert item.topic_id == "A3" and item.rule_version == DIVISION_ANSWER.version
                assert a % b == 0 and item.answer == f"{a // b}R0"
                a = a // b
            else:
                assert draft.operation == "multiplication" and item.topic_id == "A2"
                assert item.rule_version == INTEGER_ANSWER.version and item.answer == a * b
            family = min(a, b), max(a, b)
            assert 2 <= family[0] <= 9 and 3 <= family[1] <= 19
            assert family not in today and all(family not in past for past in recent[-5:])
            today.add(family)
            methods.append((draft.operation, max(a, b) > 10))
            hint, rest, worked = daily_help(draft)
            assert all(x * y == z for x, y, z in (hint, rest, worked))
            assert hint[0] == rest[0] == worked[0]
            assert hint[1] + rest[1] == worked[1]
            assert hint[2] + rest[2] == worked[2] == a * b
            assert sorted(worked[:2]) == sorted((a, b))
            assert hint[1] in (1, 2, 5, 10) and hint[2] < worked[2]
            if draft.operation == "division":
                assert hint[1] != a and hint[2] != a
        assert len(set(methods)) == 4 and methods[:4] == methods[4:8] == methods[8:]
        recent.append(today)
        history = tuple(item.draft.model_dump_json() for item in reversed(lesson)) + history


def test_f020_retry_and_reversed_pattern() -> None:
    lesson = daily_exercises(seed="retry")
    assert lesson == daily_exercises(seed="retry")
    assert lesson != daily_exercises(seed="other")
    assert daily_exercises(seed="retry", count=1) == lesson[:1]
    left, right = lesson[2].draft.operands
    assert left > 10 > right and lesson[2].answer == left * right
    assert daily_help(lesson[2].draft)[0] == (right, 10, right * 10)


@pytest.mark.parametrize("focus", ["multiplication", "division"])
def test_worksheet_focus_keeps_four_review_questions_and_a_familiar_start(focus: FocusTopic) -> None:
    seed = "2026-09-02"
    normal = daily_exercises(seed=seed)
    lesson = daily_exercises(seed=seed, focus=(focus,))
    counts = Counter(item.draft.operation for item in lesson)
    assert counts[focus] == 8 and sorted(counts.values()) == [4, 8]
    assert lesson[:2] == normal[:2]
    assert lesson == daily_exercises(seed=seed, focus=(focus,))
    catalog = load_taxonomy("DE-BB", "taxonomy/v0.1")
    families: set[tuple[int, int]] = set()
    for item in lesson:
        assert item == verify(item.draft, catalog)
        table, groups, _ = daily_help(item.draft)[2]
        families.add((min(table, groups), max(table, groups)))
    assert len(families) == 12


def test_both_worksheet_topics_keep_the_default_lesson() -> None:
    assert daily_exercises(seed="both", focus=("multiplication", "division")) == daily_exercises(seed="both")


@pytest.mark.parametrize("quota", [1, 5, 11])
def test_daily_focus_quota_can_be_tuned(monkeypatch: pytest.MonkeyPatch, quota: int) -> None:
    monkeypatch.setattr(lesson_policy, "DAILY_FOCUS_QUESTIONS", quota)
    lesson = daily_exercises(seed="tuned", focus=("division",))
    assert sum(item.draft.operation == "division" for item in lesson) == quota


def test_f012_optional_round_prefers_the_struggling_skill_with_fresh_families() -> None:
    missed = ArithmeticDraft(layout="inline", operation="multiplication", operands=(9, 2), topic_id="A2")
    other = ArithmeticDraft(layout="inline", operation="addition", operands=(7, 8), topic_id="A2")
    recent = (missed.model_dump_json(),)
    mistakes = (other.model_dump_json(), *recent)
    normal = daily_exercises(seed="extra", previous=recent)
    adapted = daily_exercises(seed="extra", previous=recent, mistakes=mistakes)
    assert adapted == daily_exercises(seed="extra", previous=recent, mistakes=mistakes)
    assert normal != adapted
    catalog = load_taxonomy("DE-BB", "taxonomy/v0.1")
    for candidate in adapted[::4]:
        assert candidate.draft.operands[0] == 2
        assert candidate.draft.normalized_operands != missed.normalized_operands
        assert candidate == verify(candidate.draft, catalog)


def test_f012_optional_rounds_reuse_older_facts_without_immediate_repetition() -> None:
    history: tuple[str, ...] = ()
    prior: set[tuple[int, int]] = set()
    seen: set[tuple[int, int]] = set()
    reused = False
    for sequence in range(14):
        lesson = daily_exercises(seed=f"extra:{sequence}", previous=history, mistakes=history[:12])
        facts = [daily_help(item.draft)[2] for item in lesson]
        families = {(min(table, groups), max(table, groups)) for table, groups, _ in facts}
        assert len(families) == 12 and not prior & families
        reused |= bool(seen & families)
        seen |= families
        prior = families
        history = tuple(item.draft.model_dump_json() for item in reversed(lesson)) + history
    assert reused


def _division(dividend: int, divisor: int) -> str:
    return ArithmeticDraft(
        layout="inline", operation="division", operands=(dividend, divisor), topic_id="A3",
    ).model_dump_json()


@pytest.mark.parametrize("support", ("hint", "retry", "reveal"))
def test_tomorrow_favours_same_table_and_band_on_new_facts(support: CurriculumOutcome) -> None:
    easy, hard, other = _division(42, 7), _division(84, 7), _division(96, 8)
    previous = (easy, hard, other)
    a = daily_exercises(seed="tomorrow", previous=previous, outcomes=((easy, "independent"), (hard, support)))
    b = daily_exercises(seed="tomorrow", previous=previous, outcomes=((easy, "independent"), (other, support)))
    baseline = daily_exercises(seed="tomorrow", previous=previous)
    assert a != b and a != baseline and b != baseline
    for lesson, table in ((a, 7), (b, 8)):
        assert lesson[0].draft == baseline[0].draft
        assert lesson[1].draft == baseline[1].draft
        assert len(lesson) == 12
        assert all(item.draft.operands[1] == table for item in lesson[3::4])
        assert not {item.draft.model_dump_json() for item in lesson} & set(previous)


def test_tomorrow_later_independent_success_replaces_the_request_to_revisit() -> None:
    first, later = _division(84, 7), _division(91, 7)
    previous = (later, first)
    normal = daily_exercises(seed="tomorrow", previous=previous)
    assert daily_exercises(
        seed="tomorrow", previous=previous, outcomes=((later, "independent"), (first, "hint")),
    ) == normal
    assert daily_exercises(
        seed="tomorrow", previous=previous, outcomes=((later, "retry"), (first, "independent")),
    ) != normal


def test_tomorrow_falls_back_when_evidence_has_no_fresh_daily_variants() -> None:
    previous = tuple(_division(7 * groups, 7) for groups in range(11, 20))
    normal = daily_exercises(seed="tomorrow", previous=previous)
    column = ArithmeticDraft(
        layout="column", operation="multiplication", operands=(7, 18), topic_id="A6",
    ).model_dump_json()
    outcomes: tuple[tuple[str, CurriculumOutcome], ...] = (
        (previous[-1], "reveal"), (_division(85, 7), "hint"), (column, "retry"),
    )
    assert daily_exercises(seed="tomorrow", previous=previous, outcomes=outcomes) == normal


@pytest.mark.parametrize("count", [0, -1, 13, True])
def test_f020_reject_invalid_size(count: int) -> None:
    with pytest.raises(ValueError):
        daily_exercises(seed="bad", count=count)


def test_f020_invalid_inputs_and_unsupported_methods() -> None:
    with pytest.raises(ValueError):
        daily_exercises(seed=" ")
    with pytest.raises(ValueError):
        daily_exercises(seed="bad", previous=("{}",))
    for draft in (
        ArithmeticDraft(layout="inline", operation="division", operands=(85, 7), topic_id="A3"),
        ArithmeticDraft(layout="inline", operation="addition", operands=(7, 8), topic_id="A2"),
        ArithmeticDraft(layout="inline", operation="multiplication", operands=(7, 20), topic_id="A2"),
        ArithmeticDraft(layout="column", operation="multiplication", operands=(7, 8), topic_id="A6"),
    ):
        with pytest.raises(ValueError):
            daily_help(draft)


def test_f020_no_question_without_checked_support(monkeypatch: pytest.MonkeyPatch) -> None:
    def reject_support(draft: ArithmeticDraft, catalog: Taxonomy) -> VerifiedArithmetic:
        if draft.operation == "multiplication" and draft.operands[1] in (1, 2, 5, 10):
            raise ValueError("Unavailable multiplication facts.")
        return verify(draft, catalog)

    monkeypatch.setattr(daily_practice, "verify", reject_support)
    with pytest.raises(ValueError, match="No verified"):
        daily_exercises(seed="empty")
    with pytest.raises(ValueError, match="Unavailable"):
        daily_help(ArithmeticDraft(layout="inline", operation="division", operands=(84, 7), topic_id="A3"))
