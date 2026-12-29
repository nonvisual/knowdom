"""Postgres inspection and fault fixtures for economy integration proofs."""

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy import Connection, Engine, text

type Rows = tuple[tuple[object, ...], ...]


def ledger_snapshot(connection: Connection, family: UUID) -> tuple[Rows, Rows]:
    args = {"family": family}
    entries = connection.execute(
        text("SELECT * FROM public.economy_entry WHERE family_id = :family ORDER BY id"), args,
    )
    requests = connection.execute(
        text("SELECT * FROM public.economy_request WHERE family_id = :family ORDER BY request_key"), args,
    )
    return tuple(tuple(entry) for entry in entries), tuple(tuple(request) for request in requests)


@contextmanager
def reject_flower_goal_clear(engine: Engine) -> Iterator[None]:
    with engine.begin() as connection:
        connection.exec_driver_sql("""
            CREATE FUNCTION public.reject_test_goal_clear() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                RAISE EXCEPTION 'synthetic write failure after the purchase and request insert';
            END $$;
            CREATE TRIGGER reject_test_goal_clear BEFORE UPDATE OF kingdom_goal ON public.kids
            FOR EACH ROW WHEN (OLD.kingdom_goal = 'flowers' AND NEW.kingdom_goal IS NULL)
            EXECUTE FUNCTION public.reject_test_goal_clear()
        """)
    try:
        yield
    finally:
        with engine.begin() as connection:
            connection.exec_driver_sql("DROP TRIGGER reject_test_goal_clear ON public.kids")
            connection.exec_driver_sql("DROP FUNCTION public.reject_test_goal_clear()")


def request_exists(connection: Connection, key: UUID) -> bool:
    return bool(connection.scalar(text("""
        SELECT EXISTS (SELECT FROM public.economy_request WHERE request_key = :key)
    """), {"key": str(key)}))


def backend_pid(connection: Connection) -> int:
    pid: int = connection.execute(text("SELECT pg_backend_pid()")).scalar_one()
    return pid


def is_blocking(connection: Connection, pid: int) -> bool:
    return bool(connection.scalar(text("""
        SELECT EXISTS (SELECT FROM pg_stat_activity WHERE :pid = ANY(pg_blocking_pids(pid)))
    """), {"pid": pid}))


def family_record_counts(connection: Connection, family: UUID) -> tuple[int, int, int]:
    kids, entries, requests = connection.execute(text("""
        SELECT (SELECT count(*) FROM public.kids WHERE family_id = :family),
               (SELECT count(*) FROM public.economy_entry WHERE family_id = :family),
               (SELECT count(*) FROM public.economy_request WHERE family_id = :family)
    """), {"family": family}).one()
    return kids, entries, requests


def mission_basis(connection: Connection, family: UUID, kid: UUID, mission: UUID) -> str | None:
    basis: str | None = connection.scalar(text("""
        SELECT basis FROM public.economy_entry
        WHERE family_id = :family AND kid_id = :kid AND cause_type = 'mission_complete' AND cause_id = :mission
    """), {"family": family, "kid": kid, "mission": mission})
    return basis
