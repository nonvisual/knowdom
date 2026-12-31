from datetime import datetime
from typing import Final
from uuid import UUID

from pydantic import BaseModel, ValidationError
from sqlalchemy import Connection

from app.core.arithmetic import SPLIT_DIVISION_LAYOUT
from app.core.disputes import Disposition, Reason, classify
from app.core.numeric_grading import SPLIT_DIVISION_RULE
from app.repositories import verdict_disputes
from app.repositories.verdict_disputes import ReportableAttempt
from app.services.parent_auth import Principal
from app.taxonomy.catalog import NumericConstraints


class ReportRejected(Exception):
    code: Final = "not_found"


class FrozenRule(BaseModel):
    answer_key: str
    rule_version: str
    acceptance: NumericConstraints


class _DisputedRule(FrozenRule):
    parameters: dict[str, object] | None = None


def replay(attempt: ReportableAttempt, reason: Reason) -> Disposition:
    try:
        rule = _DisputedRule.model_validate_json(attempt.snapshot)
    except ValidationError:
        return "maintainer_review"
    split_layout = (rule.parameters or {}).get("layout") == SPLIT_DIVISION_LAYOUT
    if split_layout != (rule.rule_version == SPLIT_DIVISION_RULE):
        return "maintainer_review"
    return classify(
        reason, attempt.verdict, attempt.answer, rule.answer_key, rule.rule_version,
        rule.acceptance.acceptance_mode, rule.acceptance.units,
    )


def file_report(
    connection: Connection, kid: Principal, mission: UUID, attempt_id: UUID, reason: Reason, now: datetime,
) -> tuple[UUID, bool]:
    attempt = verdict_disputes.attempt(connection, kid.family_id, kid.id, mission, attempt_id)
    if attempt is None:
        raise ReportRejected
    if attempt.dispute_id is not None:
        return attempt.dispute_id, False
    return verdict_disputes.save(connection, attempt_id, reason, replay(attempt, reason), now), True
