#!/usr/bin/env bash
# Run once as the portfolio project owner, from a reviewed checkout.
set -euo pipefail
PROJECT=warm-melody-330414
NUMBER=658826885273
LOCATION=US
RAW=saas_dbt_portfolio_raw
TARGET=saas_eval_ci
SA_NAME=saas-eval-ci
SA="$SA_NAME@$PROJECT.iam.gserviceaccount.com"
POOL=saas-eval-ci
PROVIDER=github
DISPLAY="SaaS portfolio evaluation CI"
REPOSITORY_ID=1365063288
OWNER_ID=126039981
CONDITION="assertion.repository_id == '$REPOSITORY_ID' && assertion.repository_owner_id == '$OWNER_ID' && assertion.ref == 'refs/heads/eval-lab' && assertion.workflow_ref == 'federicoroa/saas-dbt/.github/workflows/eval-lab.yml@refs/heads/eval-lab' && assertion.event_name == 'push'"
MAPPING="google.subject=assertion.sub,attribute.repository_id=assertion.repository_id"
die() { echo "ERROR: $*" >&2; exit 1; }

[[ "$(gcloud projects describe "$PROJECT" --format='value(projectNumber)')" == "$NUMBER" ]] || die "Unexpected Google Cloud project number."
echo "Setting up isolated, keyless CI in $PROJECT (US)."
gcloud services enable bigquery.googleapis.com iam.googleapis.com iamcredentials.googleapis.com sts.googleapis.com --project="$PROJECT" --quiet

# Verify the existing synthetic source is in the expected region.
raw_location="$(bq --project_id="$PROJECT" --format=prettyjson show --dataset "$PROJECT:$RAW" | python3 -c 'import json, sys; print(json.load(sys.stdin)["location"])')"
[[ "$raw_location" == "$LOCATION" ]] || die "Source dataset is not in US."

# Create only the four dedicated dbt target datasets. Never reuse an unrelated dataset.
for dataset in "$TARGET" "${TARGET}_staging" "${TARGET}_intermediate" "${TARGET}_marts"; do
  if metadata="$(bq --project_id="$PROJECT" --format=prettyjson show --dataset "$PROJECT:$dataset" 2>/dev/null)"; then
    printf '%s' "$metadata" | python3 -c 'import json, sys; d=json.load(sys.stdin); assert d.get("location")=="US" and d.get("labels",{}).get("purpose")=="saas_eval_ci", "Refusing to reuse an unmarked or non-US dataset"'
  else
    bq --project_id="$PROJECT" --location="$LOCATION" mk --dataset --label=purpose:saas_eval_ci --default_table_expiration=1209600 "$PROJECT:$dataset"
  fi
done

if name="$(gcloud iam service-accounts describe "$SA" --project="$PROJECT" --format='value(displayName)' 2>/dev/null)"; then
  [[ "$name" == "$DISPLAY" ]] || die "Existing service account is not marked for this CI."
else
  gcloud iam service-accounts create "$SA_NAME" --project="$PROJECT" --display-name="$DISPLAY" --quiet
fi

if name="$(gcloud iam workload-identity-pools describe "$POOL" --project="$PROJECT" --location=global --format='value(displayName)' 2>/dev/null)"; then
  [[ "$name" == "$DISPLAY" ]] || die "Existing identity pool is not marked for this CI."
else
  gcloud iam workload-identity-pools create "$POOL" --project="$PROJECT" --location=global --display-name="$DISPLAY" --quiet
fi

# Do not share this pool with any other provider.
providers="$(gcloud iam workload-identity-pools providers list --project="$PROJECT" --location=global --workload-identity-pool="$POOL" --format='value(name)')"
expected_provider="projects/$NUMBER/locations/global/workloadIdentityPools/$POOL/providers/$PROVIDER"
[[ -z "$providers" || "$providers" == "$expected_provider" ]] || die "Unexpected provider in CI identity pool."

if metadata="$(gcloud iam workload-identity-pools providers describe "$PROVIDER" --project="$PROJECT" --location=global --workload-identity-pool="$POOL" --format=json 2>/dev/null)"; then
  printf '%s' "$metadata" | python3 -c 'import json,sys; d=json.load(sys.stdin); assert d.get("attributeCondition")==sys.argv[1] and d.get("attributeMapping")=={"google.subject":"assertion.sub","attribute.repository_id":"assertion.repository_id"} and d.get("oidc",{}).get("issuerUri")=="https://token.actions.githubusercontent.com" and not d.get("disabled",False), "Refusing to reuse a differently configured provider"' "$CONDITION"
else
  gcloud iam workload-identity-pools providers create-oidc "$PROVIDER" --project="$PROJECT" --location=global --workload-identity-pool="$POOL" --display-name="GitHub eval-lab pushes" --issuer-uri="https://token.actions.githubusercontent.com" --attribute-mapping="$MAPPING" --attribute-condition="$CONDITION" --quiet
fi

# Workload Identity Federation: repository identity only; no service-account keys.
gcloud iam service-accounts add-iam-policy-binding "$SA" --project="$PROJECT" --role=roles/iam.workloadIdentityUser --member="principalSet://iam.googleapis.com/projects/$NUMBER/locations/global/workloadIdentityPools/$POOL/attribute.repository_id/$REPOSITORY_ID" --condition=None --quiet >/dev/null
gcloud projects add-iam-policy-binding "$PROJECT" --member="serviceAccount:$SA" --role=roles/bigquery.jobUser --condition=None --quiet >/dev/null

# Dataset-level permissions, never project-wide dataEditor/dataViewer.
grant() {
  local role="$1" dataset="$2"
  bq --project_id="$PROJECT" --location="$LOCATION" --quiet query --use_legacy_sql=false "GRANT \`$role\` ON SCHEMA \`$PROJECT.$dataset\` TO \"serviceAccount:$SA\"" >/dev/null
}
grant roles/bigquery.dataViewer "$RAW"
for dataset in "$TARGET" "${TARGET}_staging" "${TARGET}_intermediate" "${TARGET}_marts"; do
  grant roles/bigquery.dataEditor "$dataset"
done

echo "BOOTSTRAP PASSED"
echo "Identity provider: $expected_provider"
echo "Service account: $SA"
echo "CI can now run after IAM propagation (usually a few minutes)."
