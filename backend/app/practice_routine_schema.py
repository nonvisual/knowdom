from datetime import date
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    field_validator,
    model_validator,
)

from app.core.lesson_policy import (
    MAX_PRACTICE_BUDGET,
    MIN_PRACTICE_BUDGET,
    PRACTICE_MINUTES,
    PlanReason,
    PlanRecommendation,
    ShorterEvidence,
)
from app.repositories.practice_routine import AcceptedPlan, PracticeRoutine

Weekday = Annotated[StrictInt, Field(ge=1, le=7)]
PracticeLimit = Annotated[StrictInt, Field(ge=MIN_PRACTICE_BUDGET, le=MAX_PRACTICE_BUDGET)]


class RoutinePreferences(BaseModel):
    model_config = ConfigDict(extra="forbid")
    weekdays: tuple[Weekday, ...] = Field(min_length=1, max_length=7)
    minutes: StrictInt = Field(json_schema_extra={"enum": list(PRACTICE_MINUTES)})

    @field_validator("weekdays")
    @classmethod
    def canonical_weekdays(cls, weekdays: tuple[int, ...]) -> tuple[int, ...]:
        if len(set(weekdays)) != len(weekdays):
            raise ValueError("Choose each weekday only once.")
        return tuple(sorted(weekdays))

    @field_validator("minutes")
    @classmethod
    def allowed_minutes(cls, minutes: int) -> int:
        if minutes not in PRACTICE_MINUTES:
            raise ValueError("Choose 5, 10 or 15 minutes.")
        return minutes

    def as_routine(self) -> PracticeRoutine:
        return PracticeRoutine(self.weekdays, self.minutes)


class PlanEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)
    unfinished: StrictInt
    considered: StrictInt
    latest_unfinished: date

    def as_evidence(self) -> ShorterEvidence:
        return ShorterEvidence(self.unfinished, self.considered, self.latest_unfinished)


class RecommendedPlan(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    minutes: StrictInt = Field(json_schema_extra={"enum": list(PRACTICE_MINUTES)})
    choices: tuple[StrictInt, ...]
    reason: PlanReason
    evidence: PlanEvidence | None


class PracticePlanView(BaseModel):
    routine: RoutinePreferences
    limit_minutes: PracticeLimit
    version: StrictInt
    recommendation: RecommendedPlan

    @classmethod
    def from_plan(
        cls, plan: AcceptedPlan, limit_minutes: int, recommendation: PlanRecommendation,
    ) -> "PracticePlanView":
        return cls(
            routine=RoutinePreferences(weekdays=plan.routine.weekdays, minutes=plan.routine.minutes),
            limit_minutes=limit_minutes, version=plan.version,
            recommendation=RecommendedPlan.model_validate(recommendation),
        )


class ConfirmPracticePlan(RoutinePreferences):
    limit_minutes: PracticeLimit
    version: Annotated[StrictInt, Field(ge=0)]
    evidence: PlanEvidence | None

    @model_validator(mode="after")
    def within_limit(self) -> "ConfirmPracticePlan":
        if self.minutes > self.limit_minutes:
            raise ValueError("The plan must fit within the family's time.")
        return self
