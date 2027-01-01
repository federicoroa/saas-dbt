# SaaS Portfolio MCP (local MVP)

The server exposes four read-only tools, using the existing dbt metric YAML and the proven MetricFlow CLI. It never accepts SQL or free-form filters. The query service restricts metric names, groupings, dates and movement types; limits results to 200 rows; rejects duplicate result grain; and applies a 60-second CLI timeout. Execute with the dedicated dbt profile from bootstrap/rebuild_and_validate.sh (which sets maximum_bytes_billed to 1 GiB per dbt query). This is a local development MVP, not a standalone production security or cost boundary.

From a rebuilt Cloud Shell checkout:
```bash
git pull --ff-only
bash mcp_server/smoke_test.sh
```
Then, if desired, run it on localhost:
```bash
source "$HOME/.venvs/saas-portfolio/bin/activate"
export DBT_PROFILES_DIR="$HOME/.dbt/saas-portfolio"
python mcp_server/server.py
```

Do not expose Cloud Shell or this server anonymously to the public internet. Before deployment, use a dedicated BigQuery read-only identity, verify actual max-bytes-billed enforcement on MetricFlow jobs, and enforce aggregate query/request budgets, concurrency, and authentication or rate limits. The source hash represents the semantic YAML only, not an immutable warehouse snapshot. The existing movement bridge needs additional financial correctness checks for gap churn/reactivation before presenting its metrics as certified finance KPIs.
