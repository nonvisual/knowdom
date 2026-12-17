import logging

import pytest

from app.worker import synthetic_worker_logs


def test_f020_synthetic_worker_suppresses_job_payloads_from_child_loggers(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)
    with synthetic_worker_logs(True):
        logging.getLogger("procrastinate.worker.named").info("Starting job extract_photo(family_id='CANARY')")
        logging.getLogger("procrastinate.jobs").error("Error: photo_id='CANARY'")
        logging.getLogger("app.worker").info("Starting local synthetic worker")
    assert [record.getMessage() for record in caplog.records] == ["Starting local synthetic worker"]
    logging.getLogger("procrastinate.worker.named").info("Normal worker logging restored")
    assert caplog.records[-1].getMessage() == "Normal worker logging restored"
