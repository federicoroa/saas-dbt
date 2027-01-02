import unittest

from evaluations import comparison_eval as c


class ComparisonTests(unittest.TestCase):
    def test_same_questions_and_prompt_snapshots(self):
        for mode in ("raw", "mart"):
            prompt = c.prompt(mode)
            self.assertEqual(prompt, (c.DIR / f"{mode}_prompt.txt").read_text())
            self.assertTrue(all(case["question"] in prompt for case in c.cases()))
            self.assertNotIn("lab_recurring_revenue_month_end", prompt)

    def test_modes_have_different_coverage(self):
        case = next(x for x in c.cases() if x["id"] == "09")
        self.assertEqual(c.expected_action(case, "raw"), "query")
        self.assertEqual(c.expected_action(case, "mart"), "query")
        self.assertEqual(c.expected_action(case, "semantic"), "unsupported")

    def test_score_with_fake_execution(self):
        answers = {}
        gold = {}
        for case in c.cases():
            i = case["id"]
            action = c.expected_action(case, "raw")
            if action == "query":
                gold[i] = "42"
                answers[i] = {"action": action, "sql": "SELECT 42 AS value"}
            else:
                answers[i] = {"action": action, "reason": "a reason"}
        self.assertEqual(c.score(answers, gold, "raw", lambda *_: 42)["passed"], 12)
        self.assertEqual(c.score(answers, gold, "raw", lambda *_: 8)["passed"], 3)
        answers["09"] = {"action": "unsupported", "reason": "no metric"}
        result = c.score(answers, gold, "raw", lambda *_: 42)
        self.assertEqual(result["common_passed"], 11)
        self.assertFalse(result["custom_threshold"]["passed"])

    def test_tolerance_and_bad_numbers(self):
        self.assertTrue(c.numeric_equal("42.001", "42", "02"))
        self.assertFalse(c.numeric_equal("42.001", "42", "03"))
        self.assertFalse(c.numeric_equal("NaN", "42", "02"))
