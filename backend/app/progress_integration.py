from pathlib import Path
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import Engine, column, select, table

from app.core.arithmetic import answer_for
from app.kid_auth_integration import GUARD
from app.photo_extraction_integration import ScriptedAdapter
from app.services.llm.provider import ModelProvider
from app.services.photo_extraction import PhotoExtraction

_FIXTURE = Path("docs/fixtures/m1-a4-single-error")
_PROGRESS = table("progress", column("mission_id"), column("locale"), column("observations"), schema="public")


def progress_rows(engine: Engine, mission: str) -> dict[str, bool]:
    with engine.connect() as connection:
        rows = connection.execute(
            select(_PROGRESS.c.locale, _PROGRESS.c.observations.is_not(None))
            .where(_PROGRESS.c.mission_id == UUID(mission)),
        ).all()
    snapshots = {locale: saved for locale, saved in rows}
    assert len(snapshots) == len(rows)
    return snapshots


def finish_synthetic_session(
    parent: TestClient, tablet: TestClient, owner: dict[str, str], family: UUID, kid: str,
    extraction: PhotoExtraction,
) -> str:
    def key() -> dict[str, str]:
        return {"Idempotency-Key": str(uuid4())}

    uploaded = parent.post(f"/api/v1/kids/{kid}/documents", content=(_FIXTURE / "worksheet.png").read_bytes(),
                           headers={**owner, **key(), "Content-Type": "image/png", "X-Photo-Attestation": "1"})
    assert uploaded.status_code == 202
    extraction.process(family, UUID(uploaded.json()["photo_id"]), ModelProvider(ScriptedAdapter(
        lambda: (_FIXTURE / "extraction.v1.json").read_bytes(),
    )))
    document = uploaded.json()["document_id"]
    assert parent.post(f"/api/v1/documents/{document}/confirm", headers={**owner, **key()},
                       json={"draft_revision": 1}).status_code == 200
    started = tablet.post("/api/v1/kid/missions", headers={**GUARD, **key()})
    assert started.status_code == 201
    mission: str = started.json()["mission_id"]
    root = f"/api/v1/kid/missions/{mission}"
    for index in range(12):
        prompt = tablet.get(f"{root}/progress").json()["prompt"]
        params = prompt["parameters"]
        answer = answer_for(params["operation"], tuple(params["operands"]))
        endpoint = f"{root}/exercises/{prompt['exercise_id']}/attempts"
        for phase in range(1, 3 if index < 3 else 2):
            submitted = tablet.post(endpoint, headers={**GUARD, **key()}, json={
                "phase": phase, "answer": str(int(answer) - 1) if phase == 1 and index < 3 else answer,
                "active_ms": 4000,
            })
            assert submitted.status_code == 201
    assert tablet.get(f"{root}/progress").json()["status"] == "completed"
    return mission
