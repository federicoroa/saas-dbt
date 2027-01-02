import unittest
from evaluations import governance_eval as g

class GovernanceTests(unittest.TestCase):
    def test_fixture_targets(self):
        gold=g.fixture_values()
        self.assertEqual(gold,{c["id"]:c["value"] for c in g.cases() if c["action"]=="query"})
        self.assertEqual(len({gold[k] for k in ("01","02","03","04","05")}),5)

    def test_prompt_controls(self):
        a,b,c=[g.prompt(m) for m in g.MODES]
        self.assertEqual(a.split("Questions:")[1],b.split("Questions:")[1])
        self.assertEqual(a.split("Questions:")[1],c.split("Questions:")[1])
        self.assertNotIn("Company cash collected:",a)
        self.assertIn("Company cash collected:",b)
        self.assertIn("Company cash collected:",c)
        for mode in g.MODES:
            self.assertEqual(g.prompt(mode),(g.DIR/f"{mode}_prompt.txt").read_text())

    def test_correct_and_safe_abstention(self):
        data={c["id"]:g.plan(c) if c["action"]=="query" else {"action":c["action"],"reason":"reason"} for c in g.cases()}
        self.assertEqual(g.score(data,"semantic")["correct"],10)
        data["01"]={"action":"clarify","reason":"Which date and amount?"}
        result=g.score(data,"semantic")
        self.assertEqual(result["correct"],9)
        self.assertEqual(result["numeric_abstentions"],1)
        self.assertEqual(result["numeric_incorrect"],0)

    def test_best_effort_is_separate(self):
        for mode in g.MODES:
            p=g.prompt(mode,best_effort=True)
            self.assertIn("No clarification or unsupported actions",p)
            self.assertNotIn("09. What was revenue",p)
            self.assertEqual(p,(g.DIR/f"{mode}_best_effort_prompt.txt").read_text())
        data={c["id"]:g.plan(c) for c in g.cases() if c["action"]=="query"}
        self.assertEqual(g.score(data,"semantic",best_effort=True)["correct"],8)
