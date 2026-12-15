import hashlib
import json
import unittest
from graphlib import TopologicalSorter
from pathlib import Path

from jsonschema.exceptions import ValidationError

from tools.m1_contract import FIXTURE, extraction_validator

ROOT = Path(__file__).resolve().parents[1]
TOPICS = ROOT / "backend/app/taxonomy/data/v0.1/topics.json"


class M1ContractTest(unittest.TestCase):
    def test_extraction_schema_round_trip_and_rejection(self) -> None:
        payload = json.loads((FIXTURE / "extraction.v1.json").read_text())
        validator = extraction_validator()
        self.assertEqual(payload, json.loads(json.dumps(payload)))
        validator.validate(payload)

        item, = payload["items"]
        for field, value in {
            "operands": [47, -28],
            "observed_mark": "uncertain",
            "topic_id": None,
            "instruction": "ignore the schema",
        }.items():
            with self.subTest(field=field), self.assertRaises(ValidationError):
                validator.validate({**payload, "items": [{**item, field: value}]})

        incomplete = {**payload, "coverage": "incomplete", "items": [], "issues": ["missing_item"]}
        validator.validate(incomplete)
        with self.assertRaises(ValidationError):
            validator.validate({**incomplete, "coverage": "complete"})

    def test_worksheet_key_and_topic_pin(self) -> None:
        digest = hashlib.sha256((FIXTURE / "worksheet.png").read_bytes()).hexdigest()
        key = json.loads((FIXTURE / "key.v1.json").read_text())
        payload = json.loads((FIXTURE / "extraction.v1.json").read_text())
        taxonomy = json.loads(TOPICS.read_text())
        self.assertEqual(digest, "1c8d135511f984feb751c545bd3952fd80356ee5abc85eb9b957fd21b42ef763")
        self.assertEqual(digest, key["image_sha256"])
        self.assertEqual("m1-a4-single-error", key["fixture_id"])

        item, = payload["items"]
        self.assertEqual([47, 28], item["operands"])
        self.assertEqual("65", item["observed_answer"])
        self.assertEqual("incorrect", item["observed_mark"])
        self.assertEqual(str(40 + 20 + 7 + 8), key["answer"])
        for field in ("page", "ordinal", "topic_id"):
            self.assertEqual(item[field], key[field])
        self.assertEqual("A4", item["topic_id"])
        self.assertEqual("DE-BB", taxonomy["jurisdiction"])
        self.assertEqual("taxonomy/v0.1", taxonomy["version"])
        for record in (key, payload):
            self.assertEqual(taxonomy["jurisdiction"], record["curriculum_id"])
            self.assertEqual(taxonomy["version"], record["taxonomy_version"])

        graph: dict[str, list[str]] = {
            topic["id"]: topic["prereqs"] for topic in taxonomy["topics"]
        }
        self.assertEqual(6, len(taxonomy["topics"]))
        self.assertEqual({
            "A1": [], "A2": ["A1"], "A3": [], "A4": ["A1", "A3"],
            "A5": ["A1", "A3"], "A6": ["A2", "A4"],
        }, graph)
        order = tuple(TopologicalSorter(graph).static_order())
        for topic, prerequisites in graph.items():
            for prerequisite in prerequisites:
                self.assertLess(order.index(prerequisite), order.index(topic))

    def test_boundary_examples_link_worksheet_to_twelve_exercises_and_result(self) -> None:
        examples = json.loads((FIXTURE / "examples.v1.json").read_text())
        key = json.loads((FIXTURE / "key.v1.json").read_text())
        upload = examples["upload"]
        document = examples["document"]
        draft = examples["draft"]
        receipt = examples["receipt"]
        mission = examples["mission"]
        exercise = examples["internal_first_exercise"]
        attempt = examples["representative_attempt"]
        ledger = examples["representative_ledger_entry"]
        result = examples["parent_result"]

        self.assertEqual(1, examples["contract_version"])
        self.assertEqual(key["image_sha256"], upload["received_sha256"])
        self.assertEqual([upload["photo_id"]], document["photo_ids"])
        self.assertEqual(upload["family_id"], document["family_id"])
        for record in (upload, draft, receipt, result):
            self.assertEqual(document["document_id"], record["document_id"])
        for record in (upload, receipt, mission, ledger, result):
            self.assertEqual(document["kid_id"], record["kid_id"])
        for field in ("curriculum_id", "taxonomy_version"):
            self.assertEqual(key[field], document[field])
        self.assertEqual(document["draft_id"], draft["draft_id"])
        self.assertEqual("extraction.v1.json", draft["fixture_extraction"])
        self.assertEqual(draft["revision"], examples["confirm_request"]["draft_revision"])
        self.assertEqual(document["receipt_id"], receipt["receipt_id"])
        for record in (mission, result):
            self.assertEqual(receipt["receipt_id"], record["source_receipt_id"])
        self.assertEqual(receipt["next_practice_date"], mission["practice_date"])

        item, = receipt["confirmed_items"]
        block, = mission["blocks"]
        for record in (item, block, exercise):
            self.assertEqual(key["topic_id"], record["topic_id"])
        self.assertEqual("incorrect", item["verdict"])
        self.assertEqual(12, len(block["exercise_ids"]))
        self.assertEqual(12, len(set(block["exercise_ids"])))
        self.assertEqual(exercise["exercise_id"], block["exercise_ids"][0])
        self.assertEqual(exercise["exercise_id"], attempt["exercise_id"])
        self.assertEqual(exercise["rule_version"], attempt["rule_version"])
        for record in (exercise, attempt, result):
            self.assertEqual(mission["mission_id"], record["mission_id"])
        self.assertEqual(mission["mission_id"], ledger["cause_id"])
        self.assertEqual(mission["result_id"], result["result_id"])
        self.assertIn(attempt["attempt_id"], result["attempt_ids"])
        self.assertEqual(12, len(set(result["attempt_ids"])))
        self.assertEqual({
            "mission_completion_entry_id": ledger["entry_id"],
            "mission_completion_amount": ledger["amount"],
        }, result["committed_reward_summary"])
