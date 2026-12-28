from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator

from app.repositories.practice_routine import PracticeRoutine

Weekday = Annotated[StrictInt, Field(ge=1, le=7)]


class RoutinePreferences(BaseModel):
    model_config = ConfigDict(extra="forbid")
    weekdays: tuple[Weekday, ...] = Field(min_length=1, max_length=7)
    minutes: StrictInt = Field(json_schema_extra={"enum": [5, 10, 15]})

    @field_validator("weekdays")
    @classmethod
    def canonical_weekdays(cls, weekdays: tuple[int, ...]) -> tuple[int, ...]:
        if len(set(weekdays)) != len(weekdays):
            raise ValueError("Choose each weekday only once.")
        return tuple(sorted(weekdays))

    @field_validator("minutes")
    @classmethod
    def allowed_minutes(cls, minutes: int) -> int:
        if minutes not in (5, 10, 15):
            raise ValueError("Choose 5, 10 or 15 minutes.")
        return minutes

    def as_routine(self) -> PracticeRoutine:
        return PracticeRoutine(self.weekdays, self.minutes)
