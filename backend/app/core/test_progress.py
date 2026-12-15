from dataclasses import replace
from datetime import date
from uuid import UUID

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
    split = [replace(e, topic="A1") if e.day.day <= 3 else e for e in items]
    assert "improved" not in {o.kind for o in observations(split)}
    shared = [replace(e, topic="A2", operation="addition" if e.day.day <= 3 else "subtraction")
              for e in items]
    assert "improved" not in {o.kind for o in observations(shared)}
