"""Run with python -m analytics.mcp_server; use any compatible MCP client."""
from mcp.server.fastmcp import FastMCP
from analytics.service import catalog, query

mcp = FastMCP("SaaS governed analytics")

@mcp.tool()
def list_metrics() -> list[dict]:
    """Discover metric names, definitions, allowed time grains and feature breakdowns."""
    return catalog()

@mcp.tool()
def query_metric(metric: str, start: str, end: str,
                 grain: str = "month", by_feature: bool = False) -> dict:
    """Query a governed metric; ISO dates inclusive. MRR requires completed whole months.
    Results identify fixture (synthetic) versus live MetricFlow execution.
    Never produce numbers for unrecognized metrics or unsupported dimensional breakdowns.
    """
    return query(metric, start, end, grain, by_feature)

if __name__ == "__main__":
    mcp.run(transport="stdio")
