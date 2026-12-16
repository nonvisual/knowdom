from collections.abc import Mapping

from sqlalchemy import Engine

from app.core.practice_advice import recommend
from app.core.progress import observations
from app.determinism import Clock
from app.repositories import progress
from app.services.llm.summary import prioritize


def refresh(engine: Engine, clock: Clock, env: Mapping[str, str]) -> bool:
    now = clock()
    with engine.begin() as connection:
        job = progress.claim(connection, now)
        if job is None:
            return False
        items = progress.exercises(connection, job, now)
        advice = recommend(job.day, progress.practice_attempts(connection, job, now)) if job.advice_eligible else None
    facts = prioritize(observations(items), job.locale, env)
    with engine.begin() as connection:
        progress.save(connection, job, facts, advice, clock())
    return True
