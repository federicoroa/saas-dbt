import unittest
from evaluations import hard_eval as h, lab_eval

class HardEvalTests(unittest.TestCase):
    def test_prompt_and_catalog(self):
        self.assertEqual(len(lab_eval.catalog("baseline")),26)
        self.assertEqual(len(lab_eval.catalog("ambiguity")),30)
        self.assertEqual(len(lab_eval.catalog("hard")),33)
        for mode in h.MODES:
            self.assertEqual(h.prompt(mode),(h.DIR / f"{mode}_prompt.txt").read_text())
            self.assertTrue(all(c["question"] in h.prompt(mode) for c in h.cases()))

    def test_coverage_and_reference_decisions(self):
        self.assertEqual([sum(h.action(c,m)=="query" for c in h.cases()) for m in h.MODES],[7,6,4])
        for mode in h.MODES:
            answers={}
            gold={}
            for c in h.cases():
                a=h.action(c,mode)
                if a=="query":
                    gold[c["id"]]="10"
                    answers[c["id"]]=c["semantic"] if mode=="semantic" else {"action":"query","sql":"select 10 as value"}
                else:
                    answers[c["id"]]={"action":a,"reason":"reason"}
            result=h.score(answers,gold,mode,lambda *_:10)
            self.assertEqual(result["passed"],9)
            self.assertEqual(result["shared_total"],6)
            self.assertEqual(result["shared_passed"],6)

    def test_wrong_numbers_and_semantics(self):
        answers={c["id"]:(c["semantic"] if h.action(c,"semantic")=="query" else {"action":h.action(c,"semantic"),"reason":"reason"}) for c in h.cases()}
        answers["01"]={**answers["01"],"metrics":["lab_collected_revenue_usd"]}
        self.assertEqual(h.score(answers,{},"semantic")["passed"],8)
        self.assertTrue(h.equal("10.001","10","money"))
        self.assertFalse(h.equal("10.001","10","count"))
