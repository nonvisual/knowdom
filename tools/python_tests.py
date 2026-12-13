import unittest


def main() -> int:
    suite = unittest.TestSuite()
    suite.addTests(unittest.TestLoader().discover("backend/app", top_level_dir="backend"))
    suite.addTests(unittest.TestLoader().discover("tools", top_level_dir="."))
    if not suite.countTestCases():
        print("No Python tests were discovered. Restore the tests or correct discovery.")
        return 1
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if result.testsRun <= len(result.skipped):
        print("No Python tests executed: remove skips or correct the test environment.")
        return 1
    return int(not result.wasSuccessful())


if __name__ == "__main__":
    raise SystemExit(main())
