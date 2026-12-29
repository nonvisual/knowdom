from datetime import date

from app.core.lesson_policy import MainDay, ShorterEvidence, recommend_plan

TODAY = date(2026, 12, 12)


def _history(*outcomes: bool) -> tuple[MainDay, ...]:
    # Gaps are missed or unscheduled days, not unfinished missions.
    return tuple(MainDay(date(TODAY.year, TODAY.month, TODAY.day - 2 * index), outcome)
                 for index, outcome in enumerate(outcomes, 1))


def test_family_limit() -> None:
    for available, current, expected, choices, reason in (
        (7, None, 5, (5,), "within_limit"),
        (14, None, 10, (5, 10), "starting"),
        (30, None, 10, (5, 10, 15), "starting"),
        (20, 15, 15, (5, 10, 15), "current"),
        (13, 15, 10, (5, 10), "within_limit"),
        (10, 5, 5, (5, 10), "current"),
    ):
        proposed = recommend_plan(available, current)
        assert (proposed.minutes, proposed.choices, proposed.reason) == (expected, choices, reason)


def test_sparse_or_conflicting_history_does_not_shorten() -> None:
    for outcomes in ((), (False,), (False, True), (True, False, True, False, False)):
        proposal = recommend_plan(20, 15, _history(*outcomes))
        assert proposal.minutes == 15
        assert proposal.evidence is None


def test_two_unfinished_missions_suffice() -> None:
    recent = _history(False, False)
    proposal = recommend_plan(20, 10, recent)
    assert proposal.minutes == 5
    assert proposal.evidence == ShorterEvidence(2, 2, recent[0].day)


def test_use_new_unfinished_evidence_once_and_stop_at_five() -> None:
    recent = _history(False, True, False)
    first = recommend_plan(20, 15, recent)
    assert first.minutes == 10
    assert first.evidence == ShorterEvidence(2, 3, recent[0].day)
    assert recommend_plan(20, 10, recent, recent[0].day).minutes == 10
    fresh = (MainDay(TODAY, False), *recent)
    proposal = recommend_plan(20, 10, fresh, recent[0].day)
    assert proposal.minutes == 5
    assert proposal.evidence == ShorterEvidence(2, 3, TODAY)
    assert recommend_plan(20, 5, fresh).evidence is None
    assert recommend_plan(5, 15, recent).reason == "within_limit"
