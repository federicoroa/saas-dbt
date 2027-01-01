"""Single governed query boundary, with fixture and MetricFlow backends."""
import csv
import json
import os
import subprocess
from datetime import date
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml

ROOT = Path(__file__).resolve().parents[1]
SPEC = yaml.safe_load((ROOT / "models/marts/governed_metrics.yml").read_text())
METRICS = {m["name"].removeprefix("portfolio_"): m for m in SPEC["metrics"]}
MEASURES = {m["name"].removeprefix("portfolio_"): (s, m) for s in SPEC["semantic_models"] for m in s["measures"]}

def catalog():
    return [
        {"name": name, "metricflow_name": metric["name"], "description": metric["description"],
         "allowed_grains": ["month"] if is_mrr(name) else ["day", "month"],
         "feature_breakdown": not is_mrr(name)}
        for name, metric in METRICS.items()
    ]

def is_mrr(name):
    return MEASURES[name][0]["name"] == "governed_mrr"

def parse_date(value):
    if not isinstance(value, str):
        raise ValueError("Dates must be YYYY-MM-DD.")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise ValueError("Dates must be YYYY-MM-DD.") from None
    if parsed.isoformat() != value:
        raise ValueError("Dates must be YYYY-MM-DD.")
    return parsed

def validate(metric, start, end, grain, by_feature):
    if not isinstance(metric, str) or metric not in METRICS:
        raise ValueError("Unknown metric. Call list_metrics to discover supported metrics.")
    start, end = parse_date(start), parse_date(end)
    if start < date(2000, 1, 1) or end < start or (end - start).days > 366:
        raise ValueError("Choose an ordered date range of at most 367 days starting in 2000 or later.")
    if not isinstance(by_feature, bool):
        raise ValueError("by_feature must be a boolean.")
    if grain not in ("day", "month"):
        raise ValueError("Supported time grains: day and month.")
    if is_mrr(metric):
        from calendar import monthrange
        if grain != "month" or by_feature:
            raise ValueError("MRR supports month grain only, without feature breakdown.")
        if start.day != 1 or end.day != monthrange(end.year, end.month)[1]:
            raise ValueError("MRR requires complete calendar-month boundaries.")
        if end >= date.today().replace(day=1):
            raise ValueError("MRR excludes the current and future months.")
    return start, end

def fixture_query(metric, start, end, grain, by_feature):
    """Synthetic data only. Reuse catalog aggregation; do not imply warehouse execution."""
    fixture = json.loads((ROOT / "evaluations/fixture.json").read_text())
    semantic_model, measure = MEASURES[metric]
    source = fixture[semantic_model["name"]]
    buckets = {}
    for row in source:
        day = parse_date(row["date"])
        if not start <= day <= end:
            continue
        key = (day.isoformat() if grain == "day" else day.replace(day=1).isoformat(),
               row.get("feature_name") if by_feature else None)
        buckets.setdefault(key, []).append(row)
    results = []
    for (period, feature), rows in sorted(buckets.items()):
        if measure["agg"] == "count_distinct":
            value = len({r["customer_id"] for r in rows if r["total_usage_count"] > 0})
        else:
            value = sum(Decimal(str(r[measure["expr"]])) for r in rows)
            value = int(value) if value == value.to_integral_value() else float(value)
        results.append({"period": period, **({"feature_name": feature} if by_feature else {}), "value": value})
    return results

def metricflow_query(metric, start, end, grain, by_feature):
    group = "metric_time__" + grain
    if by_feature:
        group += ",portfolio_daily_usage_id__feature_name"
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "result.csv"
        metricflow_name = METRICS[metric]["name"]
        command = ["mf", "query", "--metrics", metricflow_name, "--group-by", group,
                   "--start-time", start.isoformat(), "--end-time", end.isoformat(),
                   "--csv", str(path)]
        try:
            subprocess.run(command, cwd=ROOT, check=True, capture_output=True, timeout=90)
        except (OSError, subprocess.SubprocessError):
            raise RuntimeError("MetricFlow query failed; check your local dbt profile, installation and logs.") from None
        if not path.exists():
            raise RuntimeError("MetricFlow did not produce a CSV.")
        with path.open(newline="") as handle:
            results = []
            time_column = "metric_time__" + grain
            for record in csv.DictReader(handle):
                row = {k.lower(): v for k, v in record.items()}
                # MetricFlow emits date-like strings; retain ISO date and numerical values.
                period = row.get(time_column) or row.get("metric_time")
                if period is None or metricflow_name not in row:
                    raise RuntimeError("Unexpected MetricFlow CSV schema.")
                number = row[metricflow_name]
                value = None if number in (None, "") else float(Decimal(number))
                feature = row.get("portfolio_daily_usage_id__feature_name")
                if by_feature and "portfolio_daily_usage_id__feature_name" not in row:
                    raise RuntimeError("Unexpected MetricFlow feature breakdown.")
                results.append({"period": period[:10],
                                **({"feature_name": feature} if by_feature else {}),
                                "value": value})
            return results

def query(metric, start, end, grain="month", by_feature=False, *, backend=None):
    start, end = validate(metric, start, end, grain, by_feature)
    backend = backend or os.environ.get("SAAS_ANALYTICS_BACKEND", "fixture")
    if backend not in ("fixture", "metricflow"):
        raise ValueError("Unsupported backend.")
    runner = fixture_query if backend == "fixture" else metricflow_query
    return {"metric": metric, "definition": METRICS[metric]["description"],
            "backend": backend, "synthetic": backend == "fixture",
            "date_range": {"start": start.isoformat(), "end": end.isoformat()},
            "grain": grain, "rows": runner(metric, start, end, grain, by_feature)}
