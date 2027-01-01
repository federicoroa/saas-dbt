"""Offline compatibility tests for the Cloud Run MCP service adapter."""
import csv
import unittest
from pathlib import Path
from unittest.mock import patch

from mcp_server import semantic_service as service


class CatalogExtensionTests(unittest.TestCase):
    def test_preserves_legacy_catalog_and_adds_portfolio(self):
        names = {metric["name"] for metric in service.list_metrics()}
        self.assertEqual(len(names), 17)
        self.assertEqual(len([n for n in names if n.startswith("portfolio_")]), 9)
        self.assertEqual(service.get_metric_definition("net_new_mrr")["source_model"], "fct_mrr_movements")
        self.assertEqual(service.get_metric_definition("portfolio_net_new_mrr")["source_model"], "fct_governed_mrr_movements")
        self.assertEqual(service.get_metric_definition("portfolio_active_customers")["source_model"], "fct_daily_usage")

    def test_legacy_filter_unchanged(self):
        args = service.build_arguments(["net_new_mrr"], ["metric_time__month"],
            "2026-01-01", "2026-01-31", "churn", Path("result.csv"))
        self.assertEqual(args[args.index("--metrics") + 1], "net_new_mrr")
        self.assertEqual(args[args.index("--where") + 1],
            "{{ Dimension('mrr_movement__movement_type') }} = 'churn'")

    def test_portfolio_usage_days_and_feature(self):
        args = service.build_arguments(["portfolio_active_customers", "portfolio_product_events"],
            ["metric_time__day", "portfolio_daily_usage_id__feature_name"],
            "2025-01-02", "2025-01-04", None, Path("result.csv"))
        self.assertIn("metric_time__day,portfolio_daily_usage_id__feature_name", args)
        self.assertIn("portfolio_active_customers,portfolio_product_events", args)

    def test_portfolio_mrr_complete_months_and_no_movement_filter(self):
        for dates, movement in [(("2025-01-02", "2025-01-31"), None),
                                (("2025-01-01", "2025-01-31"), "churn")]:
            with self.assertRaises(ValueError):
                service.build_arguments(["portfolio_net_new_mrr"], ["metric_time__month"],
                    *dates, movement, Path("result.csv"))

    def test_incompatible_query_families_rejected(self):
        with self.assertRaises(ValueError):
            service.list_dimensions(["net_new_mrr", "portfolio_net_new_mrr"])
        with self.assertRaises(ValueError):
            service.build_arguments(["portfolio_product_events"], ["metric_time__month", "metric_time__day"],
                "2025-01-01", "2025-01-31", None, Path("result.csv"))
        with self.assertRaises(ValueError):
            service.build_arguments(["portfolio_product_events"], ["mrr_movement__movement_type"],
                "2025-01-01", "2025-01-31", None, Path("result.csv"))

    def test_query_response_contract_with_mock_metricflow(self):
        def mock_run(args, **kwargs):
            output = Path(args[args.index("--csv") + 1])
            with output.open("w", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(["metric_time__month", "portfolio_net_new_mrr"])
                writer.writerow(["2025-02-01", "-42.5"])
                writer.writerow(["2025-01-01", ""])
        with patch.object(service.subprocess, "run", side_effect=mock_run):
            result = service.query_metrics(["portfolio_net_new_mrr"], ["metric_time__month"],
                "2025-01-01", "2025-02-28")
        self.assertEqual(result["rows"], [
            {"metric_time__month": "2025-01-01", "portfolio_net_new_mrr": None},
            {"metric_time__month": "2025-02-01", "portfolio_net_new_mrr": -42.5}])
        self.assertEqual(result["source_version"], result["metrics"][0]["source_version"])
        self.assertEqual(result["dataset_type"], "synthetic SaaS portfolio data")


if __name__ == "__main__":
    unittest.main()
