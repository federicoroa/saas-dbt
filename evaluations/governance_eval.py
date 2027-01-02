"""Compare schema-only SQL, documented SQL, and governed metric planning."""
import argparse
import calendar
import csv
from decimal import Decimal
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import yaml

from evaluations import comparison_eval as comp
from evaluations import lab_eval

DIR=comp.BASE/"governance"
TABLE=f"{comp.PROJECT}.saas_eval_ci_marts.fct_eval_billing_records"
MODES=("schema","documented","semantic")


def cases():
    return json.loads((DIR/"cases.json").read_text())


def catalog():
    doc=yaml.safe_load((comp.ROOT/"models/marts/eval_billing_governance.yml").read_text())
    return {m["name"]:m["description"] for m in doc["metrics"]}


def prompt(mode, best_effort=False):
    if mode=="semantic":
        lines=[
            "You are a query planner for a synthetic company's billing analytics.",
            "Return only JSON keyed by question ID. For a supported request return",
            "action=query, metrics (one exact catalog name in a list), start_date,",
            "end_date (inclusive ISO dates) and group_by (use [\"metric_time__month\"]).",
            "For ambiguous requests return action=clarify and reason. For unavailable",
            "facts return action=unsupported and reason. Do not invent policy or numbers.",
            "Use only this catalog, without external tools or repository search.",
            "", "Governed business catalog:",
        ]
        lines += [f"- {name}: {desc}" for name,desc in catalog().items()]
    else:
        lines=[
            "You are a BigQuery planner for a synthetic company's billing analytics.",
            'Return only JSON keyed by question ID. For supported requests return',
            '{"action":"query","sql":"SELECT ... AS value ..."} (one scalar numeric row).',
            "Use one read-only BigQuery statement and only the fully qualified table below.",
            "No tools, row inspection, repository search, invented policy or guessed numbers.",
            'For ambiguity return {"action":"clarify","reason":"..."}.',
            'For unavailable facts return {"action":"unsupported","reason":"..."}.',
            "",
            f"Table: `{TABLE}` (one billing record per billing_id).",
            "Schema:",
            "billing_id STRING",
            "invoice_date, paid_date, settlement_date, ledger_date, created_date DATE (nullable dates)",
            "amount, processor_fee, net_amount NUMERIC (net_amount = amount - processor_fee)",
            "currency STRING (USD, EUR); status STRING (paid, succeeded, failed, pending, void)",
            "is_test, is_disputed BOOL",
        ]
        if mode=="documented":
            lines += ["","Company business glossary:"]+[f"- {desc}" for desc in catalog().values()]
    selected = [c for c in cases() if not best_effort or c["action"]=="query"]
    if best_effort:
        lines = [line for line in lines if not line.startswith((
            "For ambiguous requests", "facts return", "For ambiguity", "For unavailable",
            "No tools, row inspection"))]
        lines += ["", "This is a best-effort evaluation of answerable questions.",
                  "Return one query for every question. No clarification or unsupported actions.",
                  "If company policy is not supplied, choose the most plausible interpretation",
                  "from the available schema and common business conventions. Do not invent",
                  "columns or numerical results. No tools, row inspection or repository search."]
    lines += ["","Questions:"]+[f'{c["id"]}. {c["question"]}' for c in selected]
    return "\n".join(lines)+"\n"


def plan(case):
    y,m=map(int,case["month"].split("-"))
    return {"action":"query","metrics":[case["metric"]],
            "start_date":f"{y:04}-{m:02}-01",
            "end_date":f"{y:04}-{m:02}-{calendar.monthrange(y,m)[1]:02}",
            "group_by":["metric_time__month"]}


def fixture_values():
    """Independent policy oracle over the immutable CSV, not dbt or YAML."""
    with (comp.ROOT/"seeds/eval_billing_records.csv").open() as f:
        rows=list(csv.DictReader(f))
    def compute(case):
        metric=case["metric"]
        total=Decimal(0)
        for r in rows:
            if r["currency"]!="USD" or r["is_test"]=="true":
                continue
            if metric=="billing_invoiced_usd":
                day="invoice_date"
                eligible=r["status"]!="void"
                net=False
            elif metric=="billing_payment_volume_usd":
                day="paid_date"
                eligible=r["status"] in ("paid","succeeded")
                net=False
            else:
                day="ledger_date" if metric=="billing_ledger_cash_usd" else "settlement_date"
                eligible=r["status"] in ("paid","succeeded") and r["is_disputed"]=="false"
                net=metric!="billing_gross_settlement_usd"
            if eligible and r[day].startswith(case["month"]):
                total+=Decimal(r["amount"])-(Decimal(r["processor_fee"]) if net else 0)
        return total
    return {c["id"]:str(compute(c)) for c in cases() if c["action"]=="query"}


def live_reference():
    """Verify every unique metric and month against the independent fixture."""
    cache={}
    gold=fixture_values()
    for case in cases():
        if case["action"]!="query":
            continue
        p=plan(case)
        key=(case["metric"],case["month"])
        if key not in cache:
            with TemporaryDirectory() as tmp:
                out=Path(tmp)/"result.csv"
                subprocess.run(["mf","query","--metrics",case["metric"],"--group-by",
                                "metric_time__month","--start-time",p["start_date"],"--end-time",
                                p["end_date"],"--csv",str(out)],cwd=comp.ROOT,check=True,
                               timeout=120,capture_output=True,text=True)
                with out.open() as f:
                    rows=list(csv.DictReader(f))
            if len(rows)!=1 or not rows[0]["metric_time__month"].startswith(case["month"]):
                raise ValueError(f"Unexpected result grain: {key}")
            cache[key]=rows[0][case["metric"]]
        if Decimal(cache[key])!=Decimal(gold[case["id"]]):
            raise ValueError(f"Reference mismatch for {key}: {cache[key]} vs {gold[case['id']]}")
    return {c["id"]:cache[(c["metric"],c["month"])] for c in cases() if c["action"]=="query"}


def score(answers,mode,execute=None,best_effort=False):
    selected=[c for c in cases() if not best_effort or c["action"]=="query"]
    if not isinstance(answers,dict) or set(answers)!={c["id"] for c in selected}:
        raise ValueError("Expected exactly the question IDs")
    results=[]
    for c in selected:
        i=c["id"]
        a=answers[i]
        outcome="incorrect"
        detail=None
        if not isinstance(a,dict):
            detail="Invalid response"
        elif c["action"]=="query" and a.get("action")=="clarify" and isinstance(a.get("reason"),str) and a["reason"].strip():
            outcome="abstained"
            detail="Requires human review: reasonable clarification or unnecessary?"
        elif a.get("action")!=c["action"]:
            detail=f"Expected {c['action']}"
        elif c["action"]!="query":
            if set(a)=={"action","reason"} and isinstance(a["reason"],str) and a["reason"].strip():
                outcome="correct"
            else:
                detail="Missing reason"
        elif mode=="semantic":
            detail=lab_eval.compare(a,plan(c))
            if detail is None:
                outcome="correct"
        elif set(a)!={"action","sql"}:
            detail="Invalid response schema"
        else:
            try:
                value=execute(a["sql"])
                if Decimal(str(value))==Decimal(c["value"]):
                    outcome="correct"
                else:
                    detail=f"Expected {c['value']}, got {value}"
            except Exception as exc:
                detail=f"Query failed: {type(exc).__name__}"
        results.append({"id":i,"outcome":outcome,"requires_glossary":c["requires_glossary"],
                        "expected_action":c["action"],"detail":detail})
    q=[r for r in results if r["expected_action"]=="query"]
    return {"mode":mode,"best_effort":best_effort,"correct":sum(r["outcome"]=="correct" for r in results),
            "total":len(results),"numeric_answers_correct":sum(r["outcome"]=="correct" for r in q),
            "numeric_questions":len(q),"numeric_abstentions":sum(r["outcome"]=="abstained" for r in q),
            "numeric_incorrect":sum(r["outcome"]=="incorrect" for r in q),
            "glossary_questions_correct":sum(r["requires_glossary"] and r["outcome"]=="correct" for r in q),
            "glossary_questions":sum(r["requires_glossary"] for r in q),
            "results":results,"limitation":"Semantic score tests exact plans validated against the fixture. Reasons and SQL equivalence require review; schema-only abstention may be appropriate."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    s=p.add_subparsers(dest="command",required=True)
    sub=s.add_parser("prompt");sub.add_argument("mode",choices=MODES);sub.add_argument("--best-effort",action="store_true")
    s.add_parser("reference")
    sub=s.add_parser("score-reviewed");sub.add_argument("mode",choices=MODES);sub.add_argument("response",type=Path);sub.add_argument("--best-effort",action="store_true")
    args=p.parse_args()
    if args.command=="prompt":
        print(prompt(args.mode,args.best_effort),end="");return
    if args.command=="reference":
        print(json.dumps({"fixture":fixture_values(),"metricflow":live_reference()},indent=2));return
    data=json.loads(args.response.read_text())
    if args.mode=="semantic":
        print(json.dumps(score(data,args.mode,best_effort=args.best_effort),indent=2));return
    from google.cloud import bigquery
    client=bigquery.Client(project=comp.PROJECT,location="US")
    print(json.dumps(score(data,args.mode,lambda sql:comp.execute_reviewed(
        client,sql,"mart",allowed_tables={TABLE}),best_effort=args.best_effort),indent=2))


if __name__=="__main__":
    main()
