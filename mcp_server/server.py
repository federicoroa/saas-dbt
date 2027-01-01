"""MCP entrypoint. Run with the portfolio dbt profile configured."""
import os
import time
from collections import deque
from threading import Lock
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
import semantic_service as service

mcp = FastMCP(
    "SaaS Portfolio Analytics",
    instructions="Use list_metrics and list_dimensions before querying. All data is synthetic; use governed metric definitions, never invent numbers. Query complete calendar months within 2023–2026. MRR losses are signed negative.",
    host=os.environ.get("MCP_HOST", "127.0.0.1"),
    port=int(os.environ.get("PORT", "8080")),
    streamable_http_path=os.environ.get("MCP_PATH", "/mcp"),
    stateless_http=True,
    json_response=True,
)
QUERY_LIMIT = int(os.environ.get("MCP_QUERY_LIMIT", "0"))
DEMO_EXPIRES = int(os.environ.get("MCP_DEMO_EXPIRES", "0"))
_QUERY_TIMES = deque()
_BUDGET_LOCK = Lock()

def _check_demo_access(query: bool = False) -> None:
    if DEMO_EXPIRES and time.time() >= DEMO_EXPIRES:
        raise RuntimeError("Demo access expired; ask the owner to renew it.")
    if query and QUERY_LIMIT:
        with _BUDGET_LOCK:
            now = time.monotonic()
            while _QUERY_TIMES and now - _QUERY_TIMES[0] >= 3600:
                _QUERY_TIMES.popleft()
            if len(_QUERY_TIMES) >= QUERY_LIMIT:
                raise RuntimeError("Demo hourly query allowance reached.")
            _QUERY_TIMES.append(now)

READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)

@mcp.tool(annotations=READ_ONLY)
def list_metrics() -> list[dict]:
    """Discover available governed SaaS metrics and their descriptions."""
    _check_demo_access()
    return service.list_metrics()

@mcp.tool(annotations=READ_ONLY)
def get_metric_definition(metric: str) -> dict:
    """Get the exact existing semantic definition and its source model."""
    _check_demo_access()
    return service.get_metric_definition(metric)

@mcp.tool(annotations=READ_ONLY)
def list_dimensions(metrics: list[str]) -> dict:
    """Discover supported groupings and the valid movement-type filter values for selected metrics."""
    _check_demo_access()
    return service.list_dimensions(metrics)

@mcp.tool(annotations=READ_ONLY)
def query_metrics(metrics: list[str], group_by: list[str], start_date: str, end_date: str, movement_type: str | None = None) -> dict:
    """Query selected metrics through MetricFlow, with complete calendar-month dates and optional movement-type filter. Use only catalog metric/dimension names; no SQL. Max 200 rows."""
    _check_demo_access(query=True)
    return service.query_metrics(metrics, group_by, start_date, end_date, movement_type)

if __name__ == "__main__":
    mcp.run(transport="streamable-http")
