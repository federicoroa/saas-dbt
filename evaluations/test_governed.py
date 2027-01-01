"""Contract and fixture checks; no LLM accuracy claims and no warehouse credentials needed."""
import json
import unittest
import sys
import yaml
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient

from analytics.api import app
from analytics.mcp_server import list_metrics, query_metric
from analytics.service import catalog, query

HERE = Path(__file__).parent

class EvaluationTests(unittest.TestCase):
    def test_reference_plans_and_answers(self):
        cases = json.loads((HERE / "cases.json").read_text())
        for case in cases:
            with self.subTest(case=case["id"]):
                result = query(**case["expected_plan"], backend="fixture")
                self.assertEqual(result["rows"], case["expected_rows"])
                self.assertTrue(result["synthetic"])

    def test_unique_metric_names(self):
        root = HERE.parent / "models"
        names = []
        for path in root.rglob("*.yml"):
            spec = yaml.safe_load(path.read_text()) or {}
            names += [metric["name"] for metric in spec.get("metrics", [])]
        self.assertEqual(len(names), len(set(names)), "Duplicate dbt metric names")
        self.assertTrue(all(item["metricflow_name"].startswith("portfolio_") for item in catalog()))

    def test_external_plan_evaluation(self):
        from evaluations.evaluate_plans import evaluate
        cases = json.loads((HERE / "cases.json").read_text())
        plans = {c["id"]: c["expected_plan"] for c in cases}
        self.assertEqual(evaluate(plans)["passed"], len(cases))
        plans[cases[0]["id"]] = {"metric": "unknown"}
        self.assertEqual(evaluate(plans)["passed"], len(cases)-1)

    def test_mrr_components_reconcile(self):
        args = dict(start="2025-01-01", end="2025-05-31", backend="fixture")
        net = query("net_new_mrr", **args)["rows"]
        parts = [query(name, **args)["rows"] for name in
                 ("new_logo_mrr", "expansion_mrr", "contraction_mrr", "churn_mrr", "reactivation_mrr")]
        for row in net:
            total = sum(x["value"] for series in parts for x in series if x["period"] == row["period"])
            self.assertEqual(row["value"], total)

    def test_mrr_guards(self):
        for args in [
            dict(metric="arbitrary_sql", start="2025-01-01", end="2025-01-31"),
            dict(metric="net_new_mrr", start="2025-01-02", end="2025-01-31"),
            dict(metric="net_new_mrr", start="2025-01-01", end="2025-01-31", grain="day"),
            dict(metric="net_new_mrr", start="2025-01-01", end="2025-01-31", by_feature=True),
            dict(metric="product_events", start="2025-02-01", end="2025-01-01"),
        ]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                query(**args, backend="fixture")

    def test_live_backend_dispatch(self):
        with patch("analytics.service.metricflow_query", return_value=[]) as runner:
            result = query("product_events", "2025-01-01", "2025-01-31", backend="metricflow")
            runner.assert_called_once()
            self.assertFalse(result["synthetic"])

    def test_api_contract(self):
        with patch.dict("os.environ", {"SAAS_ANALYTICS_BACKEND": "fixture"}):
            client = TestClient(app)
            self.assertEqual(client.get("/metrics").json(), catalog())
            self.assertEqual(client.post("/query", json={"metric":"net_new_mrr","start":"2025-04-01","end":"2025-04-30"}).json()["rows"], [{"period":"2025-04-01","value":80}])
            self.assertEqual(client.post("/query", json={"metric":"unknown","start":"2025-04-01","end":"2025-04-30"}).status_code, 400)
            self.assertEqual(client.post("/query", json={"metric":"product_events","start":"2025-04-01","end":"2025-04-30","sql":"SELECT 1"}).status_code, 422)

    def test_n8n_workflow_http_contract(self):
        from urllib.parse import urlparse
        workflow = json.loads((HERE.parent / "automation/n8n_governed_mrr.json").read_text())
        node = next(n for n in workflow["nodes"] if n["type"] == "n8n-nodes-base.httpRequest")
        params = node["parameters"]
        with patch.dict("os.environ", {"SAAS_ANALYTICS_BACKEND": "fixture"}):
            response = TestClient(app).request(params["method"],
                urlparse(params["url"]).path, json=json.loads(params["jsonBody"]))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["synthetic"])
        reference = next(c for c in json.loads((HERE / "cases.json").read_text())
                         if c["id"] == "mrr_bridge")
        self.assertEqual(response.json()["rows"], reference["expected_rows"])

    def test_challenge_export_omits_reference_answers(self):
        from evaluations.export_challenge import build_prompt
        prompt = build_prompt()
        for case in json.loads((HERE / "cases.json").read_text()):
            self.assertIn(case["question"], prompt)
        self.assertNotIn("expected_plan", prompt)
        self.assertNotIn("expected_rows", prompt)

    def test_mcp_contract(self):
        with patch.dict("os.environ", {"SAAS_ANALYTICS_BACKEND": "fixture"}):
            self.assertEqual(list_metrics(), catalog())
            self.assertEqual(query_metric("active_customers","2025-01-01","2025-01-31")["rows"], [{"period":"2025-01-01","value":2}])

class MCPWireTest(unittest.IsolatedAsyncioTestCase):
    async def test_stdio_query(self):
        params = StdioServerParameters(command=sys.executable,
            args=["-m", "analytics.mcp_server"],
            env={"SAAS_ANALYTICS_BACKEND": "fixture"})
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as client:
                await client.initialize()
                tools = await client.list_tools()
                self.assertEqual({x.name for x in tools.tools},
                                 {"list_metrics", "query_metric"})
                result = await client.call_tool("query_metric",
                    {"metric":"net_new_mrr","start":"2025-04-01","end":"2025-04-30"})
                self.assertFalse(result.isError)
                payload = result.structuredContent or json.loads(result.content[0].text)
                self.assertTrue(payload["synthetic"])
                self.assertEqual(payload["rows"], [{"period":"2025-04-01","value":80}])

if __name__ == "__main__":
    unittest.main()
