from os import environ
from uuid import UUID


def trial_family() -> UUID | None:
    if environ.get("KNOWDOM_AI_TEACHER") != "1" or environ.get("KNOWDOM_SYNTHETIC_ONBOARDING") != "1":
        return None
    try:
        family = UUID(environ.get("KNOWDOM_TEACHER_SYNTHETIC_FAMILY", ""))
    except ValueError:
        return None
    return family if family.int else None
