"""MCP entrypoint. Run with the portfolio dbt profile configured."""
import os
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
import semantic_service as service

mcp = FastMCP(
    "SaaS Portfolio Analytics",
    instructions="Use list_metrics and list_dimensions before querying. All data is synthetic; use governed metric definitions, never invent numbers. Query complete calendar months within 2023–2026. MRR losses are signed negative.",
    host=os.environ.get("MCP_HOST", "127.0.0.1"),
    port=int(os.environ.get("PORT", "8080")),
    stateless_http=True,
    json_response=True,
)
READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)

@mcp.tool(annotations=READ_ONLY)
def list_metrics() -> list[dict]:
    """Discover available governed SaaS metrics and their descriptions."""
    return service.list_metrics()

@mcp.tool(annotations=READ_ONLY)
def get_metric_definition(metric: str) -> dict:
    """Get the exact existing semantic definition and its source model."""
    return service.get_metric_definition(metric)

@mcp.tool(annotations=READ_ONLY)
def list_dimensions(metrics: list[str]) -> dict:
    """Discover supported groupings and the valid movement-type filter values for selected metrics."""
    return service.list_dimensions(metrics)

@mcp.tool(annotations=READ_ONLY)
def query_metrics(metrics: list[str], group_by: list[str], start_date: str, end_date: str, movement_type: str | None = None) -> dict:
    """Query selected metrics through MetricFlow, with complete calendar-month dates and optional movement-type filter. Use only catalog metric/dimension names; no SQL. Max 200 rows."""
    return service.query_metrics(metrics, group_by, start_date, end_date, movement_type)

if __name__ == "__main__":
    mcp.run(transport="streamable-http")
