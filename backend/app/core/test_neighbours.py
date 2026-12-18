from unittest import TestCase

from app.core.disputes import classify
from app.core.neighbours import NEIGHBOUR_RULE
from app.core.numeric_grading import NEIGHBOUR_ANSWER, InvalidAnswer


class NeighbourAnswerTests(TestCase):
    def test_f013_malformed_pairs_do_not_get_a_verdict(self) -> None:
        for answer in ("", "3400", "3400|", "|3500", "34.00|3500", "3400|3500|3600",
                       "-3400|3500", "٣٤٠٠|٣٥٠٠", "3400|3500\n", "9900|100001"):
            with self.subTest(answer=answer), self.assertRaises(InvalidAnswer):
                NEIGHBOUR_ANSWER.normalize_submission(answer)

    def test_f013_complete_wrong_pair_gets_one_verdict(self) -> None:
        for answer in ("3500|3400", "3400|3600", "3300|3500", "3399|3500", "9999|10000", "9900|10001"):
            with self.subTest(answer=answer):
                canonical = NEIGHBOUR_ANSWER.normalize_submission(answer)
                self.assertEqual(NEIGHBOUR_ANSWER.grade_canonical(canonical, "3400|3500"), "incorrect")

    def test_f013_pair_replays_under_frozen_rule_only(self) -> None:
        canonical = NEIGHBOUR_ANSWER.normalize_submission("03400|03500")
        self.assertEqual(canonical, "3400|3500")
        self.assertEqual(
            classify("answer", "incorrect", canonical, "3400|3500", NEIGHBOUR_RULE, "exact_form", ()),
            "eligible_for_remediation",
        )
        for rule in ("neighbouring_multiples.v2", "compare_natural.v1", "numeric-integer.v1"):
            with self.subTest(rule=rule):
                self.assertEqual(
                    classify("answer", "incorrect", canonical, canonical, rule, "exact_form", ()), "maintainer_review",
                )
        self.assertEqual(
            classify("answer", "incorrect", "3400|", "3400|", NEIGHBOUR_RULE, "exact_form", ()), "maintainer_review",
        )
