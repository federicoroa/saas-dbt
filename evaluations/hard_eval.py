"""Cross-fact, date semantics, and non-additive benchmark; no new tables."""
import argparse
import csv
from decimal import Decimal
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from evaluations import comparison_eval as comp, lab_eval

DIR = comp.BASE / "hard"
MODES = ("raw", "mart", "semantic")


def cases():
    return json.loads((DIR / "cases.json").read_text())


def action(case, mode):
    return case["semantic"]["action"] if mode == "semantic" else case[mode]


def prompt(mode):
    if mode == "semantic":
        header = lab_eval.prompt("ambiguity").split("Available metrics:", 1)[0]
        header += "Available metrics:\n" + "\n".join(
            f"- {n}: {d}" for n,d in sorted(lab_eval.catalog("hard").items())
        )
    else:
        header = comp.prompt(mode).split("\nQuestions:", 1)[0]
        if mode == "raw":
            header += (
                f"\n`{comp.RAW}.raw_customers`: customer_id, company_name, industry, country, employee_band, signup_date, plan_tier, is_active. One current record per customer; attributes are not historical snapshots.\n"
                "Usage dates use positive total usage for a customer-date-feature, after aggregating records sharing those keys.\n"
                "Payment date and subscription start date are different fields.\n"
            )
    return header.rstrip() + "\n\nQuestions:\n" + "\n".join(
        f'{c["id"]}. {c["question"]}' for c in cases()
    ) + "\n"


def reference(client):
    from google.cloud import bigquery
    conf = bigquery.QueryJobConfig(maximum_bytes_billed=comp.LIMIT,use_legacy_sql=False)
    rows = list(client.query((DIR / "reference.sql").read_text(),job_config=conf,
                             location="US").result(timeout=120))
    if len(rows)!=1:
        raise ValueError("Expected one reference row")
    return {k[1:]:str(v) for k,v in rows[0].items()}


def equal(value, expected, kind):
    try:
        a,b=Decimal(str(value)),Decimal(str(expected))
        tolerance=Decimal("0.01") if kind=="money" else Decimal("0")
        return a.is_finite() and b.is_finite() and abs(a-b)<=tolerance
    except (ArithmeticError,ValueError):
        return False


def validate_governed(gold):
    supported=[c for c in cases() if action(c,"semantic")=="query"]
    names=[c["semantic"]["metrics"][0] for c in supported]
    with TemporaryDirectory() as tmp:
        output=Path(tmp)/"result.csv"
        subprocess.run(["mf","query","--metrics",",".join(names),"--group-by",
                        "metric_time__month","--start-time","2025-03-01","--end-time",
                        "2025-03-31","--csv",str(output)],cwd=comp.ROOT,check=True,timeout=120)
        with output.open() as f:
            rows=list(csv.DictReader(f))
    if len(rows)!=1 or not rows[0]["metric_time__month"].startswith("2025-03"):
        raise ValueError("Unexpected governed result grain")
    results={c["id"]:rows[0][name] for c,name in zip(supported,names)}
    if not all(equal(results[c["id"]],gold[c["id"]],c["kind"]) for c in supported):
        raise ValueError(f"Governed/reference mismatch: {results}")
    return results


def score(answers,gold,mode,execute=None):
    if not isinstance(answers,dict) or set(answers)!={c["id"] for c in cases()}:
        raise ValueError("Expected exactly the benchmark question IDs")
    results=[]
    for c in cases():
        i=c["id"]
        a=answers[i]
        required=action(c,mode)
        issue=None
        if not isinstance(a,dict) or a.get("action")!=required:
            issue=f"Expected {required}"
        elif required!="query":
            if set(a)!={"action","reason"} or not isinstance(a["reason"],str) or not a["reason"].strip():
                issue="Missing or invalid reason"
        elif mode=="semantic":
            issue=lab_eval.compare(a,c["semantic"])
        elif set(a)!={"action","sql"}:
            issue="Invalid SQL response schema"
        else:
            try:
                value=execute(a["sql"],mode)
                if not equal(value,gold[i],c["kind"]):
                    issue=f"Expected {gold[i]}, got {value}"
            except Exception as exc:
                issue=f"Query failed: {type(exc).__name__}"
        shared=len({action(c,m) for m in MODES})==1
        results.append({"id":i,"expected_action":required,"passed":issue is None,
                        "shared_coverage":shared,"issue":issue})
    return {"mode":mode,"passed":sum(r["passed"] for r in results),"total":len(results),
            "shared_passed":sum(r["passed"] and r["shared_coverage"] for r in results),
            "shared_total":sum(r["shared_coverage"] for r in results),
            "query_coverage":sum(action(c,mode)=="query" for c in cases()),
            "results":results,"limitation":"Reasons and SQL equivalence need human review."}


def check_ungrouped_usage_plan(answer, gold):
    """Post-hoc check of the submitted Q08 plan; do not change frozen labels."""
    expected = {"action": "query", "metrics": ["portfolio_active_customers"],
                "start_date": "2025-01-01", "end_date": "2025-03-31", "group_by": []}
    if answer != expected:
        return {"verified": False, "reason": "Not the reviewed ungrouped Q08 plan"}
    try:
        with TemporaryDirectory() as tmp:
            output = Path(tmp) / "result.csv"
            subprocess.run(["mf", "query", "--metrics", "portfolio_active_customers",
                            "--start-time", "2025-01-01", "--end-time", "2025-03-31",
                            "--csv", str(output)], cwd=comp.ROOT, check=True, timeout=120,
                           capture_output=True, text=True)
            with output.open() as f:
                rows = list(csv.DictReader(f))
        if len(rows) != 1:
            return {"verified": False, "reason": "Not a scalar result"}
        value = rows[0]["portfolio_active_customers"]
        return {"verified": equal(value, gold["08"], "count"),
                "actual": value, "expected": gold["08"],
                "interface": "MetricFlow CLI (not the deployed MCP contract)"}
    except (OSError, KeyError, subprocess.SubprocessError) as exc:
        return {"verified": False, "reason": type(exc).__name__}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="command",required=True)
    s=sub.add_parser("prompt");s.add_argument("mode",choices=MODES)
    sub.add_parser("reference")
    s=sub.add_parser("score-reviewed");s.add_argument("mode",choices=MODES);s.add_argument("response",type=Path)
    args=p.parse_args()
    if args.command=="prompt":
        print(prompt(args.mode),end="");return
    from google.cloud import bigquery
    client=bigquery.Client(project=comp.PROJECT,location="US")
    gold=reference(client)
    if args.command=="reference":
        print(json.dumps({"reference":gold,"governed":validate_governed(gold)},indent=2))
    else:
        data=json.loads(args.response.read_text())
        result = score(data,gold,args.mode,lambda sql,mode:comp.execute_reviewed(
            client,sql,mode,allowed_tables=comp.RAW_TABLES|{f"{comp.RAW}.raw_customers"} if mode=="raw" else {comp.MART}))
        if args.mode == "semantic":
            check = check_ungrouped_usage_plan(data.get("08"), gold)
            result["posthoc_q08"] = check
            result["posthoc_passed"] = result["passed"] + int(check["verified"] and not next(
                r["passed"] for r in result["results"] if r["id"] == "08"))
        print(json.dumps(result,indent=2))


if __name__=="__main__":
    main()
