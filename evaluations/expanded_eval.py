"""40-case benchmark: same physical marts, glossary vs metric execution.

No model inference here. Reference answers are computed independently from source
records; inference outputs are untrusted and must pass read-only validation.
"""
import calendar
import csv
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import time

import yaml
from evaluations import comparison_eval as comp

ROOT=comp.ROOT
DIR=ROOT/"evaluations/expanded"
MODES=("schema","documented","semantic")
DATASET=f"{comp.PROJECT}.saas_eval_ci_marts"
BILLING=f"{DATASET}.fct_billing_records"
CUSTOMER=f"{DATASET}.fct_customer_month"
TABLES={BILLING,CUSTOMER}
MONTHS=("2025-02","2025-03")
SCHEMA=f"""Tables:
`{BILLING}`: one invoice lifecycle record, at most one successful payment.
billing_id, account_id, invoice_id, payment_id STRING; created_date, invoice_date,
due_date, paid_date, settlement_date, ledger_date DATE; amount, processor_fee,
net_amount NUMERIC; currency, status, payment_method STRING; is_test, is_disputed BOOL;
days_to_payment, days_to_settlement, days_to_ledger INT64.
Currency USD or EUR; status paid, succeeded, failed, pending, void.
`{CUSTOMER}`: one row per customer_id and completed calendar month.
customer_month_id, customer_id, customer_country, current_plan_tier, movement_type STRING;
month DATE (first day), current_mrr, month_end_mrr, previous_mrr, churn_mrr_loss,
collected_usd, recorded_payments_usd NUMERIC; product_events, active_usage_days INT64.
The billing account IDs are not joinable to SaaS customer IDs. All dates ISO.
"""
def cases():
    return json.loads((DIR/"cases.json").read_text())

def catalog():
    selected={c["metric"] for c in cases()}
    result={}
    for filename in ["finance_billing.yml","eval_customer_month.yml"]:
        data=yaml.safe_load((ROOT/"models/marts"/filename).read_text())
        for metric in data["metrics"]:
            if metric["name"] in selected:
                result[metric["name"]]=metric["description"]
    if set(result)!=selected:
        raise ValueError("Missing governed metric")
    return dict(sorted(result.items()))

def prompt(mode, subset=None):
    subset=cases() if subset is None else subset
    header=("You are an analytics query planner for a synthetic SaaS company. "
            "Answer each question exactly once. Make your best guess from the available "
            "information; no follow-up questions. Return one outer JSON object with every question ID as a key; never return a single answer directly. "
            "Do not inspect data, use tools or guess numerical values.\n")
    if mode=="semantic":
        header+='Each question ID must map to an object shaped like {"action":"query","metrics":["exact_metric"],"start_date":"YYYY-MM-DD","end_date":"YYYY-MM-DD","group_by":["metric_time__month"]}. Dates inclusive; one complete calendar month. Use only this catalog.\n'
        header+="Governed definitions:\n"+"\n".join(f"- {name}: {desc}" for name,desc in catalog().items())
    elif mode in ("schema","documented"):
        header+='Each question ID must map to an object shaped like {"action":"query","sql":"SELECT ... AS value ..."}. One read-only BigQuery SELECT returning one numeric scalar called value; no external functions or other tables.\n'+SCHEMA
        if mode=="documented":
            header+="Company business glossary (same definitions as metric catalog):\n"+"\n".join("- "+desc for desc in catalog().values())
    else:
        raise ValueError("Unknown mode")
    return header+"\n\nQuestions:\n"+"\n".join(f'{c["id"]}. {c["question"]}' for c in subset)+"\n"

def plan(metric,month):
    y,m=map(int,month.split("-"))
    return {"action":"query","metrics":[metric],"start_date":month+"-01",
            "end_date":f"{month}-{calendar.monthrange(y,m)[1]:02}","group_by":["metric_time__month"]}

def finance_reference():
    """Independent Decimal-based oracle over the raw lifecycle CSV, not metric YAML."""
    with (ROOT/"seeds/billing_lifecycle.csv").open() as f:
        records=list(csv.DictReader(f))
    output={}
    for month in MONTHS:
        values={k:Decimal(0) for k in ("invoiced","payment_volume","cash_collected","gross_settlement","ledger_cash")}
        for r in records:
            if r["currency"]!="USD" or r["is_test"]=="true": continue
            gross=Decimal(r["amount"])
            net=gross-Decimal(r["processor_fee"])
            if r["status"]!="void" and r["invoice_date"].startswith(month):
                values["invoiced"]+=gross
            if r["status"] not in ("paid","succeeded"): continue
            if r["paid_date"].startswith(month): values["payment_volume"]+=gross
            if r["is_disputed"]=="true": continue
            if r["settlement_date"].startswith(month):
                values["cash_collected"]+=net
                values["gross_settlement"]+=gross
            if r["ledger_date"].startswith(month): values["ledger_cash"]+=net
        output.update({(f"finance_{k}_usd",month):v for k,v in values.items()})
    return output

def customer_reference(client):
    from google.cloud import bigquery
    cfg=bigquery.QueryJobConfig(maximum_bytes_billed=comp.LIMIT,use_legacy_sql=False)
    rows=list(client.query((DIR/"reference_customer.sql").read_text(),job_config=cfg,
                            location="US").result(timeout=120))
    if {str(r["month"])[:7] for r in rows}!=set(MONTHS) or len(rows)!=2:
        raise ValueError("Unexpected source reference grain")
    return {(k,str(r["month"])[:7]):v for r in rows for k,v in r.items() if k!="month"}

def equal(actual,expected,kind):
    if actual is None or expected is None:
        return actual is expected
    try:
        a,b=Decimal(str(actual)),Decimal(str(expected))
        tolerance={"count":Decimal(0),"money":Decimal("0.01"),"ratio":Decimal("0.000001")}[kind]
        return a.is_finite() and b.is_finite() and abs(a-b)<=tolerance
    except (InvalidOperation,ValueError,TypeError):
        return False

def metric_values(metric):
    """One live MetricFlow invocation for both months, only approved catalog names."""
    if metric not in catalog(): raise ValueError("Metric not in approved catalog")
    with TemporaryDirectory() as tmp:
        output=Path(tmp)/"metric.csv"
        subprocess.run(["mf","query","--metrics",metric,"--group-by","metric_time__month",
            "--start-time","2025-02-01","--end-time","2025-03-31","--csv",str(output)],
            cwd=ROOT,check=True,timeout=120,capture_output=True,text=True)
        with output.open() as f: rows=list(csv.DictReader(f))
    out={}
    for r in rows:
        month=r["metric_time__month"][:7]
        if month not in MONTHS or month in out: raise ValueError("Unexpected MetricFlow grain")
        raw=r[metric]
        out[month]=None if raw in ("","None","NULL","nan") else Decimal(raw)
    if set(out)!=set(MONTHS): raise ValueError("Missing MetricFlow month")
    return out

def references(client,metric_query=metric_values):
    gold=finance_reference()|customer_reference(client)
    live={m:metric_query(m) for m in catalog()}
    result={}
    for c in cases():
        metric,month=c["metric"],c["month"]
        value=gold[metric,month]
        got=live[metric][month]
        if not equal(got,value,c["kind"]):
            raise ValueError(f"Reference mismatch {c['id']}: source {value}, MetricFlow {got}")
        result[c["id"]]=None if value is None else str(value)
    return result,live

def safe_sql(sql):
    """Conservative AST gate before BigQuery dry run; not a security sandbox.
    Only SELECTs, CTEs, approved physical tables, and vetted built-in functions.
    """
    import sqlglot
    from sqlglot import exp
    if not isinstance(sql,str) or not sql.strip() or len(sql)>16000:
        raise ValueError("Invalid SQL")
    if any(x in sql for x in (";","--","/*","*/","@","$")):
        raise ValueError("Multi-statement, comments, parameters or decorators forbidden")
    trees=sqlglot.parse(sql,read="bigquery")
    if len(trees)!=1 or not isinstance(trees[0],exp.Select):
        raise ValueError("Only SELECT supported")
    tree=trees[0]
    aliases={x.alias_or_name.lower() for x in tree.find_all(exp.CTE)}
    physical=set()
    for table in tree.find_all(exp.Table):
        if not isinstance(table.this,exp.Identifier):
            raise ValueError("Table-valued functions forbidden")
        if not table.catalog and not table.db and table.name.lower() in aliases: continue
        name=".".join([table.catalog,table.db,table.name])
        if name not in TABLES: raise ValueError("Table not permitted")
        physical.add(name)
    if not physical: raise ValueError("No physical table")
    # Unknown/qualified routines (including remote UDFs) fail closed.
    allowed={"ABS","AVG","CAST","TRY_CAST","SAFE_CAST","CASE","COALESCE","COUNT","COUNT_IF",
        "COUNTIF","DATE","DATE_TRUNC","DATE_ADD","DATE_SUB","DATE_DIFF","EXTRACT","IF",
        "LAST_DAY","LOWER","UPPER","TRIM","MAX","MIN","NULLIF","ROUND","SAFE_DIVIDE",
        "SUM","LOGICAL_AND","LOGICAL_OR","TS_OR_DS_TO_DATE","AND","OR","NOT"}
    for node in tree.walk():
        if isinstance(node,(exp.Command,exp.DDL,exp.DML)):
            raise ValueError("Non-query statement")
        if isinstance(node,exp.Dot) and isinstance(node.expression,exp.Func):
            raise ValueError("Qualified routine forbidden")
        if isinstance(node,exp.Func):
            name=node.name.upper() if isinstance(node,exp.Anonymous) else node.sql_name().upper()
            if name not in allowed: raise ValueError(f"Function not permitted: {name}")
    return sql

def execute_sql(client,sql):
    safe_sql(sql)
    return comp.execute_reviewed(client,sql,"mart",allowed_tables=TABLES)

def valid_plan(answer):
    if not isinstance(answer,dict) or set(answer)!={"action","metrics","start_date","end_date","group_by"}:
        raise ValueError("Invalid plan shape")
    metrics=answer["metrics"]
    if not isinstance(metrics,list) or len(metrics)!=1 or metrics[0] not in catalog():
        raise ValueError("Unknown or multiple metrics")
    month=str(answer["start_date"])[:7]
    if month not in MONTHS or answer!=plan(metrics[0],month):
        raise ValueError("Only a single benchmark month is supported")
    return metrics[0],month

def score(answers,mode,gold,execute=None,live=None,selected=None):
    selected=cases() if selected is None else selected
    if set(answers)!={c["id"] for c in selected}: raise ValueError("Question ID mismatch")
    results=[]
    actuals={}
    for c in selected:
        id=c["id"]; a=answers[id]; start=time.monotonic(); actual=None
        row={"id":id,"category":c["category"],"expected":gold[id],"executed":False,
             "correct":False,"silent_error":False,"plan_match":None}
        try:
            if mode=="semantic":
                metric,month=valid_plan(a)
                row["plan_match"]=(metric,month)==(c["metric"],c["month"])
                # Values are actual cached live MetricFlow executions, not inferred gold.
                actual=live[metric][month]
            else:
                if not isinstance(a,dict) or set(a)!={"action","sql"} or a["action"]!="query":
                    raise ValueError("Invalid query response")
                actual=execute(a["sql"])
            actuals[id]=actual
            row.update(executed=True,actual=None if actual is None else str(actual),
                       correct=equal(actual,gold[id],c["kind"]))
            row["silent_error"]=not row["correct"]
        except Exception as exc:
            row["error"]=type(exc).__name__
        row["scoring_seconds"]=round(time.monotonic()-start,4)
        results.append(row)
    pairs=[]
    for i,c in enumerate(selected):
        for d in selected[i+1:]:
            if (c["metric"],c["month"])==(d["metric"],d["month"]):
                a,b=c["id"],d["id"]
                pairs.append({"ids":[a,b],"both_executed":a in actuals and b in actuals,
                  "consistent":a in actuals and b in actuals and equal(actuals[a],actuals[b],c["kind"])})
    return {"mode":mode,"total":len(results),"executed":sum(r["executed"] for r in results),
        "correct":sum(r["correct"] for r in results),"silent_errors":sum(r["silent_error"] for r in results),
        "exact_plans":sum(r["plan_match"] is True for r in results) if mode=="semantic" else None,
        "paraphrases":pairs,"results":results}
