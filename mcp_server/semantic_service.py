"""Bounded, read-only access to the existing MRR MetricFlow semantic model."""
from __future__ import annotations

import csv
import hashlib
import os
import subprocess
import tempfile
from datetime import date, timedelta
from pathlib import Path
from threading import Lock
from typing import Any

import yaml

PROJECT_DIR = Path(__file__).resolve().parents[1]
SEMANTIC_FILE = PROJECT_DIR / "models/semantic_models/fct_mrr_movements.yml"
MAX_ROWS = 200
QUERY_TIMEOUT_SECONDS = 60
SNAPSHOT_START = date(2023, 1, 1)
SNAPSHOT_END = date(2026, 12, 31)
DIMENSIONS = {
    "metric_time__month": "Monthly metric time.",
    "mrr_movement__movement_type": "Type of customer-month MRR movement.",
}
MOVEMENT_TYPES = {"new_logo", "expansion", "contraction", "churn", "reactivation", "unchanged"}
_QUERY_LOCK = Lock()


def _catalog() -> dict[str, dict[str, Any]]:
    definition = yaml.safe_load(SEMANTIC_FILE.read_text())
    return {metric["name"]: metric for metric in definition["metrics"]}


def list_metrics() -> list[dict[str, Any]]:
    return [
        {"name": m["name"], "label": m.get("label"), "description": m.get("description"), "type": m["type"]}
        for m in _catalog().values()
    ]


def get_metric_definition(metric: str) -> dict[str, Any]:
    catalog = _catalog()
    if metric not in catalog:
        raise ValueError("Unknown metric; use list_metrics.")
    return {**catalog[metric], "source_model": "fct_mrr_movements", "source_version": _source_version()}


def _source_version() -> str:
    return hashlib.sha256(SEMANTIC_FILE.read_bytes()).hexdigest()


def list_dimensions(metrics: list[str]) -> dict[str, Any]:
    _validate_metrics(metrics)
    return {
        "dimensions": [{"name": name, "description": description} for name, description in DIMENSIONS.items()],
        "movement_types": sorted(MOVEMENT_TYPES),
        "note": "Only supported monthly grain and movement-type groupings are exposed in this MVP.",
    }


def _validate_metrics(metrics: list[str]) -> None:
    if not metrics or len(metrics) > 8 or len(set(metrics)) != len(metrics):
        raise ValueError("Select 1–8 distinct metric names.")
    if set(metrics) - set(_catalog()):
        raise ValueError("Unknown metric; use list_metrics.")


def _parse_date(value: str) -> date:
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise ValueError("Dates must have YYYY-MM-DD format.") from None
    if parsed.isoformat() != value:
        raise ValueError("Dates must have YYYY-MM-DD format.")
    return parsed


def build_arguments(
    metrics: list[str],
    group_by: list[str],
    start_date: str,
    end_date: str,
    movement_type: str | None,
    csv_path: Path,
) -> list[str]:
    _validate_metrics(metrics)
    if not group_by or len(set(group_by)) != len(group_by) or set(group_by) - DIMENSIONS.keys():
        raise ValueError("Use one or more distinct supported dimensions from list_dimensions.")
    start, end = _parse_date(start_date), _parse_date(end_date)
    if not SNAPSHOT_START <= start <= end <= SNAPSHOT_END:
        raise ValueError("Choose dates between 2023-01-01 and 2026-12-31.")
    # Movement amounts are month-level; require complete months.
    if start.day != 1 or (end + timedelta(days=1)).day != 1:
        raise ValueError("Use complete calendar months.")
    args = [
        "mf", "query", "--metrics", ",".join(metrics),
        "--group-by", ",".join(group_by),
        "--start-time", start_date, "--end-time", end_date,
        "--limit", str(MAX_ROWS+1), "--csv", str(csv_path),
    ]
    if movement_type is not None:
        if movement_type not in MOVEMENT_TYPES:
            raise ValueError("Invalid movement type.")
        args += ["--where", "{{ Dimension('mrr_movement__movement_type') }} = '" + movement_type + "'"]
    return args


def _read_rows(csv_path: Path, metrics: list[str], group_by: list[str]) -> list[dict[str, Any]]:
    with csv_path.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        expected = set(metrics + group_by)
        if not reader.fieldnames or not expected.issubset(reader.fieldnames):
            raise RuntimeError("Unexpected MetricFlow result schema.")
        rows = []
        seen = set()
        for raw in reader:
            if len(rows) >= MAX_ROWS:
                raise ValueError("Query exceeds 200 result rows. Narrow the date range or grouping.")
            key = tuple(raw[d] for d in group_by)
            if key in seen:
                raise RuntimeError("Duplicate result grain; query was not returned.")
            seen.add(key)
            row = {d: raw[d] for d in group_by}
            for metric in metrics:
                value = raw[metric]
                if value in ("", None, "NaN", "nan", "NULL"):
                    row[metric] = None
                elif metric == "churned_customers":
                    row[metric] = int(float(value))
                else:
                    row[metric] = float(value)
            rows.append(row)
    return sorted(rows, key=lambda row: tuple(str(row[d]) for d in group_by))


def query_metrics(
    metrics: list[str],
    group_by: list[str],
    start_date: str,
    end_date: str,
    movement_type: str | None = None,
) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="semantic-query-") as folder:
        output = Path(folder) / "result.csv"
        args = build_arguments(metrics, group_by, start_date, end_date, movement_type, output)
        # The CLI uses the configured dbt profile, including its maximum_bytes_billed.
        # Serialize queries in an instance to avoid concurrent CLI artifact writes.
        if not _QUERY_LOCK.acquire(timeout=5):
            raise RuntimeError("Query service is busy; retry shortly.")
        try:
            subprocess.run(args, cwd=PROJECT_DIR, env=os.environ.copy(),
                           check=True, capture_output=True, text=True,
                           timeout=QUERY_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            raise RuntimeError("Metric query timed out.") from None
        except subprocess.CalledProcessError:
            # Never forward CLI logs, local paths, or credential details through MCP.
            raise RuntimeError("MetricFlow query failed; inspect server logs locally.") from None
        finally:
            _QUERY_LOCK.release()
        rows = _read_rows(output, metrics, group_by)
    return {
        "metrics": [get_metric_definition(metric) for metric in metrics],
        "group_by": group_by, "start_date": start_date, "end_date": end_date,
        "movement_type": movement_type,
        "dataset_type": "synthetic SaaS portfolio data",
        "snapshot_end": SNAPSHOT_END.isoformat(),
        "row_count": len(rows), "rows": rows,
        "source_version": _source_version(),
        "notes": ["MRR losses are signed negatives.", "The existing movement bridge can understate churn/reactivation across gaps; treat the current metrics as a demo, not certified finance KPIs.", "Do not infer causality from these aggregates."],
    }
