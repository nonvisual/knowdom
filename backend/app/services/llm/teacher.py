import json
from collections.abc import Callable, Mapping
from datetime import datetime
from hashlib import sha256
from typing import TypeVar
from uuid import uuid4

from pydantic import BaseModel

from app.services.llm.ollama import (
    PRACTICE_OPTIONS,
    LocalOllama,
    OllamaIdentity,
    OllamaStructured,
)
from app.services.llm.provider import ProviderUnavailable, TransientProviderError
from app.services.llm.trace import emit

Response = TypeVar("Response", bound=BaseModel)


class TeacherUnavailable(Exception):
    pass


class LocalTeacher:
    def __init__(
        self, env: Mapping[str, str], clock: Callable[[], float], *, wall_clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._clock = clock
        self._wall_clock = wall_clock
        self._clients = {
            role: OllamaStructured({
                "KNOWDOM_OLLAMA_PORT": env.get(f"KNOWDOM_{role.upper()}_PORT", port),
                "KNOWDOM_OLLAMA_MODEL": env.get(f"KNOWDOM_{role.upper()}_MODEL", "qwen3:4b-instruct-2507-q4_K_M"),
            })
            for role, port in (("teacher", "11435"), ("generator", "11436"), ("reviewer", "11437"))
        }
        vision = LocalOllama(env)
        if len({vision.port, *(client.port for client in self._clients.values())}) != 4:
            raise ValueError("Vision, teacher, generator and reviewer require distinct local Ollama ports.")

    def open(self) -> "TeacherRun":
        return TeacherRun(self._clients, self._clock, wall_clock=self._wall_clock)


class TeacherRun:
    def __init__(
        self, clients: dict[str, OllamaStructured], clock: Callable[[], float], *,
        wall_clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.trace = uuid4().hex
        self._clients = clients
        self._clock = clock
        self._wall_clock = wall_clock
        self._deadline = clock() + 85
        self._identities: dict[str, OllamaIdentity] = {}
        self._versions: set[str] = set()
        self._attempts: dict[str, int] = {}

    @property
    def provenance(self) -> str:
        return "llm.v1." + sha256(json.dumps(sorted(self._versions)).encode()).hexdigest()[:20]

    def event(self, stage: str, outcome: str, **fields: int | str | None) -> None:
        emit(self.trace, stage, outcome, clock=self._wall_clock, **fields)

    def ask(self, role: str, instructions: str, payload: str, schema: type[Response]) -> Response:
        start = self._clock()
        outcome = "unavailable"
        usage: dict[str, int | str | None] = {}
        version = sha256(json.dumps({
            "prompt": instructions, "schema": schema.model_json_schema(), "options": PRACTICE_OPTIONS,
        }, sort_keys=True).encode()).hexdigest()
        attempt = self._attempts.get(version, 0) + 1
        self._attempts[version] = attempt
        try:
            client = self._clients[role]
            remaining = int(self._deadline - start)
            if remaining < 1:
                outcome = "deadline"
                raise TeacherUnavailable(outcome)
            identity = client.identity()
            if self._identities.setdefault(role, identity) != identity:
                outcome = "identity_changed"
                raise TeacherUnavailable(outcome)
            usage.update(model=identity.model, digest=identity.digest, runtime=identity.version)
            result = client.complete(identity, instructions, payload, schema, min(30, remaining))
            usage.update(result.usage())
            if self._clock() >= self._deadline:
                outcome = "deadline"
                raise TeacherUnavailable(outcome)
            outcome = "invalid_response"
            parsed = schema.model_validate_json(result.message.content)
            self._versions.add(f"{role}:{identity.digest}:{identity.version}:{version}")
            outcome = "ok"
            return parsed
        except (ValueError, ProviderUnavailable, TransientProviderError):
            raise TeacherUnavailable(outcome) from None
        finally:
            self.event(role, outcome, duration_ms=int((self._clock() - start) * 1000),
                       contract=version, attempt=attempt, **usage)
