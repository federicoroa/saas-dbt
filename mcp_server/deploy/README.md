# Temporary Cloud Run demo

Run from Cloud Shell after bootstrap and the local transport smoke test:

```bash
git pull --ff-only
bash mcp_server/deploy_cloud_run.sh
```

The script uses a new runtime service account, BigQuery Job User on the project, Data Viewer on only the two modeled tables, and Application Default Credentials. It does not run dbt build or modify data. It stages tracked Git files and uses a pinned dependency container. It requires enabled billing, sufficient deployment/IAM permissions, and the existing tables. Cloud Run scales to zero with one configured maximum instance.

This is a time-limited **personal** test, not a production or public portfolio endpoint. The service has public network ingress and a random bearer-like path; the URL can appear in logs and revision configuration. Never share the URL. Tools expire after 24 hours. The 20-query-per-hour allowance is per process and resets on restart; the dbt profile sets a 1 GiB job cap but actual MetricFlow enforcement is not yet verified. No hard global spend cap is provided. Use OAuth, persistent budgets/rate limits and verify warehouse billing limits before opening a public demo. Delete the Cloud Run service when finished; registry artifacts may still incur charges.

The script verifies live tool discovery and a 12-row query before displaying the URL. Use No authentication in the ChatGPT connector for this temporary test. A failed remote test is not a successful deployment. The script prints a service deletion command.
