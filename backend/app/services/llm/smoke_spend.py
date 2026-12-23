import os
import pwd
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from app.services.llm.provider import ProviderUnavailable

_STATE_DIR = ".knowdom-smoke-spend"


class AlreadyReserved(ProviderUnavailable):
    """The caller must use another slot or stop before dispatch."""


class RequestBudget:
    """Reserve whole cents durably across retries, prompts, models and processes."""

    def __init__(self, ledger: str, cents: int) -> None:
        self.requests = 0
        self._ledger = ledger
        self._slots = iter(range(cents))

    def reserve(self, cents: int) -> None:
        for slot in self._slots:
            try:
                reserve_once(f"{self._ledger}-{slot}")
            except AlreadyReserved:
                continue
            cents -= 1
            if cents == 0:
                self.requests += 1
                return
        raise ProviderUnavailable("Worksheet budget exhausted.")


def _home_directory() -> Path:
    return Path(pwd.getpwuid(os.getuid()).pw_dir)


@contextmanager
def _directory(path: Path | str, *, parent: int | None = None) -> Iterator[int]:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
    try:
        yield fd
    finally:
        os.close(fd)


def reserve_once(marker: str) -> None:
    try:
        with _directory(_home_directory()) as home:
            try:
                os.mkdir(_STATE_DIR, mode=0o700, dir_fd=home)
            except FileExistsError:
                pass
            with _directory(_STATE_DIR, parent=home) as state:
                info = os.fstat(state)
                if info.st_uid != os.getuid() or info.st_mode & 0o077:
                    raise ProviderUnavailable("Hosted vision smoke spend state is not private.")
                try:
                    fd = os.open(
                        marker, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=state,
                    )
                except FileExistsError:
                    raise AlreadyReserved("Hosted vision smoke spend is already reserved.") from None
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
                os.fsync(state)
            os.fsync(home)
    except (OSError, KeyError):
        raise ProviderUnavailable("Hosted vision smoke could not persist its spend reservation.") from None
