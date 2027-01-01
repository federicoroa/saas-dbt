# Isolated SaaS analytics evaluation CI

This branch is a sandbox for evaluating governed metrics on existing **synthetic** SaaS data.
The main branch, dashboard datasets and Cloud Run service remain unchanged.

## First-time setup

Run `bash ci/bootstrap-gcp.sh` once from a reviewed, pinned checkout in Google Cloud Shell.
Requires the portfolio project owner or equivalent IAM/dataset permissions.

The bootstrap creates a dedicated identity pool/provider and service account. The federation condition
checks the numeric GitHub repository and owner IDs, branch `eval-lab`, exact workflow path and push event.
No long-lived service account key and no GitHub secret is needed. The account has BigQuery Job User at
project scope, Data Viewer on `saas_dbt_portfolio_raw` and Data Editor only on labeled datasets
`saas_eval_ci`, `saas_eval_ci_staging`, `saas_eval_ci_intermediate`, `saas_eval_ci_marts`.
New tables expire after 14 days by default. The profile limits billed bytes to 1 GB per query
(not a total spending cap); the workflow is limited to 25 minutes and two dbt threads.
All BigQuery jobs may incur charges. Do not put private data in this public repository or its logs.

The workflow starts on relevant pushes to `eval-lab`. A push modifying `ci/run-request.txt` explicitly
starts a run without modifying model code. No pull-request events receive cloud credentials.
The initial workflow run may fail before the one-time bootstrap has completed; trigger a fresh run
after setup and IAM propagation. Future experimental changes should target this branch only.

## Checks

The workflow runs existing fixture and MCP contract unit tests, dbt debug/parse/build and tests,
and two BigQuery-backed MetricFlow smoke queries. These are infrastructure/semantic checks,
not measured LLM accuracy. A successful run does not assert AI planning or answer accuracy.

## Disable access

To stop all future cloud authentication for the workflow, the project owner can disable this dedicated
service account or identity provider. Deleting experimental datasets is not required to revoke access.
