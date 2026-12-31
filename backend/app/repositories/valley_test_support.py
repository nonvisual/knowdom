"""Postgres inspection and fault fixtures for the saved valley contract."""

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy import Connection, Engine, text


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
