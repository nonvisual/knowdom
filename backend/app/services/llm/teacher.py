import json
from _thread import LockType
from collections.abc import Callable, Mapping
from datetime import datetime
from hashlib import sha256
from threading import Event, Lock, Thread
from typing import TypeVar
from uuid import uuid4

from pydantic import BaseModel

from app.services.llm.ollama import (
    PRACTICE_OPTIONS,
    LocalOllama,
    OllamaIdentity,
    OllamaIdentityChanged,
    OllamaStructured,
    practice_clients,
)
from app.services.llm.ollama_inventory import local_instances
from app.services.llm.provider import ProviderUnavailable, TransientProviderError
from app.services.llm.trace import emit

Response = TypeVar("Response", bound=BaseModel)
Result = TypeVar("Result")
_PREPARATION_SECONDS = 85


class TeacherUnavailable(Exception):
    pass


class LocalTeacher:
    def __init__(
        self, env: Mapping[str, str], clock: Callable[[], float], *, wall_clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._clock = clock
        self._wall_clock = wall_clock
        self._transport = Lock()
        self._clients = practice_clients(env)
        self._vision = LocalOllama(env)
        if len({self._vision.port, *(client.port for client in self._clients.values())}) != 4:
            raise ValueError("Vision, teacher, generator and reviewer require distinct local Ollama ports.")

    def open(self, *, buffered: bool = False) -> "TeacherRun":
        return TeacherRun(self._clients, self._vision, self._transport, self._clock, wall_clock=self._wall_clock,
                          buffered=buffered)


class TeacherRun:
    def __init__(
        self, clients: dict[str, OllamaStructured], vision: LocalOllama, transport: LockType,
        clock: Callable[[], float], *,
        wall_clock: Callable[[], datetime] | None = None,
        buffered: bool = False,
    ) -> None:
        self.trace = uuid4().hex
        self._clients = clients
        self._vision = vision
        self._transport = transport
        self._clock = clock
        self._wall_clock = wall_clock
        self._deadline = clock() + _PREPARATION_SECONDS
        self._identities: dict[str, OllamaIdentity] = {}
        self._instances: tuple[int, ...] | None = None
        self._versions: set[str] = set()
        self._pinned_bundle: str | None = None
        self._attempts: dict[str, int] = {}
        self._events: list[tuple[str, str, dict[str, int | str | None], Callable[[], datetime] | None]] | None = (
            [] if buffered else None
        )

    @property
    def provenance(self) -> str:
        identity = self._pinned_bundle or json.dumps(sorted(self._versions))
        return "llm.v1." + sha256(identity.encode()).hexdigest()[:20]

    def pin_bundle(self, bundle: str) -> None:
        if self._pinned_bundle is not None and self._pinned_bundle != bundle:
            raise TeacherUnavailable("identity_changed")
        self._pinned_bundle = bundle

    def event(self, stage: str, outcome: str, **fields: int | str | None) -> None:
        if self._events is None:
            emit(self.trace, stage, outcome, clock=self._wall_clock, **fields)
        else:
            self._events.append((stage, outcome, fields, self._capture_clock()))

    def _capture_clock(self) -> Callable[[], datetime] | None:
        if self._wall_clock is None:
            return None
        now = self._wall_clock()
        return lambda: now

    def flush(self) -> None:
        for stage, outcome, fields, clock in self._events or ():
            emit(self.trace, stage, outcome, clock=clock, **fields)
        self._events = None

    def _remaining(self) -> float:
        remaining = self._deadline - self._clock()
        if remaining <= 0:
            raise TeacherUnavailable("deadline")
        return remaining

    def _bounded(self, operation: Callable[[], Result]) -> Result:
        self._remaining()
        if not self._transport.acquire(blocking=False):
            raise TeacherUnavailable("unavailable")
        finished = Event()
        result: list[Result] = []
        failures: list[Exception] = []

        def work() -> None:
            try:
                result.append(operation())
            except Exception as error:
                failures.append(error)
            finally:
                self._transport.release()
                finished.set()

        Thread(target=work, daemon=True).start()
        if not finished.wait(max(0, self._deadline - self._clock())):
            raise TeacherUnavailable("deadline")
        self._remaining()
        if failures:
            raise failures[0]
        return result[0]

    def _verify_instances(self) -> tuple[int, ...]:
        ports = (self._vision.port, *(client.port for client in self._clients.values()))
        snapshot = local_instances(ports, min(5, self._remaining()))
        if self._instances is not None and snapshot != self._instances:
            raise TeacherUnavailable("identity_changed")
        self._instances = snapshot
        return snapshot

    def _identify(self, role: str, client: LocalOllama) -> OllamaIdentity:
        identity = client.identity(self._remaining)
        if self._identities.setdefault(role, identity) != identity:
            raise TeacherUnavailable("identity_changed")
        return identity

    def observed_bundle(self) -> str:
        def observe() -> str:
            instances = self._verify_instances()
            identities = [self._identify(role, client) for role, client in
                          (("vision", self._vision), *self._clients.items())]
            self._verify_instances()
            return sha256(repr((instances, identities)).encode()).hexdigest()

        try:
            return self._bounded(observe)
        except (ValueError, ProviderUnavailable, TransientProviderError):
            raise TeacherUnavailable("unavailable") from None

    def ask(self, role: str, instructions: str, payload: str, schema: type[Response]) -> Response:
        start = self._clock()
        outcome = "unavailable"
        usage: dict[str, int | str | None] = {}
        version = sha256(json.dumps({
            "prompt": instructions, "schema": schema.model_json_schema(), "options": PRACTICE_OPTIONS,
        }, sort_keys=True).encode()).hexdigest()
        attempt = self._attempts.get(version, 0) + 1
        self._attempts[version] = attempt

        def complete() -> tuple[OllamaIdentity, str, dict[str, int | None]]:
            client = self._clients[role]
            self._verify_instances()
            identity = self._identify(role, client)
            result = client.complete(identity, instructions, payload, schema, self._remaining)
            self._verify_instances()
            return identity, result.message.content, result.usage()

        try:
            identity, content, metrics = self._bounded(complete)
            usage.update(model=identity.model, digest=identity.digest, runtime=identity.version)
            usage.update(metrics)
            outcome = "invalid_response"
            parsed = schema.model_validate_json(content)
            self._remaining()
            self._versions.add(f"{role}:{identity.digest}:{identity.version}:{version}")
            outcome = "ok"
            return parsed
        except TeacherUnavailable as error:
            outcome = str(error)
            raise
        except OllamaIdentityChanged:
            outcome = "identity_changed"
            raise TeacherUnavailable(outcome) from None
        except (ValueError, ProviderUnavailable, TransientProviderError):
            raise TeacherUnavailable(outcome) from None
        finally:
            self.event(role, outcome, duration_ms=int((self._clock() - start) * 1000),
                       contract=version, attempt=attempt, **usage)
