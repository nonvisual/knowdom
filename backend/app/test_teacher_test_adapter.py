import json
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from subprocess import CompletedProcess
from threading import Event
from time import monotonic

import pytest
from pydantic import BaseModel

from app.services.adaptive_practice import (
    DivisionReview,
    Drafts,
    HypothesisChoice,
    Plan,
    Review,
    SetReview,
    adaptive_block,
)
from app.services.llm import ollama, ollama_inventory, teacher
from app.services.llm.configuration import configured_model_provider
from app.services.llm.ollama_inventory import distinct_listeners
from app.services.llm.provider import (
    ExtractionScope,
    ModelProvider,
    ProviderUnavailable,
    SanitizedPage,
)
from app.services.llm.teacher import LocalTeacher, TeacherUnavailable
from app.services.llm.worksheet_rows import Transcription
from app.services.practice_plan import plan_block
from app.teacher_benchmark import DAY, KID, SOURCE
from app.teacher_test_adapter import FixtureTeacher

_MODEL = "qwen3:4b-instruct-2507-q4_K_M"
_PORTS = (11434, 11435, 11436, 11437)
_ROLES = {11435: "teacher", 11436: "generator", 11437: "reviewer"}
_SCHEMAS = {schema.__name__: schema for schema in (Plan, HypothesisChoice, Drafts, Review, DivisionReview, SetReview)}


def _inventory(pids: tuple[int | None, ...], reviewer: str = "ollama") -> str:
    return "".join(f"p{pid}\nc{reviewer if port == 11437 else 'ollama'}\nn127.0.0.1:{port}\n"
                   for port, pid in zip(_PORTS, pids, strict=True) if pid is not None)


@pytest.mark.parametrize("negative", ["duplicate", "proxy", "unknown", "wildcard"])
def test_f020_actual_listener_inventory_rejects_aliases_even_with_different_ports(negative: str) -> None:
    assert distinct_listeners(_inventory((110, 111, 112, 113)), _PORTS) == (110, 111, 112, 113)
    sample = _inventory((110, 111, 112, 112) if negative == "duplicate" else (110, 111, 112, 113),
                        "proxy" if negative == "proxy" else "ollama")
    if negative == "unknown":
        sample = sample.replace("n127.0.0.1:11437", "n127.0.0.1:11500")
    if negative == "wildcard":
        sample += "p119\ncollama\nn*:11437\n"
    with pytest.raises(ProviderUnavailable):
        distinct_listeners(sample, _PORTS)


@dataclass(slots=True)
class _WireResponse:
    wire: "Wire"
    status = 200
    length = 0

    def getheader(self, _name: str, _default: str) -> str:
        return "identity"

    def read(self, amount: int) -> bytes:
        return self.wire._reply(amount)


@dataclass(slots=True)
class _WireConnection:
    wire: "Wire"

    def request(self, method: str, path: str, body: bytes | None, headers: dict[str, str]) -> None:
        self.wire._record(method, path, body, headers)

    @contextmanager
    def getresponse(self) -> Iterator[_WireResponse]:
        yield _WireResponse(self.wire)

    def close(self) -> None:
        pass


class Wire:
    def __init__(self) -> None:
        self.fixture = FixtureTeacher()
        self.requests: list[tuple[int, str, str, bytes | None]] = []
        self.port = 0
        self.repair = False
        self.fault: str | None = None
        self.stall = Event()
        self.release = Event()
        self.unblocked = Event()
        self.instances = (110, 111, 112, 113)
        self.digest = "a" * 64
        self.offline: set[int] = set()
        self.inventories: list[str] = []

    def inventory(self, args: Sequence[str], **_kwargs: object) -> CompletedProcess[str]:
        assert args[0] == "lsof"
        sample = self.inventories.pop(0) if self.inventories else _inventory(tuple(
            None if port in self.offline else pid for port, pid in zip(_PORTS, self.instances, strict=True)
        ))
        return CompletedProcess(args, 0, stdout=sample)

    def _record(self, method: str, path: str, body: bytes | None, headers: dict[str, str]) -> None:
        assert headers == {"Content-Type": "application/json"}
        self.requests.append((self.port, method, path, body))

    def connection(self, host: str, port: int, *, timeout: float) -> _WireConnection:
        assert host == "127.0.0.1" and timeout > 0
        assert port not in self.offline
        self.port = port
        return _WireConnection(self)

    def _reply(self, amount: int) -> bytes:
        port, _, path, body = self.requests[-1]
        chats = [(p, raw) for p, _, endpoint, raw in self.requests if endpoint == "/api/chat"]
        if self.fault == ("chat" if path == "/api/chat" else "postflight" if chats else "preflight"):
            self.stall.set()
            try:
                assert self.release.wait(2)
            finally:
                self.unblocked.set()
        if path == "/api/tags":
            models = [] if self.fault == "missing" and port == 11437 else [{
                "name": ollama.DEFAULT_MODEL if port == 11434 else _MODEL,
                "digest": "b" * 64 if self.fault == "weights" and chats else self.digest,
            }]
            return json.dumps({"models": models}).encode()
        if path == "/api/version":
            return b'{"version":"0.40.22"}'
        if self.fault == "oversized" and port == 11437:
            return b"x" * amount
        assert body is not None
        request = json.loads(body)
        if port == 11434:
            assert request["model"] == ollama.DEFAULT_MODEL and request["format"] == Transcription.model_json_schema()
            return json.dumps({
                "model": ollama.DEFAULT_MODEL, "done": True, "done_reason": "stop",
                "message": {"role": "assistant", "content": json.dumps({"rows": [{
                    "kind": "arithmetic", "layout": "column", "printed_operator": "+",
                    "blank_position": "result", "operands": [47, 28],
                    "answer": "65", "mark": "incorrect",
                }], "issues": []})},
            }).encode()
        schema: type[BaseModel] = _SCHEMAS[request["format"]["title"]]
        system, user = request["messages"]
        assert request == {
            "model": _MODEL, "stream": False, "think": False, "format": schema.model_json_schema(),
            "options": ollama.PRACTICE_OPTIONS, "messages": [
                {"role": "system", "content": system["content"]}, {"role": "user", "content": user["content"]},
            ],
        }
        role = _ROLES[port]
        parsed = self.fixture.ask(role, system["content"], user["content"], schema)
        content = parsed.model_dump_json()
        if schema is Drafts and self.repair and sum(p == port for p, _ in chats) == 1:
            batch = Drafts.model_validate(parsed.model_dump())
            batch.operands[0] = [48, 6]
            content = batch.model_dump_json()
        if self.fault == "invalid" and port == 11437:
            content = '{"operations":["division"],"extra":"forged"}'
        if self.fault == "listener":
            self.instances = (110, 111, 112, 119)
        return json.dumps({
            "model": _MODEL, "done": True, "done_reason": "stop",
            "message": {"role": "assistant", "content": content},
        }).encode()


@pytest.fixture
def wire(monkeypatch: pytest.MonkeyPatch) -> Wire:
    transport = Wire()
    monkeypatch.setattr(ollama, "HTTPConnection", transport.connection)
    monkeypatch.setattr(ollama_inventory, "run", transport.inventory)
    return transport


def test_f020_wire_routes_repair_without_sending_producer_context_to_reviewer(wire: Wire) -> None:
    wire.repair = True
    baseline = plan_block(SOURCE, KID, DAY, 1, mission_type="fresh")
    batch = adaptive_block(LocalTeacher({}, monotonic).open(), SOURCE, DAY, (), (), (), baseline)
    assert len(batch.slots) == 12 and batch.items != baseline
    calls = [(port, json.loads(body)) for port, _, path, body in wire.requests if path == "/api/chat" and body]
    assert {port for port, _ in calls} == {11435, 11436, 11437}
    generator = [json.loads(body["messages"][1]["content"]) for port, body in calls if port == 11436]
    assert [len(call["slots"]) for call in generator] == [12, 1]
    assert generator[1]["previous_rejection"] == "invalid_division_parameters"
    reviewer = [body for port, body in calls if port == 11437]
    assert all(not {"exclusions", "observations", "previous_rejection", "answer"}.intersection(
        json.loads(body["messages"][1]["content"])[0] if body["format"]["title"] == "SetReview" else (),
    ) and "12R0" not in body["messages"][1]["content"] for body in reviewer)


def _trial_vision() -> ModelProvider:
    return configured_model_provider("ollama", {
        "KNOWDOM_AI_TEACHER": "1", "KNOWDOM_SYNTHETIC_ONBOARDING": "1",
        "KNOWDOM_TEACHER_SYNTHETIC_FAMILY": "positive-fixture-scope",
    })


_PAGE = SanitizedPage("image/png", Path("docs/fixtures/m1-a4-single-error/worksheet.png").read_bytes())
_SCOPE = ExtractionScope("DE-BB", "taxonomy/v0.1", {"A4": "Schriftliche Addition"})


@pytest.mark.parametrize("port", list(_ROLES))
def test_f027_practice_listener_absent_does_not_block_trial_vision(wire: Wire, port: int) -> None:
    wire.offline.add(port)
    draft = _trial_vision().vision_extractor(_PAGE, received_sha256="b" * 64, scope=_SCOPE)
    assert len(draft.items) == 1
    assert {port for port, _, _, _ in wire.requests} == {11434}
    assert sum(path == "/api/chat" for _, _, path, _ in wire.requests) == 2
    with pytest.raises(TeacherUnavailable, match="unavailable"):
        LocalTeacher({}, monotonic).open().observed_bundle()


def test_f027_trial_vision_survives_practice_listener_departure_and_return(wire: Wire) -> None:
    wire.inventories = [
        _inventory((110, 111, 112, 113)),
        _inventory((110, 111, None, 113)),
        _inventory((110, 111, 119, 113)),
    ]
    draft = _trial_vision().vision_extractor(_PAGE, received_sha256="b" * 64, scope=_SCOPE)
    assert len(draft.items) == 1 and not wire.inventories
    assert [port for port, _, path, _ in wire.requests if path == "/api/chat"] == [11434, 11434]


@pytest.mark.parametrize("sample", [
    _inventory((110, 111, None, 110)),
    _inventory((None, 111, None, 113)),
    _inventory((110, 111, None, 113)).replace("collama", "cproxy", 1),
    _inventory((110, 111, None, 113)) + "p119\ncollama\nn*:11434\n",
    _inventory((110, 111, None, 113), "proxy"),
    _inventory((110, 111, None, None)) + "p119\ncollama\nn*:11437\n",
])
def test_f027_untrusted_vision_inventory_never_receives_trial_image(wire: Wire, sample: str) -> None:
    wire.inventories = [sample]
    with pytest.raises(ProviderUnavailable):
        _trial_vision().vision_extractor(_PAGE, received_sha256="b" * 64, scope=_SCOPE)
    assert not wire.requests


@pytest.mark.parametrize(("phase", "chat_count"), [("reread", 1), ("postflight", 2), ("weights", 2)])
def test_f027_vision_drift_rejects_the_draft_during_practice_outage(
    wire: Wire, phase: str, chat_count: int,
) -> None:
    healthy = _inventory((110, 111, None, 113))
    changed = _inventory((119, 111, None, 113))
    if phase == "weights":
        wire.fault = "weights"
    wire.inventories = {
        "reread": [healthy, changed],
        "postflight": [healthy, healthy, changed],
        "weights": [healthy, healthy, healthy],
    }[phase]
    with pytest.raises(ollama.OllamaIdentityChanged):
        _trial_vision().vision_extractor(_PAGE, received_sha256="b" * 64, scope=_SCOPE)
    assert sum(path == "/api/chat" for _, _, path, _ in wire.requests) == chat_count


@pytest.mark.parametrize("fault", ["missing", "oversized", "invalid", "weights", "listener"])
def test_f020_role_faults_publish_only_the_complete_verified_recipe(wire: Wire, fault: str) -> None:
    wire.fault = fault
    baseline = plan_block(SOURCE, KID, DAY, 1, mission_type="fresh")
    batch = adaptive_block(LocalTeacher({}, monotonic).open(), SOURCE, DAY, (), (), (), baseline)
    assert batch.items == baseline and not batch.slots
    if fault == "missing":
        assert not any(port == 11437 and path == "/api/chat" for port, _, path, _ in wire.requests)


@pytest.mark.parametrize(("phase", "chat_count"), [("preflight", 0), ("chat", 1), ("postflight", 1)])
def test_f020_stalled_transport_cannot_hold_start_past_its_one_deadline(
    wire: Wire, monkeypatch: pytest.MonkeyPatch, phase: str, chat_count: int,
) -> None:
    monkeypatch.setattr(teacher, "_PREPARATION_SECONDS", 0.18)
    wire.fault = phase
    local = LocalTeacher({}, monotonic)
    baseline = plan_block(SOURCE, KID, DAY, 1, mission_type="fresh")
    before = monotonic()
    try:
        batch = adaptive_block(local.open(), SOURCE, DAY, (), (), (), baseline)
        assert batch.items == baseline and batch.fallback == "deadline" and wire.stall.is_set()
        assert monotonic() - before < 1
        with pytest.raises(TeacherUnavailable, match="unavailable"):
            local.open().ask("teacher", "fixture", "only-on-time", Plan)
    finally:
        wire.release.set()
        assert wire.unblocked.wait(1)
    assert sum(path == "/api/chat" for _, _, path, _ in wire.requests) == chat_count
