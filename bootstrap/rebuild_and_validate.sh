#!/usr/bin/env bash
# Run from repository root in Google Cloud Shell after creating the raw tables.
set -euo pipefail
cd "$(dirname "$0")/.."
test -f dbt_project.yml
PROJECT="warm-melody-330414"
RAW_DATASET="saas_dbt_portfolio_raw"
TARGET_DATASET="dbt_froarubinstein"
VENV="$HOME/.venvs/saas-portfolio"
export DBT_PROFILES_DIR="$HOME/.dbt/saas-portfolio"
LOCATION="$(bq show --format=prettyjson "$PROJECT:$RAW_DATASET" | python3 -c 'import json,sys; print(json.load(sys.stdin)["location"])')"
echo "Warehouse: $PROJECT / $LOCATION; target dataset: $TARGET_DATASET"
bq ls "$PROJECT:$RAW_DATASET"
mkdir -p "$DBT_PROFILES_DIR" "$(dirname "$VENV")"
cat > "$DBT_PROFILES_DIR/profiles.yml" <<EOF
default:
  target: dev
  outputs:
    dev:
      type: bigquery
      method: oauth
      project: $PROJECT
      dataset: $TARGET_DATASET
      location: $LOCATION
      threads: 2
      maximum_bytes_billed: 1073741824
EOF
python3 -m venv "$VENV"
source "$VENV/bin/activate"
python -m pip install 'dbt-metricflow[dbt-bigquery]'
python -m pip check
dbt debug
dbt build --full-refresh
mf list metrics
mf query --metrics net_new_mrr --group-by metric_time__month --start-time 2025-01-01 --end-time 2026-12-31
echo "Build and semantic query completed."
