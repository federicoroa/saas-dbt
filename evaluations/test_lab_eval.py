import copy
import unittest

from evaluations import lab_eval


class LabEvalTests(unittest.TestCase):
    def setUp(self):
        self.answers = {
            c["id"]: {k: copy.deepcopy(v) for k, v in c["expected"].items()
                      if k != "alternatives"}
            for c in lab_eval.cases()
        }

    def test_catalog_and_blind_prompt(self):
        self.assertEqual(len(lab_eval.catalog()), 26)
        prompt = lab_eval.prompt()
        for case in lab_eval.cases():
            self.assertIn(case["question"], prompt)
            self.assertNotIn(str(case["expected"]), prompt)
        self.assertEqual(prompt, (lab_eval.PREFIX / "lab_prompt.txt").read_text())

    def test_reference_and_equivalent_metric(self):
        self.assertEqual(lab_eval.score(self.answers)["passed"], 12)
        self.answers["03"]["metrics"] = ["portfolio_active_customers"]
        self.answers["11"]["group_by"].reverse()
        self.assertEqual(lab_eval.score(self.answers)["passed"], 12)

    def test_wrong_metric_grain_and_action_fail(self):
        self.answers["02"]["metrics"] = ["lab_product_active_customers"]
        self.answers["04"]["group_by"].append("metric_time__day")
        self.answers["05"] = {"action": "unsupported", "reason": "No"}
        result = lab_eval.score(self.answers)
        self.assertEqual(result["passed"], 9)
        self.assertEqual(result["by_action"]["clarify"]["passed"], 2)

    def test_dates_duplicates_and_reasons(self):
        self.answers["02"]["start_date"] = "2025-03-02"
        self.answers["03"]["metrics"] *= 2
        self.answers["12"]["reason"] = " "
        self.assertEqual(lab_eval.score(self.answers)["passed"], 9)

    def test_missing_or_extra_id_rejected(self):
        self.answers["13"] = self.answers.pop("01")
        with self.assertRaises(ValueError):
            lab_eval.score(self.answers)

    def test_duplicate_json_key_rejected(self):
        with self.assertRaises(ValueError):
            lab_eval.reject_duplicate_keys([("01", {}), ("01", {})])

class AmbiguityEvalTests(unittest.TestCase):
    def test_catalog_prompt_and_reference(self):
        self.assertEqual(len(lab_eval.catalog("ambiguity")), 30)
        self.assertEqual(lab_eval.prompt("ambiguity"),
                         (lab_eval.PREFIX / "ambiguity_prompt.txt").read_text())
        reference = lab_eval.cases("ambiguity")
        answers = {c["id"]: c["expected"] for c in reference}
        self.assertEqual(lab_eval.score(answers, "ambiguity")["passed"], 12)

    def test_plausible_but_wrong_metrics(self):
        reference = lab_eval.cases("ambiguity")
        answers = {c["id"]: copy.deepcopy(c["expected"]) for c in reference}
        # Both valid metrics, but not interchangeable.
        answers["02"]["metrics"] = ["lab_recurring_revenue"]
        answers["03"]["metrics"] = ["lab_engaged_customers"]
        answers["04"]["metrics"] = ["lab_collected_revenue_usd"]
        self.assertEqual(lab_eval.score(answers, "ambiguity")["passed"], 9)
