"""Score externally generated plans, not guesses about a model's internal reasoning.

Usage: python -m evaluations.evaluate_plans path/to/plans.json
JSON is an object mapping each case ID to a plan (metric, start, end, grain, by_feature).
"""
import argparse
import json
from pathlib import Path

from analytics.service import query

HERE = Path(__file__).parent

def evaluate(plans):
    cases = json.loads((HERE / "cases.json").read_text())
    report = []
    for case in cases:
        plan = plans.get(case["id"])
        plan_ok = plan == case["expected_plan"]
        answer_ok = False
        error = None
        if isinstance(plan, dict):
            try:
                if set(plan) != set(case["expected_plan"]):
                    raise ValueError("Plan keys do not match the allowed schema.")
                answer_ok = query(**plan, backend="fixture")["rows"] == case["expected_rows"]
            except (ValueError, TypeError, KeyError, RuntimeError) as e:
                error = str(e)
        report.append(dict(id=case["id"], plan_match=plan_ok, answer_match=answer_ok, error=error))
    return {"passed": sum(r["plan_match"] and r["answer_match"] for r in report),
            "total": len(report), "cases": report}

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("plans", type=Path)
    args = parser.parse_args()
    results = evaluate(json.loads(args.plans.read_text()))
    print(json.dumps(results, indent=2))
    raise SystemExit(0 if results["passed"] == results["total"] else 1)
