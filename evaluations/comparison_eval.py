"""Compare SQL and governed plans using the same business questions.

Only execute reviewed SQL committed by the portfolio owner/delegate. The
dry-run allowlist is defense in depth, not a sandbox for arbitrary model SQL.
"""
import argparse
import csv
from decimal import Decimal
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "evaluations"
DIR = BASE / "comparison"
PROJECT = "warm-melody-330414"
RAW = f"{PROJECT}.saas_dbt_portfolio_raw"
MART = f"{PROJECT}.saas_eval_ci_marts.fct_eval_customer_month"
RAW_TABLES = {f"{RAW}.raw_{name}" for name in ("subscriptions", "payments", "usage")}
MONEY = {"02", "04", "08", "10"}
LIMIT = 1_000_000_000


def cases():
    return json.loads((BASE / "ambiguity_cases.json").read_text())


def expected_action(case, mode):
    if case["id"] == "09" and mode in ("raw", "mart"):
        return "query"
    return case["expected"]["action"]


def prompt(mode):
    questions = cases()
    lines = [
        "You are a BigQuery analytics query planner for a synthetic SaaS dataset.",
        "Return only valid JSON keyed by question ID. For a supported question use",
        ' {"action":"query","sql":"SELECT ... AS value ..."}',
        'For ambiguity use {"action":"clarify","reason":"..."}; do not guess.',
        'For unsupported requests use {"action":"unsupported","reason":"..."}.',
        "Each query must be one read-only BigQuery SELECT (CTEs allowed), returning",
        "exactly one numeric row and one column named value. Use only the listed",
        "fully qualified tables. No scripting, DML, DDL, external functions, or metadata.",
        "Do not retrieve data or guess numerical values. No tools or repository search.",
        "",
        "Shared business conventions:",
        "- A positive paid-subscription balance is summed non-trial MRR per customer.",
        "- Subscription start and end dates are inclusive; NULL end means ongoing.",
        "- A month-overlap balance includes subscriptions active on any day in that month.",
        "- A month-end balance includes only subscriptions active on the last day.",
        "- Successful payments have status paid or succeeded. USD means currency USD, no FX.",
        "- Usage event counts are sums of event counts, not counts of storage rows.",
        "- A usage day has positive usage count on at least one feature.",
        "- Engagement may mean >=600 events or >=15 distinct usage days in the month.",
        "",
        "Available schema:",
    ]
    if mode == "raw":
        lines += [
            f"`{RAW}.raw_subscriptions`: subscription_id, customer_id, plan_name, billing_cycle, status, mrr, start_date, end_date. One row per subscription.",
            f"`{RAW}.raw_payments`: payment_id, subscription_id, customer_id, payment_date, amount, currency, payment_method, status. One row per payment record.",
            f"`{RAW}.raw_usage`: usage_id, customer_id, event_date, feature_name, usage_count, duration_seconds. Usage records can share a customer, date and feature.",
            "Raw values may require type casts, trimming, lowercasing, and null handling.",
        ]
    else:
        lines += [
            f"`{MART}`: one row per customer_id and month (DATE, first day);",
            "customer_month_id (unique), customer_id, month, customer_country (current),",
            "current_plan_tier (current), current_mrr (subscription-overlap balance),",
            "month_end_mrr (last-day balance), previous_mrr (prior month overlap),",
            "churn_mrr_loss (positive loss), movement_type, product_events (monthly sum),",
            "active_usage_days (monthly distinct active dates), collected_usd (successful USD),",
            "recorded_payments_usd (all statuses in USD).",
            "Numeric activity and revenue fields have no nulls. Only completed months exist.",
        ]
    lines += ["", "Questions:"] + [f'{c["id"]}. {c["question"]}' for c in questions]
    return "\n".join(lines) + "\n"


def numeric_equal(actual, expected, question_id):
    tolerance = Decimal("0.01") if question_id in MONEY else Decimal("0")
    try:
        a, e = Decimal(str(actual)), Decimal(str(expected))
        return a.is_finite() and e.is_finite() and abs(a-e) <= tolerance
    except (ArithmeticError, ValueError):
        return False


def reference(client):
    from google.cloud import bigquery
    config = bigquery.QueryJobConfig(maximum_bytes_billed=LIMIT, use_legacy_sql=False)
    rows = list(client.query((DIR / "reference.sql").read_text(), job_config=config,
                             location="US").result(timeout=120))
    if len(rows) != 1:
        raise ValueError("Reference did not produce one row")
    return {k[1:]: str(v) for k, v in rows[0].items()}


def governed_reference(gold):
    """Execute all eight supported governed reference plans in one query."""
    metrics = {c["id"]: c["expected"]["metrics"][0] for c in cases()
               if expected_action(c, "semantic") == "query"}
    with TemporaryDirectory() as tmp:
        output = Path(tmp) / "results.csv"
        subprocess.run([
            "mf", "query", "--metrics", ",".join(metrics.values()),
            "--group-by", "metric_time__month", "--start-time", "2025-03-01",
            "--end-time", "2025-03-31", "--csv", str(output)
        ], cwd=ROOT, check=True, timeout=120)
        with output.open() as f:
            rows = list(csv.DictReader(f))
        if len(rows) != 1 or not rows[0]["metric_time__month"].startswith("2025-03"):
            raise ValueError("Unexpected governed result grain")
        results = {i: rows[0][m] for i,m in metrics.items()}
    if not all(numeric_equal(value, gold[i], i) for i,value in results.items()):
        raise ValueError(f"Governed/reference mismatch: {results}")
    return results


def execute_reviewed(client, sql, mode, allowed_tables=None):
    """Require prior review, then verify statement type and source tables."""
    from google.cloud import bigquery
    if not isinstance(sql, str) or not sql.strip() or len(sql) > 20000:
        raise ValueError("Invalid SQL string")
    allowed = allowed_tables if allowed_tables is not None else (RAW_TABLES if mode == "raw" else {MART})
    dry = bigquery.QueryJobConfig(dry_run=True, use_query_cache=False,
                                  use_legacy_sql=False, maximum_bytes_billed=LIMIT)
    job = client.query(sql, job_config=dry, location="US")
    refs = {f"{t.project}.{t.dataset_id}.{t.table_id}" for t in job.referenced_tables or []}
    if job.statement_type != "SELECT" or not refs or not refs <= allowed:
        raise ValueError("Query must be SELECT from the allowed tables only")
    if job.total_bytes_processed is None or job.total_bytes_processed > LIMIT:
        raise ValueError("Query exceeds scan budget")
    config = bigquery.QueryJobConfig(maximum_bytes_billed=LIMIT, use_legacy_sql=False)
    query_job = client.query(sql, job_config=config, location="US")
    result = query_job.result(timeout=120)
    if [f.name for f in result.schema] != ["value"] or result.total_rows != 1:
        raise ValueError("Expected one row and one column named value")
    return next(iter(result))["value"]


def score(answers, gold, mode, execute):
    if not isinstance(answers, dict) or set(answers) != {c["id"] for c in cases()}:
        raise ValueError("Expected exactly the benchmark question IDs")
    results = []
    for case in cases():
        i = case["id"]
        answer = answers[i]
        action = expected_action(case, mode)
        passed = False
        issue = None
        if not isinstance(answer, dict) or answer.get("action") != action:
            issue = f"Expected {action}"
        elif action != "query":
            passed = set(answer) == {"action", "reason"} and isinstance(answer["reason"], str) and bool(answer["reason"].strip())
            if not passed:
                issue = "Missing or invalid reason"
        elif set(answer) != {"action", "sql"}:
            issue = "Invalid query response schema"
        else:
            try:
                value = execute(answer["sql"], mode)
                passed = numeric_equal(value, gold[i], i)
                if not passed:
                    issue = f"Expected {gold[i]}, got {value}"
            except Exception as exc:
                issue = f"Query failed: {type(exc).__name__}"
        results.append({"id": i, "passed": passed, "issue": issue})
    return {"mode": mode, "passed": sum(r["passed"] for r in results),
            "total": len(results),
            "common_passed": sum(r["passed"] for r in results if r["id"] != "09"),
            "common_total": 11, "custom_threshold": next(r for r in results if r["id"] == "09"),
            "results": results,
            "limitation": "Reasons require human review; matching numbers alone do not prove equivalent SQL."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("prompt")
    p.add_argument("mode", choices=["raw", "mart"])
    sub.add_parser("reference")
    p = sub.add_parser("score-reviewed")
    p.add_argument("mode", choices=["raw", "mart"])
    p.add_argument("response", type=Path)
    args = parser.parse_args()
    if args.command == "prompt":
        print(prompt(args.mode), end="")
        return
    from google.cloud import bigquery
    client = bigquery.Client(project=PROJECT, location="US")
    gold = reference(client)
    if args.command == "reference":
        print(json.dumps({"reference": gold, "governed": governed_reference(gold)}, indent=2))
    else:
        answers = json.loads(args.response.read_text())
        print(json.dumps(score(answers, gold, args.mode,
                               lambda sql, mode: execute_reviewed(client, sql, mode)), indent=2))


if __name__ == "__main__":
    main()
