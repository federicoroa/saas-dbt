#!/usr/bin/env bash
# Temporary personal demo. Run only in the intended Google Cloud project.
set -euo pipefail
cd "$(dirname "$0")/.."
PROJECT="warm-melody-330414"
TARGET="dbt_froarubinstein"
SERVICE="saas-portfolio-mcp"
SA_NAME="saas-portfolio-mcp"
SA="$SA_NAME@$PROJECT.iam.gserviceaccount.com"
LOCATION="$(bq show --format=prettyjson "$PROJECT:$TARGET" | python3 -c 'import json,sys; print(json.load(sys.stdin)["location"])')"
case "$LOCATION" in
  US) REGION=us-central1 ;;
  EU) REGION=europe-west1 ;;
  *) REGION="$(printf '%s' "$LOCATION" | tr '[:upper:]' '[:lower:]')" ;;
esac
bq show "$PROJECT:$TARGET.metricflow_time_spine" >/dev/null
bq show "$PROJECT:${TARGET}_marts.fct_mrr_movements" >/dev/null
test -f mcp_server/deploy/Dockerfile
source "$HOME/.venvs/saas-portfolio/bin/activate"
python -c 'import mcp'
echo "Project: $PROJECT; Cloud Run region: $REGION; warehouse: $LOCATION"
echo "This creates a dedicated read-only identity and a temporary HTTPS demo."
echo "The service is reachable from the internet via a random secret URL, NOT OAuth."
echo "The URL is sensitive; never publish it. Tool access expires in 24 hours."
echo "Cloud Build, registry, Cloud Run and BigQuery can incur charges. Scale-to-zero and a per-instance query limit are NOT a hard billing cap."
echo "Stop/delete the demo with: gcloud run services delete $SERVICE --project $PROJECT --region $REGION"
read -r -p "Type YES to deploy: " CONFIRM
[[ "$CONFIRM" == YES ]] || { echo "Canceled."; exit 0; }
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com iam.googleapis.com --project "$PROJECT"
if ! gcloud iam service-accounts describe "$SA" --project "$PROJECT" >/dev/null 2>&1; then
  gcloud iam service-accounts create "$SA_NAME" --project "$PROJECT" --display-name="SaaS portfolio read-only MCP"
fi
gcloud projects add-iam-policy-binding "$PROJECT" --member="serviceAccount:$SA" --role=roles/bigquery.jobUser --condition=None --quiet >/dev/null
for TABLE in "$TARGET.metricflow_time_spine" "${TARGET}_marts.fct_mrr_movements"; do
  bq --project_id="$PROJECT" add-iam-policy-binding --member="serviceAccount:$SA" --role=roles/bigquery.dataViewer --table=true "$PROJECT:$TABLE" >/dev/null
done
BUILD_DIR="$(mktemp -d)"
trap 'rm -rf "$BUILD_DIR"' EXIT
git archive HEAD | tar -x -C "$BUILD_DIR"
cp "$BUILD_DIR/mcp_server/deploy/Dockerfile" "$BUILD_DIR/Dockerfile"
printf 'target/\nlogs/\n.git/\n' > "$BUILD_DIR/.dockerignore"
TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
EXPIRES="$(python -c 'import time; print(int(time.time())+86400)')"
gcloud run deploy "$SERVICE" --source="$BUILD_DIR" --project="$PROJECT" --region="$REGION" \
  --service-account="$SA" --allow-unauthenticated --min-instances=0 --max-instances=1 \
  --concurrency=1 --cpu=1 --memory=2Gi --timeout=90 \
  --set-env-vars="MCP_HOST=0.0.0.0,MCP_PATH=/$TOKEN/mcp,MCP_QUERY_LIMIT=20,MCP_DEMO_EXPIRES=$EXPIRES,DBT_PROJECT=$PROJECT,DBT_DATASET=$TARGET,DBT_LOCATION=$LOCATION" --quiet
BASE="$(gcloud run services describe "$SERVICE" --project "$PROJECT" --region "$REGION" --format='value(status.url)')"
export MCP_TEST_URL="$BASE/$TOKEN/mcp"
echo "Testing real hosted MCP tool discovery and BigQuery query..."
if ! PYTHONPATH=mcp_server python -c 'import asyncio,os; from test_transport import exercise; asyncio.run(asyncio.wait_for(exercise(os.environ["MCP_TEST_URL"]), timeout=120))'; then
  echo "Hosted smoke test failed. Do not connect to ChatGPT yet."
  echo "Stop the demo with: gcloud run services delete $SERVICE --project $PROJECT --region $REGION"
  exit 1
fi
echo "DEPLOYMENT PASSED"
echo "Copy the following private demo URL into ChatGPT (No authentication). Do not share or screenshot it:"
printf '%s\n' "$MCP_TEST_URL"
echo "Delete when finished to stop serving; registry artifacts may remain and incur storage charges:"
echo "gcloud run services delete $SERVICE --project $PROJECT --region $REGION"
