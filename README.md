# SaaS Analytics Engineering Portfolio

**From raw SaaS operational data to business-ready reporting with dbt, BigQuery and Tableau.**

This personal project demonstrates an end-to-end analytics engineering workflow: modeling customer, subscription, payment, usage and support data; defining analytical grains; applying data quality tests; and delivering dashboards for revenue and product teams.

## Explore the dashboards

| Revenue analytics | Product analytics |
|---|---|
| [SaaS MRR & Revenue Concentration](https://public.tableau.com/app/profile/federico.roa.rubinstein/viz/SaaSMRRRevenueConcentrationDashboard/Dashboard1) | [Product Engagement Overview](https://public.tableau.com/app/profile/federico.roa.rubinstein/viz/ProductEngagementOverview/Dashboard1) |
| Monthly recurring revenue movements and customer concentration | Feature-level product usage and monthly engagement trends |

## Architecture

```mermaid
flowchart LR
    A["Raw SaaS data"] --> B["Staging views"]
    B --> C["Intermediate models"]
    C --> D["Analytical marts"]
    D --> E["Tableau dashboards"]
```

**BigQuery + dbt Core** provide the transformation and modeling layer.

- **Staging** (`models/staging/`): standardizes source columns and data types across customers, subscriptions, payments, usage and support tickets.
- **Intermediate** (`models/intermediate/`): reusable customer-level and time-based calculations for MRR, payment history, CSAT and product usage.
- **Marts** (`models/marts/`): documented analytical facts and dimensions built around explicit business grains.
- **Visualization**: Tableau Public dashboards consume the resulting analytical models.

## Business use cases

| Model | Grain | Business question |
|---|---|---|
| `dim_customer` | Customer | Which customers are paying, how much recurring revenue do they generate, and what is their support history? |
| `fct_subscriptions` | Subscription | What subscription contracts exist, and what are their terms and economics? |
| `fct_daily_usage` | Customer × feature × day | Which features are customers using, and how is engagement changing? |
| `fct_mrr_movements` | Customer × month | How does MRR change, including new logos, expansion, contraction, churn and reactivation? |

## Engineering decisions

- **Explicit grains and keys:** customer, subscription and daily usage fact tables are modeled at distinct grains, reducing ambiguity when building reports.
- **Reusable transformations:** customer-level revenue, payment and support calculations are separated from the final customer dimension.
- **Incremental processing:** the daily usage mart uses a surrogate key and an incremental date filter, with schema changes configured to append new columns.
- **Data quality:** dbt schema tests cover uniqueness, required fields, referential integrity and accepted subscription status values.
- **Lineage and documentation:** dbt model references and schema descriptions expose dependencies and the meaning of key columns.

This is a portfolio implementation, not a production deployment. Production hardening would include a late-arriving-data lookback for incremental usage, complete customer-month coverage and explicit reconciliation tests for MRR movements.

## Run locally

Prerequisites: a BigQuery project with the expected source tables, credentials for that project, and a working dbt BigQuery adapter.

```bash
git clone https://github.com/federicoroa/saas-dbt.git
cd saas-dbt
pip install dbt-bigquery
```

Configure the `default` profile in `~/.dbt/profiles.yml` (or your dbt Cloud connection) and point the source definitions at your own dataset.

```bash
dbt build
dbt docs generate
dbt docs serve
```

## Governed AI analytics extension

The [governed analytics extension](analytics/README.md) demonstrates a shared MetricFlow metric catalog, a read-only MCP interface for conversational BI, a local HTTP API for n8n, and analytical evaluation fixtures. Nine metrics cover recurring revenue movements and product engagement; nine local tests validate the query boundary, MRR reconciliation, reference answers, and the MCP wire protocol.

### Conversational BI demo

Ask a compatible MCP client:

> Show monthly net new MRR for 2025. Discover the governed metric and its dimensions before querying, plot the returned values, and explain the largest monthly movements. Identify the data as synthetic.

The LLM selects a metric and query parameters; MetricFlow generates the SQL from the semantic definitions. The MCP interface does not expose arbitrary SQL. The same governed boundary supports the local n8n workflow.

**Validation:** dbt parsing and MetricFlow discovery were verified in Google Cloud Shell with dbt 1.12.8 and dbt-bigquery 1.12.5: 17 metrics are discoverable, including nine namespaced portfolio metrics. The local test suite passes nine tests. Hosted MCP connectivity and n8n workflow execution still require end-to-end verification.

The default fixture demo is synthetic and requires no cloud credentials. The existing reporting marts and dashboards remain unchanged.

[Setup and examples →](analytics/README.md)

## AI analytics reliability benchmark

On the [eval-lab branch](https://github.com/federicoroa/saas-dbt/tree/eval-lab), an executable 40-question experiment compares schema-only Text-to-SQL, documented Text-to-SQL and governed MetricFlow plans against independently verified BigQuery reference values.

| Approach | Qwen2.5-Coder 7B | ChatGPT (isolated GPT-6.2 agents) |
|---|---:|---:|
| Schema-only SQL | 8/40 (20%) | 28/40 (70%) |
| Documented SQL | 20/40 (50%) | 38/40 (95%) |
| Governed MetricFlow | 35/40 (87.5%) | 40/40 (100%) |

The stronger model narrowed the governed accuracy advantage over documented SQL from 37.5 to 5 percentage points. ChatGPT's two documented-SQL misses were empty-cohort NULL-versus-zero differences, while schema-only SQL guessed business thresholds and date/filter policies. Both experiments use the same synthetic questions and scoring harness; batching and structured-output enforcement differed. These results are not a universal accuracy claim. [Case study and raw executed scores](https://github.com/federicoroa/saas-dbt/blob/eval-lab/evaluations/expanded/CASE_STUDY.md).

## About

Built by [Federico Roa Rubinstein](https://www.linkedin.com/in/federico-roa-rubinstein/) — Analytics Engineer focused on data modeling, governed metrics, enterprise BI and AI-powered analytics.
