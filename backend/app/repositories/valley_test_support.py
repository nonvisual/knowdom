"""Postgres inspection and fault fixtures for the saved valley contract."""

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy import Connection, Engine, text


def seed_prior_valley(connection: Connection, kid: UUID) -> None:
    """A synthetic 0034 save with a paid roof, a friend and two pending projects."""
    connection.execute(text("""
        UPDATE public.kids SET valley = CAST(:legacy AS jsonb) WHERE id = :kid
    """), {"kid": kid, "legacy": """{
        "styles":{"garden":{"level":2,"finish":"grove","finishes":["original","grove"]}},
        "beds":{"fox":{"name":"clover","growth":10,"toys":["ball"]}},
        "study":{"target":"invention","due_turn":2},"research_cycle":1,
        "crop":{"target":"berries","due_turn":2},"garden_cycle":3
    }"""})


@contextmanager
def reject_valley_request(engine: Engine) -> Iterator[None]:
    with engine.begin() as connection:
        connection.exec_driver_sql("""
            CREATE FUNCTION public.reject_test_valley_request() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                RAISE EXCEPTION 'synthetic write failure after debit and saved state';
            END $$;
            CREATE TRIGGER reject_test_valley_request BEFORE INSERT ON public.valley_request
            FOR EACH ROW EXECUTE FUNCTION public.reject_test_valley_request()
        """)
    try:
        yield
    finally:
        with engine.begin() as connection:
            connection.exec_driver_sql("DROP TRIGGER reject_test_valley_request ON public.valley_request")
            connection.exec_driver_sql("DROP FUNCTION public.reject_test_valley_request()")


def has_requests(connection: Connection, family: UUID) -> bool:
    return bool(connection.scalar(text("SELECT 1 FROM public.valley_request WHERE family_id = :family"),
                                  {"family": family}))
