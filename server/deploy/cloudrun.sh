#!/usr/bin/env bash
# Deploy the summarizer MCP server to Google Cloud Run.
#
#   PROJECT=<gcp project id> server/deploy/cloudrun.sh
#
# Needs: gcloud (signed in, billing enabled on the project), docker, and an untracked
# env file with SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY and SUPABASE_SECRET_KEY
# (default server/.env.hosted). The secret key goes to Secret Manager over stdin;
# it is never put on a command line, in an environment variable of the service, or printed.
#
# PUBLIC_BASE_URL defaults to https://mcp.podtldr.app, the domain mapped to the service.
# A deploy without it must not move the server off that address, because the server
# rejects any other Host. For a service with no domain mapped yet (a first deploy, or
# another project), pass PUBLIC_BASE_URL=run.app to use the service's run.app address.
set -euo pipefail

: "${PROJECT:?set PROJECT to the Google Cloud project id}"
REGION="${REGION:-asia-southeast1}"
SERVICE="${SERVICE:-summarizer-mcp}"
ENV_FILE="${ENV_FILE:-$(dirname "$0")/../.env.hosted}"
MIN_INSTANCES="${MIN_INSTANCES:-0}"     # 0 = scale to zero (free tier); 1 = one warm instance
MAX_INSTANCES="${MAX_INSTANCES:-2}"
PUBLIC_BASE_URL="${PUBLIC_BASE_URL:-https://mcp.podtldr.app}"
SECRET="${SERVICE}-supabase-secret-key"
REPO="${SERVICE}"
SA="${SERVICE}-run"
SA_EMAIL="${SA}@${PROJECT}.iam.gserviceaccount.com"
IMAGE="${REGION}-docker.pkg.dev/${PROJECT}/${REPO}/server:$(git -C "$(dirname "$0")" rev-parse --short HEAD)"

val() { grep -E "^$1=" "$ENV_FILE" | head -1 | cut -d= -f2-; }
SUPABASE_URL="$(val SUPABASE_URL)"
SUPABASE_PUBLISHABLE_KEY="$(val SUPABASE_PUBLISHABLE_KEY)"
[ -n "$SUPABASE_URL" ] && [ -n "$SUPABASE_PUBLISHABLE_KEY" ] && [ -n "$(val SUPABASE_SECRET_KEY)" ] \
  || { echo "missing values in $ENV_FILE" >&2; exit 1; }

g() { gcloud --project "$PROJECT" --quiet "$@"; }

g services enable run.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com

g artifacts repositories describe "$REPO" --location "$REGION" >/dev/null 2>&1 \
  || g artifacts repositories create "$REPO" --repository-format docker --location "$REGION"

# A service account that can read this one secret and nothing else.
g iam service-accounts describe "$SA_EMAIL" >/dev/null 2>&1 \
  || g iam service-accounts create "$SA" --display-name "Summarizer MCP (Cloud Run)"

if g secrets describe "$SECRET" >/dev/null 2>&1; then
  current="$(g secrets versions access latest --secret "$SECRET" 2>/dev/null | sha256sum || true)"
  [ "$current" = "$(val SUPABASE_SECRET_KEY | tr -d '\n' | sha256sum)" ] \
    || val SUPABASE_SECRET_KEY | tr -d '\n' | g secrets versions add "$SECRET" --data-file=- >/dev/null
else
  val SUPABASE_SECRET_KEY | tr -d '\n' | g secrets create "$SECRET" --replication-policy automatic --data-file=- >/dev/null
fi
g secrets add-iam-policy-binding "$SECRET" --member "serviceAccount:${SA_EMAIL}" \
  --role roles/secretmanager.secretAccessor >/dev/null

gcloud auth configure-docker "${REGION}-docker.pkg.dev" --quiet
docker build --platform linux/amd64 -t "$IMAGE" "$(dirname "$0")/.."
docker push "$IMAGE"

deploy() {
  # Cloud Run sets PORT itself. Requests reach the container only through Google's
  # front end, whose address is not fixed, so its forwarded headers are trusted from any peer.
  g run deploy "$SERVICE" --region "$REGION" --image "$IMAGE" \
    --service-account "$SA_EMAIL" --allow-unauthenticated \
    --cpu 1 --memory 512Mi --cpu-boost --concurrency 40 \
    --min-instances "$MIN_INSTANCES" --max-instances "$MAX_INSTANCES" \
    --set-env-vars "^|^PUBLIC_BASE_URL=$1|SUPABASE_URL=${SUPABASE_URL}|SUPABASE_PUBLISHABLE_KEY=${SUPABASE_PUBLISHABLE_KEY}|FORWARDED_ALLOW_IPS=*" \
    --set-secrets "SUPABASE_SECRET_KEY=${SECRET}:latest"
}

if [ "$PUBLIC_BASE_URL" = "run.app" ]; then
  # The run.app address is only known after the first deploy, and the server rejects
  # any other Host, so deploy once with a placeholder and again with the real address.
  url="$(g run services describe "$SERVICE" --region "$REGION" --format 'value(status.url)' 2>/dev/null || true)"
  if [ -z "$url" ]; then
    deploy "https://placeholder.invalid"
    url="$(g run services describe "$SERVICE" --region "$REGION" --format 'value(status.url)')"
  fi
  PUBLIC_BASE_URL="$url"
fi
deploy "${PUBLIC_BASE_URL%/}"
echo "Deployed. PUBLIC_BASE_URL=${PUBLIC_BASE_URL%/}"
