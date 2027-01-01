# Governed conversational analytics

A local, read-only example of how one metric catalog can serve an LLM client and an automation workflow without allowing either to invent SQL.

```mermaid
flowchart LR
    A[BigQuery dbt marts] --> B[MetricFlow]
    C[Semantic model YAML] --> B
    C --> D[Governed query boundary]
    B --> D
    E[LLM MCP client] <--> F[MCP tools]
    F <--> D
    G[n8n workflow] <--> H[Local HTTP API]
    H <--> D
    I[Synthetic fixtures] --> D
```

## Run without cloud credentials

From the repository root:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r analytics/requirements.txt
python -m unittest discover -s evaluations -v
python -m analytics.mcp_server
```

The default backend is **synthetic fixture data**, not a live warehouse. MCP uses stdio; configure a compatible client to launch the virtual environment's Python with arguments ["-m", "analytics.mcp_server"] and the repository root as its working directory. For example, offer your agent these instructions:

> Use list_metrics before querying. Select the exact approved metric, dates, grain and optional product-feature breakdown. Do not invent SQL, metrics or values; do not infer missing periods as zero. Identify fixture results as synthetic, and preserve negative churn/contraction amounts. Explain the result and its definition.

Example question: "What was net new MRR by month from January through May 2025?" In fixture mode the expected result is 100, 250, -150, 80, -220 respectively, in synthetic monetary units.

### Metric catalog

The extension namespaces all MetricFlow measures and metrics with a `portfolio_` prefix to avoid altering or shadowing the original semantic models. The MCP and HTTP API retain their short names, which map to the prefixed MetricFlow metrics. The dbt YAML contains six signed MRR movement measures (net new, new logo, expansion, contraction, churn, reactivation) and three engagement measures (events, usage seconds and distinct active customers). No unbounded SQL tool is exposed. MRR requests use completed calendar months only; engagement can be grouped by day/month or feature. The fixture contains only January–May 2025 revenue and January–February product usage; unavailable dates return no rows, not fabricated zeroes.

The new MRR mart handles churn in interior gaps and reactivation as an increase from zero. The underlying source still uses monthly subscription overlap (not a month-end snapshot). Existing Tableau models are unchanged. Before production use, establish the business's precise MRR definition and validate the source, historical subscription dates and late-arriving events.

## Live BigQuery mode

The code uses the legacy MetricFlow YAML format (dbt Core v1.9–1.11). Install a compatible set of dbt Core, dbt-bigquery and dbt-metricflow packages in your environment. Version compatibility depends on the chosen releases; confirm with `pip check`. See [MetricFlow commands](https://docs.getdbt.com/docs/build/metricflow-commands) and [time spine](https://docs.getdbt.com/docs/build/metricflow-time-spine).

```bash
pip install 'dbt-core>=1.9,<1.12' 'dbt-bigquery>=1.9,<1.12' 'dbt-metricflow[dbt-bigquery]'
pip check
dbt build
mf validate-configs
mf query --metrics portfolio_net_new_mrr --group-by metric_time__month --start-time 2025-01-01 --end-time 2025-05-31
SAAS_ANALYTICS_BACKEND=metricflow python -m analytics.mcp_server
```

Configure the dbt BigQuery profile and expected source tables first; use a least-privilege account for querying. Neither credentials nor a public endpoint are included. Live mode runs the known MetricFlow CLI with an argument list and a bounded timeout, and returns CSV results. The live warehouse path, dbt parse/build and MetricFlow version resolution require verification in your actual environment.

## n8n automation

Start the HTTP API on the same local machine:
```bash
python -m uvicorn analytics.api:app --host 127.0.0.1 --port 8000
```
Import [n8n_governed_mrr.json](../automation/n8n_governed_mrr.json), then execute manually. The workflow calls the same governed metric boundary. If n8n runs in Docker, use a private network or an appropriate host address instead of container localhost; do not expose the unauthenticated demo API to the internet. Import/execution in the n8n runtime has not been verified. An automated contract test replays the exact method, URL path and JSON body from the exported n8n HTTP Request node against the fixture-backed API and checks its response against the reference result.

## Evaluation approach

[evaluation cases](../evaluations/cases.json) record natural-language questions, expected structured plans, and independently specified fixture answers. Tests verify the reference plans, signed MRR reconciliation, distinct counts, date/grain restrictions, API rejection of unknown metrics and MCP tool responses.

To evaluate a specific LLM, export an answer-free prompt:
```bash
python -m evaluations.export_challenge > challenge.txt
```
Pass only `challenge.txt` to a fresh model conversation (no repository files or reference answers). Save its unmodified JSON output as `plans.json`, then run:
```bash
python -m evaluations.evaluate_plans plans.json
```
This reports plan and answer match separately. The included reference-plan tests are not a measured LLM accuracy score; run the chosen model to obtain one.
