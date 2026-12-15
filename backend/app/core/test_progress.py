from dataclasses import replace
from datetime import date
from uuid import UUID

from app.core.arithmetic import Operation, PracticeTopic
from app.core.progress import Exercise, observations


def _session(day: int, correct: int, length: int = 4) -> list[Exercise]:
    return [
        Exercise(UUID(int=day), date(2026, 12, day), 17, "addition", "A4", i, length,
                 "32" if i <= correct else "22", "32", i <= correct, i <= correct, None)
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
    split = [replace(e, topic="A2") if e.day.day <= 3 else e for e in items]
    assert "improved" not in {o.kind for o in observations(split)}
    shared = [replace(e, topic="A2", operation="addition" if e.day.day <= 3 else "subtraction")
              for e in items]
    assert "improved" not in {o.kind for o in observations(shared)}


def test_f003_rates_can_move_opposite_to_counts_and_to_another_topic() -> None:
    items = [
        e for day, size in enumerate((10, 10, 10, 4, 3, 3), start=1)
        for column, mental in zip(_session(day, 5 if day <= 3 else size, size),
                                  _session(day, size if day <= 3 else 0, size), strict=True)
        for e in (column, replace(mental, topic="A2"))
    ]
    improved, declined = (o for o in observations(items) if o.kind in ("improved", "declined"))
    assert (improved.topic_id, improved.operation, improved.kind) == ("A4", "addition", "improved")
    assert (improved.previous, improved.previous_total, improved.count, improved.total) == (15, 30, 10, 10)
    assert (declined.topic_id, declined.operation, declined.kind) == ("A2", "addition", "declined")
    assert (declined.previous, declined.previous_total, declined.count, declined.total) == (30, 30, 0, 10)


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
