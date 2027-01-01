import csv
import tempfile
import unittest
from pathlib import Path
import semantic_service as service

class SemanticServiceTest(unittest.TestCase):
    def test_catalog(self):
        self.assertEqual(len(service.list_metrics()), 8)
        self.assertEqual(service.get_metric_definition("net_new_mrr")["type"], "simple")

    def test_query_arguments(self):
        args = service.build_arguments(["net_new_mrr"], ["metric_time__month"], "2026-01-01", "2026-12-31", "churn", Path("/tmp/example.csv"))
        self.assertIn("201", args)
        self.assertIn("{{ Dimension('mrr_movement__movement_type') }} = 'churn'", args)
        for metric in ["invalid", "net_new_mrr; DROP TABLE foo"]:
            with self.assertRaises(ValueError):
                service.build_arguments([metric], ["metric_time__month"], "2026-01-01", "2026-12-31", None, Path("/tmp/example.csv"))
        with self.assertRaises(ValueError):
            service.build_arguments(["net_new_mrr"], ["metric_time__month"], "2026-01-03", "2026-12-31", None, Path("/tmp/example.csv"))
        with self.assertRaises(ValueError):
            service.build_arguments(["net_new_mrr"], ["metric_time__month"], "2026-01-01", "2026-12-31", "churn' OR 1=1", Path("/tmp/example.csv"))

    def test_duplicate_grain_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "out.csv"
            path.write_text("metric_time__month,net_new_mrr\n2026-01-01,12\n2026-01-01,12\n")
            with self.assertRaises(RuntimeError):
                service._read_rows(path, ["net_new_mrr"], ["metric_time__month"])

    def test_csv_read(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "out.csv"
            path.write_text("metric_time__month,net_new_mrr\n2026-02-01,123.45\n2026-01-01,0\n")
            rows = service._read_rows(path, ["net_new_mrr"], ["metric_time__month"])
            self.assertEqual(rows[0]["net_new_mrr"], 0)
            self.assertEqual(rows[1]["net_new_mrr"], 123.45)

if __name__ == "__main__":
    unittest.main()
