"""Local HTTP interface used by the n8n example. No authentication: keep on localhost."""
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict
from analytics.service import catalog, query

app = FastAPI(title="Governed SaaS Analytics (local demo)")

class MetricRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    metric: str
    start: str
    end: str
    grain: str = "month"
    by_feature: bool = False

@app.get("/metrics")
def list_metrics():
    return catalog()

@app.post("/query")
def run_query(request: MetricRequest):
    try:
        return query(**request.model_dump())
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    except RuntimeError as error:
        raise HTTPException(status_code=502, detail=str(error)) from None
