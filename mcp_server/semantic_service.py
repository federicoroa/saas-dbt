"""Bounded, read-only access to original and extended SaaS MetricFlow metrics."""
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
PORTFOLIO_FILE = PROJECT_DIR / "models/marts/governed_metrics.yml"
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


def _families() -> dict[str, tuple[dict[str, Any], str, Path]]:
    original = yaml.safe_load(SEMANTIC_FILE.read_text())
    portfolio = yaml.safe_load(PORTFOLIO_FILE.read_text())
    result = {m["name"]: (m, "fct_mrr_movements", SEMANTIC_FILE)
              for m in original["metrics"]}
    measure_models = {
        m["name"]: model["model"].split("'")[1]
        for model in portfolio["semantic_models"] for m in model["measures"]
    }
    for metric in portfolio["metrics"]:
        name = metric["name"]
        if name in result or not name.startswith("portfolio_"):
            raise RuntimeError("Invalid portfolio metric namespace.")
        result[name] = (metric, measure_models[metric["type_params"]["measure"]], PORTFOLIO_FILE)
    return result


def _catalog() -> dict[str, dict[str, Any]]:
    return {name: item[0] for name, item in _families().items()}


def list_metrics() -> list[dict[str, Any]]:
    return [
        {"name": m["name"], "label": m.get("label"), "description": m.get("description"), "type": m["type"]}
        for m in _catalog().values()
    ]


def get_metric_definition(metric: str) -> dict[str, Any]:
    families = _families()
    if metric not in families:
        raise ValueError("Unknown metric; use list_metrics.")
    definition, model, source = families[metric]
    return {**definition, "source_model": model, "source_version": _source_version(source)}


def _source_version(source: Path | None = None) -> str:
    return hashlib.sha256((source or SEMANTIC_FILE).read_bytes()).hexdigest()


def _validate_metrics(metrics: list[str]) -> None:
    if not metrics or len(metrics) > 8 or len(set(metrics)) != len(metrics):
        raise ValueError("Select 1–8 distinct metric names.")
    if set(metrics) - set(_catalog()):
        raise ValueError("Unknown metric; use list_metrics.")


def _family(metrics: list[str]) -> str:
    _validate_metrics(metrics)
    catalog = _families()
    models = {catalog[metric][1] for metric in metrics}
    if len(models) != 1:
        raise ValueError("Query one metric family at a time: original MRR, portfolio MRR, or portfolio usage.")
    return models.pop()


def _dimensions(model: str) -> dict[str, str]:
    if model == "fct_mrr_movements":
        return DIMENSIONS
    if model == "fct_governed_mrr_movements":
        return {"metric_time__month": "Monthly metric time."}
    if model == "fct_daily_usage":
        return {
            "metric_time__day": "Daily metric time.",
            "metric_time__month": "Monthly metric time.",
            "portfolio_daily_usage_id__feature_name": "Product feature name.",
        }
    raise RuntimeError("Unsupported semantic model.")


def list_dimensions(metrics: list[str]) -> dict[str, Any]:
    model = _family(metrics)
    return {
        "dimensions": [{"name": name, "description": description}
                       for name, description in _dimensions(model).items()],
        "movement_types": sorted(MOVEMENT_TYPES) if model == "fct_mrr_movements" else [],
        "note": "Use complete calendar months for MRR; usage supports daily or monthly grain. "
                "Movement-type filtering is available only for the original MRR model.",
    }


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
    model = _family(metrics)
    if not group_by or len(set(group_by)) != len(group_by) or set(group_by) - _dimensions(model).keys():
        raise ValueError("Use one or more distinct supported dimensions from list_dimensions.")
    if {"metric_time__day", "metric_time__month"}.issubset(group_by):
        raise ValueError("Choose only one time grain.")
    start, end = _parse_date(start_date), _parse_date(end_date)
    if not SNAPSHOT_START <= start <= end <= SNAPSHOT_END:
        raise ValueError("Choose dates between 2023-01-01 and 2026-12-31.")
    # Movement amounts are month-level; require complete months.
    if model != "fct_daily_usage" and (start.day != 1 or (end + timedelta(days=1)).day != 1):
        raise ValueError("Use complete calendar months.")
    args = [
        "mf", "query", "--metrics", ",".join(metrics),
        "--group-by", ",".join(group_by),
        "--start-time", start_date, "--end-time", end_date,
        "--limit", str(MAX_ROWS+1), "--csv", str(csv_path),
    ]
    if movement_type is not None:
        if model != "fct_mrr_movements":
            raise ValueError("Movement-type filters are available only for the original MRR model.")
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
                elif metric in {"churned_customers", "portfolio_active_customers", "portfolio_product_events"}:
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
    definitions = [get_metric_definition(metric) for metric in metrics]
    notes = ["MRR losses are signed negatives.", "Do not infer causality from these aggregates."]
    if _family(metrics) == "fct_mrr_movements":
        notes.append("The original movement bridge can understate churn/reactivation across gaps; treat the current metrics as a demo, not certified finance KPIs.")
    elif _family(metrics) == "fct_governed_mrr_movements":
        notes.append("The portfolio movement bridge includes interior zero-MRR gaps; monthly overlap is not a month-end snapshot.")
    else:
        notes = ["Active customers are distinct within the selected result grain; do not sum distinct counts across periods or features."]
    return {
        "metrics": definitions,
        "group_by": group_by, "start_date": start_date, "end_date": end_date,
        "movement_type": movement_type,
        "dataset_type": "synthetic SaaS portfolio data",
        "snapshot_end": SNAPSHOT_END.isoformat(),
        "row_count": len(rows), "rows": rows,
        "source_version": definitions[0]["source_version"],
        "notes": notes,
    }
