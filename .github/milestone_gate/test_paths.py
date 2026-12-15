import unittest

from evaluate import evaluate
from gate_policy import Blocked
from test_evaluate import DIFF_PATH, NOW, TARGET, FixtureAPI, manifest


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
            "AGENTS.md",
            "tools/repository_hygiene.py",
            ".opencode/agents/reviewer.md",
            "frontend/src/features/bootstrap/NewView.tsx",
            "frontend/src/features/mission/ExtraStyles.css",
            "frontend/src/shared/i18n/en.json",
            "backend/app/unvetted_routes.py",
        ):
            self.assert_blocked_at_either_end(path)
