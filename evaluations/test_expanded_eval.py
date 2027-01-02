import csv
from decimal import Decimal
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
import yaml
from unittest.mock import patch

from evaluations import expanded_eval as e
from evaluations import run_expanded as r
from evaluations.expanded.build_cases import build
from scripts.generate_billing_lifecycle import render

class ExpandedTests(unittest.TestCase):
    def test_cases_and_fair_prompts(self):
        cases=e.cases()
        self.assertEqual(cases,build())
        self.assertEqual(len(cases),40)
        self.assertEqual(len({c["id"] for c in cases}),40)
        self.assertEqual(len(e.catalog()),20)
        for mode in e.MODES:
            self.assertEqual(e.prompt(mode).split("Questions:")[1],e.prompt("schema").split("Questions:")[1])
            self.assertEqual(e.prompt(mode),(e.DIR/f"{mode}_prompt.txt").read_text())
        for definition in e.catalog().values():
            self.assertIn(definition,e.prompt("documented"))
            self.assertIn(definition,e.prompt("semantic"))
            self.assertNotIn(definition,e.prompt("schema"))
        self.assertNotIn("finance_cash_collected_usd",e.prompt("schema"))
        self.assertEqual(e.plan("finance_cash_collected_usd","2025-02")["end_date"],"2025-02-28")

    def test_metric_names_and_display_labels_are_unique(self):
        metrics=[]
        for p in (e.ROOT/"models").rglob("*.yml"):
            metrics.extend((yaml.safe_load(p.read_text()) or {}).get("metrics",[]))
        for field in ("name","label"):
            values=[m[field] for m in metrics if field in m]
            self.assertEqual(len(values),len(set(values)),field)

    def test_finance_source_reproducible_and_discriminating(self):
        with TemporaryDirectory() as t:
            path=Path(t)/"source.csv"
            render(path)
            self.assertEqual(path.read_bytes(),(e.ROOT/"seeds/billing_lifecycle.csv").read_bytes())
            with path.open() as f: rows=list(csv.DictReader(f))
            self.assertEqual(len(rows),720)
            self.assertEqual(len({x["billing_id"] for x in rows}),720)
            self.assertTrue(any(x["currency"]=="EUR" for x in rows))
            self.assertTrue(any(x["is_test"]=="true" for x in rows))
            self.assertTrue(any(x["is_disputed"]=="true" for x in rows))
            self.assertTrue(any(x["paid_date"][:7]!=x["settlement_date"][:7] for x in rows if x["paid_date"]))
        oracle=e.finance_reference()
        snapshot=json.loads((e.DIR/"finance_reference.json").read_text())
        self.assertEqual({f"{m}:{d}":str(v) for (m,d),v in oracle.items()},snapshot)
        for month in e.MONTHS:
            self.assertEqual(len({v for (m,d),v in oracle.items() if d==month}),5)

    def test_score_value_vs_plan_and_paraphrase(self):
        selected=e.cases()
        gold={c["id"]:"10" for c in selected}
        live={m:{month:Decimal(10) for month in e.MONTHS} for m in e.catalog()}
        answers={c["id"]:e.plan(c["metric"],c["month"]) for c in selected}
        result=e.score(answers,"semantic",gold,live=live)
        self.assertEqual(result["correct"],40)
        self.assertEqual(result["exact_plans"],40)
        self.assertEqual(len(result["paraphrases"]),4)
        answers["01"]=e.plan("finance_cash_collected_usd","2025-03")
        live["finance_cash_collected_usd"]["2025-03"]=Decimal(20)
        result=e.score(answers,"semantic",gold,live=live)
        self.assertEqual(result["exact_plans"],39)
        self.assertGreater(result["silent_errors"],0)
        self.assertFalse(result["results"][0]["plan_match"])
        self.assertTrue(result["results"][0]["executed"])
        with self.assertRaises(ValueError): e.valid_plan(e.plan("unknown","2025-03"))

    def test_sql_score_failures_and_tolerances(self):
        cases=e.cases()[:2]
        answers={c["id"]:{"action":"query","sql":c["id"]} for c in cases}
        score=e.score(answers,"schema",{c["id"]:"1" for c in cases},execute=lambda sql: 1 if sql=="01" else 2,selected=cases)
        self.assertEqual((score["correct"],score["executed"],score["silent_errors"]),(1,2,1))
        self.assertTrue(e.equal("0.20000001","0.2","ratio"))
        self.assertFalse(e.equal("2.01","2","count"))

    @unittest.skipUnless(importlib.util.find_spec("sqlglot"),"sqlglot optional locally; installed in CI")
    def test_sql_gate(self):
        good=f"SELECT COALESCE(SUM(net_amount),0) AS value FROM `{e.BILLING}` WHERE settlement_date >= DATE '2025-03-01' AND NOT is_test"
        self.assertEqual(e.safe_sql(good),good)
        good2=f"SELECT SAFE_DIVIDE(COUNTIF(previous_mrr > 0 AND current_mrr = 0),COUNTIF(previous_mrr > 0)) AS value FROM `{e.CUSTOMER}`"
        self.assertEqual(e.safe_sql(good2),good2)
        good3=f"WITH x AS (SELECT customer_id FROM `{e.CUSTOMER}` WHERE current_mrr>0) SELECT COUNT(DISTINCT customer_id) AS value FROM x"
        self.assertEqual(e.safe_sql(good3),good3)
        for bad in ["SELECT 1 AS value",f"DELETE FROM `{e.BILLING}` WHERE TRUE",
                    f"SELECT SUM(amount) AS value FROM `{e.BILLING}`; SELECT 1",
                    f"SELECT evil.remote_function(amount) AS value FROM `{e.BILLING}`",
                    f"SELECT amount AS value FROM `{e.BILLING}` JOIN `other.private.data` USING(billing_id)",
                    f"SELECT * FROM `{e.BILLING}*`",
                    f"SELECT * FROM EXTERNAL_QUERY('connection','select x')"]:
            with self.subTest(bad=bad),self.assertRaises(ValueError): e.safe_sql(bad)

class RunnerTests(unittest.TestCase):
    def args(self,path,**kw):
        defaults=dict(provider="ollama",model="mock-v1",mode="all",batch_size=5,max_output=3000,
             max_calls=24,cache=path/"cache",output=path/"out.json",input_price=None,output_price=None,
             budget_usd=None,allow_paid=False,dry_run=True)
        return SimpleNamespace(**(defaults|kw))

    def test_dry_run_and_cached_mock_inference(self):
        calls=[]
        def mock(provider,model,prompt,max_output,schema):
            ids=[line[:2] for line in prompt.split("Questions:\n")[1].splitlines()]
            calls.append(ids)
            return json.dumps({i:{"action":"query","sql":"SELECT 1 AS value"} for i in ids}),{"input_tokens":10,"output_tokens":15},model
        with TemporaryDirectory() as tmp:
            args=self.args(Path(tmp))
            self.assertEqual(r.generate(args,call=mock)["new_calls"],24)
            self.assertEqual(calls,[])
            args.dry_run=False
            self.assertEqual(r.generate(args,call=mock)["new_calls"],24)
            self.assertEqual(len(calls),24)
            self.assertEqual(r.generate(args,call=mock)["new_calls"],0)
            self.assertEqual(len(calls),24)
            result=json.loads(args.output.read_text())
            self.assertEqual(set(result["answers"]),set(e.MODES))
            self.assertTrue(all(len(x)==40 for x in result["answers"].values()))

    def test_paid_gate_and_budget_preflight(self):
        with TemporaryDirectory() as tmp:
            args=self.args(Path(tmp),provider="openai",input_price=Decimal(1),output_price=Decimal(4),
                 budget_usd=Decimal("0.00001"),dry_run=False)
            with self.assertRaisesRegex(ValueError,"Paid inference disabled"):
                r.generate(args,call=lambda *a:self.fail("Network call"))
            args.allow_paid=True
            with self.assertRaisesRegex(ValueError,"Budget or call limit"):
                r.generate(args,call=lambda *a:self.fail("Network call"))
            args.dry_run=True
            self.assertFalse(r.generate(args)["within_limits"])
            args.budget_usd=Decimal(1)
            self.assertTrue(r.generate(args)["within_limits"])
            args.max_calls=1
            self.assertFalse(r.generate(args)["within_limits"])

    def test_invalid_batch_can_be_recorded_without_retry(self):
        def mock(provider,model,prompt,max_output,schema):
            ids=[line[:2] for line in prompt.split("Questions:\n")[1].splitlines()]
            return json.dumps({ids[0]:{"action":"query","sql":"SELECT 1 AS value"}}),{"input_tokens":10,"output_tokens":15},model
        with TemporaryDirectory() as tmp:
            args=self.args(Path(tmp),mode="schema",dry_run=False,record_invalid=True)
            r.generate(args,call=mock)
            report=json.loads(args.output.read_text())
            self.assertEqual(len(report["answers"]["schema"]),40)
            self.assertEqual(sum(a["action"]=="invalid" for a in report["answers"]["schema"].values()),32)
            self.assertTrue(all(x["invalid_output"] for x in report["batch_metadata"]))
            self.assertEqual(r.generate(args,call=lambda *a:self.fail("cached"))["new_calls"],0)

    def test_schema_requires_all_ids_without_answer_keys(self):
        subset=e.cases()[:5]
        for mode in e.MODES:
            schema=r.response_schema(mode,subset)
            self.assertEqual(schema["required"],[c["id"] for c in subset])
            self.assertFalse(schema["additionalProperties"])
            item=schema["properties"][subset[0]["id"]]
            self.assertEqual(item["properties"]["action"]["enum"],["query"])
            self.assertNotIn("finance_invoiced_usd",json.dumps(schema))
            self.assertEqual("sql" in item["required"],mode!="semantic")

    def test_duplicate_and_partial_output_rejected(self):
        with self.assertRaises(ValueError): r.json_unique('{"01":{},"01":{}}')
        with self.assertRaises(ValueError): r.validate_batch({"01":{}},e.cases()[:2])

if __name__=="__main__": unittest.main()
