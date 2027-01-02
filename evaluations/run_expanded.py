"""Opt-in inference and automated warehouse scoring. Default operation is offline."""
import argparse
from decimal import Decimal
import hashlib
import json
import os
import sys
from pathlib import Path
import time
from urllib.request import Request, urlopen
from evaluations import expanded_eval as e
from evaluations import comparison_eval as comp

MILLION=Decimal(1_000_000)

def json_unique(text):
    def hook(pairs):
        obj={}
        for k,v in pairs:
            if k in obj: raise ValueError("Duplicate JSON key")
            obj[k]=v
        return obj
    return json.loads(text,object_pairs_hook=hook)

def atomic_json(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data,indent=2,default=str)+"\n")
    tmp.replace(path)

def request_json(endpoint,payload,headers=None,timeout=180):
    req=Request(endpoint,data=json.dumps(payload).encode(),headers={"Content-Type":"application/json",**(headers or {})},method="POST")
    with urlopen(req,timeout=timeout) as response:
        return json.loads(response.read())

def response_schema(mode,subset):
    """Constrain only the output envelope, not the analytical choices."""
    string={"type":"string"}
    fields={"action":{"type":"string","enum":["query"]}}
    if mode=="semantic":
        fields.update(metrics={"type":"array","items":string},start_date=string,
                      end_date=string,group_by={"type":"array","items":string})
    else:
        fields["sql"]=string
    item={"type":"object","properties":fields,"required":list(fields),"additionalProperties":False}
    ids=[c["id"] for c in subset]
    return {"type":"object","properties":{i:item for i in ids},"required":ids,"additionalProperties":False}

def infer(provider,model,prompt,max_output,schema):
    if provider=="ollama":
        result=request_json("http://127.0.0.1:11434/api/chat",{
          "model":model,"messages":[{"role":"user","content":prompt}],"stream":False,
          "format":schema,"options":{"num_predict":max_output,"temperature":0,"num_ctx":8192,"seed":42}}, timeout=600)
        return result["message"]["content"],{"input_tokens":result.get("prompt_eval_count"),
            "output_tokens":result.get("eval_count")},result.get("model",model)
    if provider=="openai":
        key=os.environ.get("OPENAI_API_KEY")
        if not key: raise ValueError("OPENAI_API_KEY not set")
        result=request_json("https://api.openai.com/v1/chat/completions",{
            "model":model,"messages":[{"role":"user","content":prompt}],
            "max_completion_tokens":max_output,"response_format":{"type":"json_schema","json_schema":{"name":"analytics_answers","strict":True,"schema":schema}}},
            {"Authorization":"Bearer "+key})
        usage=result.get("usage",{})
        return result["choices"][0]["message"]["content"],{"input_tokens":usage.get("prompt_tokens"),
            "output_tokens":usage.get("completion_tokens")},result.get("model",model)
    raise ValueError("Unknown provider")

def reserve_cost(prompt,max_output,input_price,output_price):
    # UTF-8 byte count + generous framing allowance overestimates normal tokenization.
    # Caller-supplied per-million-token prices must be current and include output/reasoning.
    return ((Decimal(len(prompt.encode("utf-8"))+1024)*input_price)+
            Decimal(max_output)*output_price)/MILLION

def validate_batch(answers,subset):
    if not isinstance(answers,dict) or set(answers)!={c["id"] for c in subset}:
        raise ValueError("Expected exactly one answer per batch question")
    if not all(isinstance(x,dict) for x in answers.values()):
        raise ValueError("Each answer must be a JSON object")
    return answers

def generate(args,call=infer):
    if not 1<=args.batch_size<=10 or not 128<=args.max_output<=12000 or args.max_calls<0:
        raise ValueError("Invalid batch or inference limits")
    if not args.model or not args.model.strip(): raise ValueError("Explicit model required")
    if args.provider=="openai":
        if not args.dry_run and not args.allow_paid:
            raise ValueError("Paid inference disabled; specify --allow-paid to opt in")
        if any(x is None or not x.is_finite() or x<=0 for x in (args.input_price,args.output_price,args.budget_usd)):
            raise ValueError("OpenAI requires positive input/output prices and budget")
    modes=e.MODES if args.mode=="all" else (args.mode,)
    planned=[]; cached=0; reserved=Decimal(0)
    for mode in modes:
        questions=e.cases()
        for i in range(0,len(questions),args.batch_size):
            subset=questions[i:i+args.batch_size]
            prompt=e.prompt(mode,subset)
            payload={"version":3,"response_schema":response_schema(mode,subset),"provider":args.provider,"model":args.model,
                     "record_invalid":getattr(args,"record_invalid",False),
                     "max_output":args.max_output,"prompt":prompt}
            digest=hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()
            path=args.cache/(digest+".json")
            if path.exists():
                record=json_unique(path.read_text())
                validate_batch(record["answers"],subset)
                if record["request"]!=payload: raise ValueError("Cache request mismatch")
                cached+=1
            else:
                record=None
            cost=reserve_cost(prompt,args.max_output,args.input_price,args.output_price) if args.provider=="openai" and record is None else Decimal(0)
            reserved+=cost
            planned.append((mode,subset,payload,path,record,cost))
    missing=len(planned)-cached
    report={"provider":args.provider,"model":args.model,"batches":len(planned),
            "cached_batches":cached,"new_calls":missing,
            "estimated_conservative_reservation_usd":str(reserved),
            "max_calls":args.max_calls,"budget_usd":str(args.budget_usd),
            "dry_run":args.dry_run,"within_limits":missing<=args.max_calls and (args.provider!="openai" or reserved<=args.budget_usd)}
    if args.dry_run: return report
    # Preflight whole run; never make a partial set of chargeable calls because of budget.
    if not report["within_limits"]: raise ValueError("Budget or call limit exceeded; no calls made")
    by_mode={m:{} for m in modes}; metadata=[]; actual_cost=Decimal(0); unknown_usage=False
    for mode,subset,payload,path,record,cost in planned:
        hit=record is not None
        if not hit:
            start=time.monotonic()
            body,usage,resolved_model=call(args.provider,args.model,payload["prompt"],args.max_output,payload["response_schema"])
            invalid_output=None
            try:
                answers=validate_batch(json_unique(body),subset)
            except (ValueError,TypeError):
                if not getattr(args,"record_invalid",False): raise
                # Preserve valid per-question objects when possible; missing/invalid
                # responses are explicitly tagged as harness failures, not invented SQL.
                try: parsed=json_unique(body)
                except (ValueError,TypeError): parsed={}
                if not isinstance(parsed,dict): parsed={}
                answers={c["id"]:parsed[c["id"]] if isinstance(parsed.get(c["id"]),dict)
                         else {"action":"invalid","reason":"Missing or malformed model output"}
                         for c in subset}
                invalid_output=body
            record={"request":payload,"answers":answers,"usage":usage,"resolved_model":resolved_model,
                    "duration_seconds":round(time.monotonic()-start,3)}
            if invalid_output is not None: record["invalid_output"]=invalid_output
            atomic_json(path,record)
            if args.provider=="openai":
                if usage.get("input_tokens") is None or usage.get("output_tokens") is None:
                    unknown_usage=True
                    raise ValueError("Provider did not return usage; stopped after caching response")
                actual_cost+=(Decimal(usage["input_tokens"])*args.input_price+
                              Decimal(usage["output_tokens"])*args.output_price)/MILLION
                if actual_cost>args.budget_usd:
                    raise ValueError("Estimated actual cost exceeded limit; stopped")
        by_mode[mode].update(record["answers"])
        metadata.append({"mode":mode,"cache_hit":hit,"cache_key":path.stem,
                        "usage":record["usage"],"resolved_model":record["resolved_model"],
                        "duration_seconds":record["duration_seconds"],
                        "invalid_output":record.get("invalid_output")})
        if getattr(args,"progress",False):
            print(f"{mode}: finished {len(by_mode[mode])}/40 questions (cache hit={hit})",file=sys.stderr,flush=True)
    report.update(estimated_new_inference_cost_usd=str(actual_cost),usage_unknown=unknown_usage,
                  batch_metadata=metadata,answers=by_mode)
    atomic_json(args.output,report)
    return {k:v for k,v in report.items() if k not in ("answers","batch_metadata")}

def warehouse():
    from google.cloud import bigquery
    return bigquery.Client(project=comp.PROJECT,location="US")

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="command",required=True)
    a=sub.add_parser("generate",help="Offline cost plan or explicitly opted-in inference")
    a.add_argument("--provider",choices=["openai","ollama"],required=True)
    a.add_argument("--model",required=True)
    a.add_argument("--mode",choices=["all",*e.MODES],default="all")
    a.add_argument("--batch-size",type=int,default=5)
    a.add_argument("--max-output",type=int,default=3000)
    a.add_argument("--max-calls",type=int,default=24)
    a.add_argument("--cache",type=Path,default=Path(".eval-cache"))
    a.add_argument("--output",type=Path,default=Path(".eval-results/candidates.json"))
    a.add_argument("--input-price",type=Decimal,help="USD per million input tokens")
    a.add_argument("--output-price",type=Decimal,help="USD per million output tokens")
    a.add_argument("--budget-usd",type=Decimal)
    a.add_argument("--allow-paid",action="store_true")
    a.add_argument("--record-invalid",action="store_true",help="Record missing/malformed model output as an evaluation failure instead of aborting")
    a.add_argument("--progress",action="store_true",help="Print batch progress to stderr")
    # Default to offline. Explicit network opt-in is required for either backend.
    a.add_argument("--run",action="store_true",help="Actually invoke missing cache entries")
    r=sub.add_parser("reference",help="Validate all 40 independent references against MetricFlow")
    r.add_argument("--output",type=Path)
    s=sub.add_parser("score",help="Execute validated plans and guarded generated SQL in isolated CI datasets")
    s.add_argument("candidates",type=Path)
    s.add_argument("--execute",action="store_true",help="Explicitly permit warehouse queries")
    s.add_argument("--output",type=Path,default=Path(".eval-results/scores.json"))
    a=sub.add_parser("prompt",help="Inspect one mode's full prompt without inference")
    a.add_argument("mode",choices=e.MODES)
    args=p.parse_args(argv)
    if args.command=="prompt":
        print(e.prompt(args.mode),end="");return
    if args.command=="generate":
        args.dry_run=not args.run
        print(json.dumps(generate(args),indent=2));return
    if args.command=="score" and not args.execute:
        p.error("score requires --execute (warehouse compute; no LLM calls)")
    client=warehouse()
    gold,live=e.references(client)
    if args.command=="reference":
        result={"validated":len(gold),"reference":gold}
        if args.output: atomic_json(args.output,result)
        print(json.dumps(result,indent=2));return
    candidates=json_unique(args.candidates.read_text())
    answers=candidates["answers"]
    if not answers or not set(answers)<=set(e.MODES): raise ValueError("Invalid modes")
    scores={m:e.score(a,m,gold,execute=lambda sql:e.execute_sql(client,sql),live=live)
            for m,a in answers.items()}
    atomic_json(args.output,{"inference_metadata":{k:v for k,v in candidates.items() if k!="answers"},
                 "scores":scores})
    print(json.dumps({m:{k:v for k,v in s.items() if k!="results"} for m,s in scores.items()},indent=2))

if __name__=="__main__": main()
