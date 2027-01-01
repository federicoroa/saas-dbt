"""Launch the local MCP server, negotiate HTTP, discover tools, and run a live query."""
from __future__ import annotations
import asyncio
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from mcp import ClientSession
try:
    from mcp.client.streamable_http import streamable_http_client as connect
except ImportError:
    from mcp.client.streamable_http import streamablehttp_client as connect

HERE = Path(__file__).resolve().parent
REQUIRED_TOOLS = {"list_metrics", "get_metric_definition", "list_dimensions", "query_metrics"}

async def exercise(url: str) -> None:
    async with connect(url) as (read_stream, write_stream, _):
        async with ClientSession(read_stream, write_stream) as client:
            await client.initialize()
            listed = await client.list_tools()
            names = {tool.name for tool in listed.tools}
            assert REQUIRED_TOOLS <= names, names
            print("MCP tool discovery: PASS (" + ", ".join(sorted(names)) + ")", flush=True)
            result = await client.call_tool("query_metrics", {
                "metrics": ["net_new_mrr"],
                "group_by": ["metric_time__month"],
                "start_date": "2026-01-01",
                "end_date": "2026-12-31",
            })
            if result.isError:
                raise RuntimeError("MCP tool reported an error: " + str(result.content))
            payload = result.structuredContent
            if payload is None:
                text = next(item.text for item in result.content if item.type == "text")
                payload = json.loads(text)
            if "result" in payload and isinstance(payload["result"], dict):
                payload = payload["result"]
            assert payload["row_count"] == 12, payload
            assert len(payload["rows"]) == 12, payload
            print("MCP live metric query: PASS (12 rows)", flush=True)

def main() -> None:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    env = dict(os.environ, MCP_HOST="127.0.0.1", PORT=str(port))
    with tempfile.TemporaryFile(mode="w+t") as log:
        process = subprocess.Popen([sys.executable, str(HERE / "server.py")],
            cwd=HERE.parent, env=env, stdout=log, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise RuntimeError("MCP server exited before accepting connections.")
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=1):
                        break
                except OSError:
                    time.sleep(0.25)
            else:
                raise RuntimeError("Server did not start.")
            asyncio.run(asyncio.wait_for(exercise(f"http://127.0.0.1:{port}/mcp"), timeout=90))
        except Exception:
            log.seek(0)
            print(log.read()[-6000:], file=sys.stderr)
            raise
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
    print("End-to-end local MCP transport: PASS")

if __name__ == "__main__":
    main()
