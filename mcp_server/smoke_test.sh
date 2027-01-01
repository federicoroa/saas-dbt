#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source "$HOME/.venvs/saas-portfolio/bin/activate"
export DBT_PROFILES_DIR="$HOME/.dbt/saas-portfolio"
python -m pip install -r mcp_server/requirements.txt
python -m pip check
python -m unittest discover -s mcp_server -p 'test_*.py'
python - <<'PY'
import sys
sys.path.insert(0, "mcp_server")
import semantic_service as s
result = s.query_metrics(["net_new_mrr"], ["metric_time__month"], "2026-01-01", "2026-12-31")
print("MetricFlow CSV smoke test: ", result["row_count"], "rows")
assert result["row_count"] == 12, result
PY
