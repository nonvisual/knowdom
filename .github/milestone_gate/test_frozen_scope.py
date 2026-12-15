import unittest
from copy import deepcopy

from evaluate import evaluate
from gate_policy import Blocked, Record, obj, rows
from test_evaluate import (
    ASSIGNMENT,
    EVENTS_PATH,
    FROZEN,
    ISSUE_PATH,
    NOW,
    TARGET,
    FixtureAPI,
    manifest,
)

AFTER = "2026-12-15T11:01:00Z"


def closing_node(api: FixtureAPI) -> Record:
    return rows(obj(api.closing["closingIssuesReferences"])["nodes"])[0]


class FrozenScopeTests(unittest.TestCase):
    def test_pre_freeze_edits_and_non_scope_history_do_not_block(self) -> None:
        api = FixtureAPI()
        closing_node(api)["lastEditedAt"] = "2026-12-15T10:45:00Z"
        api.payload[EVENTS_PATH] = [
            {"event": "renamed", "created_at": "2026-12-15T10:40:00Z"},
            ASSIGNMENT,
            {"event": "labeled", "created_at": AFTER},
        ]
        self.assertEqual(evaluate(api, TARGET, manifest(1), lambda: NOW).key, "trial")

    def test_reverted_body_edit_and_title_rename_revoke_even_with_matching_digest(self) -> None:
        for at in (FROZEN, AFTER):
            with self.subTest(at=at):
                api = FixtureAPI()
                closing_node(api)["lastEditedAt"] = at
                with self.assertRaisesRegex(Blocked, "body edit at or after"):
                    evaluate(api, TARGET, manifest(1), lambda: NOW)

                api = FixtureAPI()
                api.payload[EVENTS_PATH] = [
                    ASSIGNMENT,
                    {"event": "renamed", "created_at": at},
                    {"event": "renamed", "created_at": AFTER},
                ]
                with self.assertRaisesRegex(Blocked, "title or milestone changed"):
                    evaluate(api, TARGET, manifest(1), lambda: NOW)

    def test_milestone_removal_and_readdition_revoke_matching_current_membership(self) -> None:
        for kind in ("milestoned", "demilestoned"):
            for at in (FROZEN, AFTER):
                with self.subTest(kind=kind, at=at):
                    api = FixtureAPI()
                    api.payload[EVENTS_PATH] = [
                        ASSIGNMENT, dict(ASSIGNMENT, event=kind, created_at=at),
                        dict(ASSIGNMENT, created_at=AFTER),
                    ]
                    with self.assertRaisesRegex(Blocked, "title or milestone changed"):
                        evaluate(api, TARGET, manifest(1), lambda: NOW)

    def test_missing_or_ambiguous_scope_evidence_blocks(self) -> None:
        api = FixtureAPI()
        del closing_node(api)["lastEditedAt"]
        with self.assertRaisesRegex(Blocked, "Missing issue body edit evidence"):
            evaluate(api, TARGET, manifest(1), lambda: NOW)

        for events, reason in (
            ([], "Missing milestone assignment history"),
            ([ASSIGNMENT, {"event": "renamed"}], "Expected evidence text"),
            ([ASSIGNMENT, dict(ASSIGNMENT, event="demilestoned")], "does not prove membership"),
        ):
            with self.subTest(events=events):
                api = FixtureAPI()
                api.payload[EVENTS_PATH] = events
                with self.assertRaisesRegex(Blocked, reason):
                    evaluate(api, TARGET, manifest(1), lambda: NOW)

    def test_issue_must_exist_before_reviewed_freeze(self) -> None:
        api = FixtureAPI()
        closing_node(api)["createdAt"] = FROZEN
        obj(api.payload[ISSUE_PATH])["created_at"] = FROZEN
        with self.assertRaisesRegex(Blocked, "creation does not precede"):
            evaluate(api, TARGET, manifest(1), lambda: NOW)

        future = deepcopy(manifest(1))
        rows(future["grants"])[0]["frozen_at"] = "2026-12-15T13:00:00Z"
        with self.assertRaisesRegex(Blocked, "freeze must precede evaluation"):
            evaluate(FixtureAPI(), TARGET, future, lambda: NOW)
