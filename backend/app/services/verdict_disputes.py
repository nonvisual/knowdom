from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ValidationError
from sqlalchemy import Connection

from app.core.disputes import Disposition, Reason, classify
from app.repositories import verdict_disputes
from app.repositories.verdict_disputes import ReportableAttempt
from app.services.parent_auth import Principal
from app.taxonomy.catalog import NumericConstraints

MAX_OPEN_REPORTS = 3


class ReportRejected(Exception):
    def __init__(self, code: Literal["not_found", "dispute_limit"]) -> None:
        super().__init__(code)
        self.code = code


class FrozenRule(BaseModel):
    answer_key: str
    rule_version: str
    acceptance: NumericConstraints


def replay(attempt: ReportableAttempt, reason: Reason) -> Disposition:
    try:
        rule = FrozenRule.model_validate_json(attempt.snapshot)
    except ValidationError:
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
        raise ReportRejected("not_found")
    if attempt.dispute_id is not None:
        return attempt.dispute_id, False
    if verdict_disputes.open_count(connection, kid.id) >= MAX_OPEN_REPORTS:
        raise ReportRejected("dispute_limit")
    return verdict_disputes.save(connection, attempt_id, reason, replay(attempt, reason), now), True
