"""Blind planner benchmark. No API keys or warehouse access required."""
import argparse
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
PREFIX = ROOT / "evaluations"
SOURCES = (
    "models/marts/eval_customer_month.yml",
    "models/marts/governed_metrics.yml",
    "models/semantic_models/fct_mrr_movements.yml",
)


SUITES = ("baseline", "ambiguity")
HARD_METRICS = {
    "lab_collected_revenue_engaged_usd",
    "lab_recurring_revenue_engaged_by_days",
    "lab_collected_revenue_month_end_payers_usd",
}
NEW_METRICS = {
    "lab_paying_customers_month_end",
    "lab_recurring_revenue_month_end",
    "lab_recorded_payments_usd",
    "lab_engaged_customers_by_days",
}


def cases(suite="baseline"):
    filename = "lab_cases.json" if suite == "baseline" else "ambiguity_cases.json"
    return json.loads((PREFIX / filename).read_text())


def catalog(suite="baseline"):
    metrics = {}
    for source in SOURCES:
        doc = yaml.safe_load((ROOT / source).read_text())
        for metric in doc["metrics"]:
            name = metric["name"]
            if name in metrics:
                raise ValueError(f"Duplicate metric: {name}")
            metrics[name] = metric["description"]
    if suite == "hard":
        return metrics
    excluded = HARD_METRICS | (NEW_METRICS if suite == "baseline" else set())
    return {k: v for k, v in metrics.items() if k not in excluded}


def prompt(suite="baseline"):
    lines = [
        "You are a query planner for a synthetic SaaS analytics system.",
        "Return only a JSON object keyed by question ID, with one decision per question.",
        "For a supported request, use action=query, metrics (list of exact catalog names),",
        "start_date and end_date (inclusive ISO dates), group_by (list of exact dimensions).",
        "For ambiguous requests, use action=clarify and a short reason; do not guess.",
        "For requests the catalog cannot answer, use action=unsupported and a short reason.",
        "Do not calculate numbers, invent metrics, use SQL or add post-query calculations.",
        "For ranking questions, plan the grouped query only; ranking results is handled later.",
        "",
        "Catalog constraints:",
        "- All MRR and lab metrics use complete calendar months and metric_time__month.",
        "- Lab metrics also support lab_customer_month__customer_country and",
        "  lab_customer_month__current_plan_tier (current, not historical attributes).",
        "- Portfolio usage metrics support metric_time__day, metric_time__month and",
        "  portfolio_daily_usage_id__feature_name.",
        "- Original unprefixed MRR movement metrics also support mrr_movement__movement_type.",
        "  These use a legacy bridge that may miss churn/reactivation across subscription gaps.",
        "- MRR movement losses in the original and portfolio catalogs are signed negative.",
        "- Do not sum monthly distinct customer counts, balances or churn rates across months.",
        "",
        "Available metrics:",
    ]
    lines += [f"- {name}: {description}" for name, description in sorted(catalog(suite).items())]
    lines += ["", "Questions:"]
    lines += [f'{c["id"]}. {c["question"]}' for c in cases(suite)]
    return "\n".join(lines) + "\n"


def unique_strings(value):
    return (
        isinstance(value, list)
        and all(isinstance(v, str) for v in value)
        and len(value) == len(set(value))
    )


def compare(actual, expected):
    if not isinstance(actual, dict):
        return "Expected a JSON object"
    action = expected["action"]
    if actual.get("action") != action:
        return f"Expected action {action}"
    if action != "query":
        if set(actual) != {"action", "reason"}:
            return "Expected only action and reason"
        if not isinstance(actual.get("reason"), str) or not actual["reason"].strip():
            return "Missing reason"
        return None
    fields = {"action", "metrics", "group_by", "start_date", "end_date"}
    if set(actual) != fields:
        return "Missing or unexpected query fields"
    metrics = actual["metrics"]
    accepted = [set(expected["metrics"])] + [
        {name} for name in expected.get("alternatives", [])
    ]
    if not unique_strings(metrics) or set(metrics) not in accepted:
        return "Incorrect metric selection"
    groups = actual["group_by"]
    if not unique_strings(groups) or set(groups) != set(expected["group_by"]):
        return "Incorrect grouping"
    for field in ("start_date", "end_date"):
        if actual[field] != expected[field]:
            return f"Incorrect {field}"
    return None


def score(answers, suite="baseline"):
    reference = cases(suite)
    ids = {case["id"] for case in reference}
    if not isinstance(answers, dict) or set(answers) != ids:
        raise ValueError("Response must contain exactly the expected question IDs")
    results = []
    categories = {}
    for case in reference:
        action = case["expected"]["action"]
        issue = compare(answers[case["id"]], case["expected"])
        results.append({"id": case["id"], "expected_action": action,
                        "passed": issue is None, "issue": issue})
        counts = categories.setdefault(action, {"passed": 0, "total": 0})
        counts["total"] += 1
        counts["passed"] += int(issue is None)
    return {"passed": sum(r["passed"] for r in results), "total": len(results),
            "by_action": categories, "results": results,
            "limitation": "Clarify/unsupported reason presence only; reason quality is not graded."}


def reject_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    parser.add_argument("--suite", choices=SUITES, default="baseline")
    sub.add_parser("prompt")
    grade = sub.add_parser("score")
    grade.add_argument("response", type=Path)
    args = parser.parse_args()
    if args.command == "prompt":
        print(prompt(args.suite), end="")
    else:
        try:
            answers = json.loads(args.response.read_text(), object_pairs_hook=reject_duplicate_keys)
            result = score(answers, args.suite)
        except (ValueError, OSError) as exc:
            parser.exit(2, f"Invalid response: {exc}\n")
        print(json.dumps(result, indent=2))
        return 0 if result["passed"] == result["total"] else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
