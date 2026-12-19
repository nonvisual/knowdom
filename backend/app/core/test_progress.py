from dataclasses import replace
from datetime import date
from uuid import UUID

from app.core.arithmetic import (
    BlankPosition,
    Layout,
    Operation,
    PracticeTopic,
    answer_for,
    topic_for,
)
from app.core.progress import Exercise, observations
from app.core.progress_band import TaskBand


def _session(day: int, correct: int, length: int = 4) -> list[Exercise]:
    return [
        Exercise(UUID(int=day), date(2026, 12, day), 17, "addition", "A4", i, length,
                 "32" if i <= correct else "22", "32", i <= correct, i <= correct, None, "column", [15, 17])
        for i in range(1, length + 1)
    ]


def test_f003_sparse_evidence_and_recurring_errors() -> None:
    items = _session(1, 0)
    assert [o.kind for o in observations(items)] == ["finished", "help", "days", "afternoon"]
    mixed = _session(1, 3) + _session(2, 3)
    assert "offTen" not in {o.kind for o in observations(mixed)}
    facts = observations(mixed + [replace(_session(4, 0)[0], active_ms=7000)])
    by_kind = {o.kind: o for o in facts}
    assert by_kind["offTen"].count == 3
    assert by_kind["days"].count == 3 and by_kind["days"].total == 2
    assert by_kind["seconds"].count == 7 and by_kind["seconds"].total == 1


def test_f003_comparisons_need_comparable_samples_and_twenty_points() -> None:
    items = [e for day in range(1, 7) for e in _session(day, 4 if day <= 3 else 5, 5)]
    facts = {o.kind: o for o in observations(items)}
    assert facts["improved"].previous == 12 and facts["improved"].count == 15
    assert "endingDown" in facts
    assert "improved" not in {o.kind for o in observations(items[5:])}
    narrower = [replace(e, first=True, solved=True, answer="32") if i == 14 else e
                for i, e in enumerate(items)]
    assert "improved" not in {o.kind for o in observations(narrower)}
    split = [replace(e, topic="A2", layout="inline") if e.day.day <= 3 else e for e in items]
    assert "improved" not in {o.kind for o in observations(split)}
    shared = [replace(e, topic="A2", layout="inline", operation="addition" if e.day.day <= 3 else "subtraction",
                      operands=[17, 15]) for e in items]
    assert "improved" not in {o.kind for o in observations(shared)}


def test_f003_rates_can_move_opposite_to_counts_and_to_another_topic() -> None:
    items = [
        e for day, size in enumerate((10, 10, 10, 4, 3, 3), start=1)
        for column, mental in zip(_session(day, 5 if day <= 3 else size, size),
                                  _session(day, size if day <= 3 else 0, size), strict=True)
        for e in (column, replace(mental, topic="A2", layout="inline"))
    ]
    improved, declined = (o for o in observations(items) if o.kind in ("improved", "declined"))
    assert (improved.topic_id, improved.operation, improved.kind) == ("A4", "addition", "improved")
    assert (improved.previous, improved.previous_total, improved.count, improved.total) == (15, 30, 10, 10)
    assert (declined.topic_id, declined.operation, declined.kind) == ("A2", "addition", "declined")
    assert (declined.previous, declined.previous_total, declined.count, declined.total) == (30, 30, 0, 10)


def test_f003_missing_addends_count_but_do_not_create_result_blank_trends() -> None:
    items = [
        replace(e, topic="A2", layout="inline") for day in range(1, 7)
        for e in _session(day, 0 if day <= 3 else 4)
    ]
    assert any(o.kind == "improved" for o in observations(items))
    positions: tuple[BlankPosition, ...] = ("first_addend", "second_addend")
    for position in positions:
        mixed = [replace(e, blank_position=position) if e.day.day > 3 else e for e in items]
        facts = observations(mixed)
        assert not any(o.previous is not None for o in facts)
        assert facts[0].count == 12 and facts[0].total == 24


def _check_task_band(
    operation: Operation, earlier: list[int], matched: list[int], mismatched: list[int],
    expected: TaskBand, within: bool,
) -> None:
    def samples(later_operands: list[int] | None, later_layout: Layout | None = "column") -> list[Exercise]:
        items = []
        for day in range(1, 4 if within else 7):
            for item in _session(day, 0, 8 if within else 4):
                later = item.position > 4 if within else day > 3
                operands = later_operands if later else earlier
                layout = later_layout if later else "column"
                solution = answer_for(operation, tuple(operands or earlier))
                items.append(replace(
                    item, operation=operation, layout=layout, topic=topic_for(operation, "column"),
                    operands=operands, first=later, solved=later, answer=solution if later else "0",
                    solution=solution,
                ))
        return items

    trend = "endingUp" if within else "improved"
    positive, = [o for o in observations(samples(matched)) if o.previous is not None]
    assert (positive.kind, positive.band, positive.previous, positive.count) == (trend, expected, 0, 12)
    if operation == "division":
        assert not any(o.previous is not None for o in observations(samples(matched, "inline")))
    for negative in (samples(mismatched), samples(None), samples(matched, None)):
        assert not any(o.previous is not None for o in observations(negative))


def test_f003_only_matched_task_bands_can_show_a_rate_change() -> None:
    for within in (False, True):
        carry = TaskBand("column", (2, 2), "carry")
        for mismatch in ([24, 45], [28, 47, 21], [128, 47]):
            _check_task_band("addition", [28, 47], [19, 53], mismatch, carry, within)
        _check_task_band("subtraction", [42, 17], [52, 18], [47, 12], TaskBand("column", (2, 2), "borrow"), within)
        for mismatch in ([63, 7], [78, 7]):
            _check_task_band("division", [64, 7], [58, 7], mismatch, TaskBand("column", (2, 1), "remainder", 1), within)


def test_f003_either_source_of_multiplication_regrouping_matches_the_same_band() -> None:
    digit_product_carry_only = [16, 12]
    partial_sum_carry_only = [22, 23]
    no_regroup = [11, 12]
    regroup = TaskBand("column", (2, 2), "regroup")
    for within in (False, True):
        _check_task_band("multiplication", digit_product_carry_only, partial_sum_carry_only, no_regroup, regroup, within)


def test_f003_errors_and_timing_observations_keep_their_own_evidence() -> None:
    assert observations([]) == []
    examples: list[tuple[Operation, PracticeTopic, str, str]] = [
        ("addition", "A4", "31", "32"),
        ("addition", "A4", "31", "32"),
        ("addition", "A4", "2", "32"),
        ("division", "A3", "4R2", "4R1"),
        ("division", "A3", "4R2", "4R1"),
        ("division", "A3", "3R2", "4R1"),
    ]
    items = [
        replace(e, hour=9 if day == 1 else 19, operation=operation, topic=topic,
                answer=answer, solution=solution, active_ms=1200 if day == 1 else None)
        for day in (1, 2)
        for e, (operation, topic, answer, solution) in zip(_session(day, 0, len(examples)), examples, strict=True)
    ]
    facts = {o.kind: o for o in observations(items)}
    assert (facts["offOne"].count, facts["offOne"].total, facts["offOne"].sessions) == (4, 6, 2)
    assert (facts["remainder"].count, facts["remainder"].total, facts["remainder"].sessions) == (4, 6, 2)
    assert facts["morning"].count == facts["evening"].count == 1
    assert (facts["seconds"].count, facts["seconds"].total, facts["seconds"].sessions) == (1, 6, 1)
