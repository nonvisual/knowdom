import unittest

from evaluate import evaluate
from gate_policy import Blocked, Record, classify
from test_evaluate import DIFF_PATH, NOW, TARGET, FixtureAPI, manifest

BOOTSTRAP = "frontend/src/features/bootstrap/Bootstrap.tsx"
BOOTSTRAP_TEST = "frontend/src/features/bootstrap/Bootstrap.test.tsx"
RUNNER_STYLES = "frontend/src/features/mission/NumericRunner.css"


def classify_diff(*changes: tuple[str, int, int]) -> int:
    files: list[Record] = [
        {
            "filename": path,
            "status": "modified",
            "additions": added,
            "deletions": removed,
            "patch": f"@@ -1,{removed} +1,{added} @@\n" + "-old\n" * removed + "+new\n" * added,
        }
        for path, added, removed in changes
    ]
    return classify(files, {
        "changed_files": len(changes),
        "additions": sum(added for _, added, _ in changes),
        "deletions": sum(removed for _, _, removed in changes),
    })


class ClassificationBoundaryTests(unittest.TestCase):
    def test_tier1_accepts_299_and_rejects_300_changed_lines_with_test_update(self) -> None:
        self.assertEqual(classify_diff((BOOTSTRAP, 149, 149), (BOOTSTRAP_TEST, 1, 0)), 1)
        with self.assertRaisesRegex(Blocked, "Tier 1 requires fewer than 300 changed lines"):
            classify_diff((BOOTSTRAP, 150, 149), (BOOTSTRAP_TEST, 1, 0))

    def test_tier2_accepts_800_and_rejects_801_changed_lines(self) -> None:
        self.assertEqual(classify_diff((RUNNER_STYLES, 400, 400)), 2)
        with self.assertRaisesRegex(Blocked, "Tier 3 diff requires a human"):
            classify_diff((RUNNER_STYLES, 400, 401))

    def test_tier1_requires_added_test_lines(self) -> None:
        for test_changes in ((), ((BOOTSTRAP_TEST, 0, 1),)):
            with self.subTest(test_changes=test_changes):
                with self.assertRaisesRegex(Blocked, "added or updated tests"):
                    classify_diff((BOOTSTRAP, 1, 1), *test_changes)


class PathEligibilityTests(unittest.TestCase):
    def assert_blocked_at_either_end(self, path: str) -> None:
        for mode in ("modified", "rename source", "rename destination"):
            with self.subTest(path=path, mode=mode):
                api = FixtureAPI(2)
                file = api.item(DIFF_PATH, "files")
                if mode == "modified":
                    file.update(status="modified", filename=path)
                elif mode == "rename source":
                    file.update(status="renamed", previous_filename=path)
                else:
                    file.update(status="renamed", previous_filename=file["filename"], filename=path)
                with self.assertRaisesRegex(Blocked, "outside the mechanical allowlist"):
                    evaluate(api, TARGET, manifest(2), lambda: NOW)

    def test_credential_photo_consent_exif_and_transport_paths_are_reserved(self) -> None:
        for path in (
            "frontend/src/api/onboarding.ts",
            "frontend/src/api/kidAuth.ts",
            "frontend/src/api/photoUpload.ts",
            "frontend/src/features/kidAuth/useKidAuth.ts",
            "frontend/src/features/onboarding/TabletSetup.tsx",
            "frontend/src/features/onboarding/useTabletSetup.ts",
            "frontend/src/features/onboarding/WorksheetPhoto.tsx",
            "frontend/src/features/onboarding/WorksheetPhoto.e2e.ts",
            "frontend/src/features/onboarding/useWorksheetPhoto.ts",
            "frontend/src/features/onboarding/prepareWorksheet.ts",
            "frontend/src/features/mission/numericRunnerMachine.ts",
            "backend/app/kid_routes.py",
            "backend/app/family_data_routes.py",
            "backend/app/numeric_attempt_routes.py",
            "backend/app/photo_routes.py",
        ):
            self.assert_blocked_at_either_end(path)

    def test_governance_verification_and_unknown_paths_are_not_allowlisted(self) -> None:
        for path in (
            ".github/workflows/verification.yml",
            "docs/09-decision-log.md",
            "docs/decisions/DEC-I123-review-feedback.md",
            "AGENTS.md",
            "tools/repository_hygiene.py",
            ".opencode/agents/reviewer.md",
            "frontend/src/features/bootstrap/NewView.tsx",
            "frontend/src/features/mission/ExtraStyles.css",
            "frontend/src/shared/i18n/en.json",
            "backend/app/unvetted_routes.py",
        ):
            self.assert_blocked_at_either_end(path)
