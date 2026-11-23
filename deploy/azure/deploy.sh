#!/usr/bin/env bash
# Deploy CoursePilot to Azure Container Apps (scale to zero, one replica).
#
#   cd CoursePilotProject
#   az login
#   bash deploy/azure/deploy.sh            # first deploy, and every redeploy (builds a new image tag)
#
# Reads OPENAI_API_KEY and (optional) COURSEPILOT_ACCESS_CODE from the environment or ./.env and stores them as
# Container Apps secrets. Nothing secret is written into the image or printed, except a newly generated access code.
# Override any setting below with an environment variable, e.g.  LOCATION=westus2 bash deploy/azure/deploy.sh
#
# Key modes:
#   default               the server's OPENAI_API_KEY is used; visitors may enter their own key in Settings instead
#   REQUIRE_USER_KEY=1    no server key at all: every visitor must enter their own OpenAI key (nothing to steal/spend)
set -euo pipefail

RG="${RG:-coursepilot-rg}"
LOCATION="${LOCATION:-eastus}"
ENV_NAME="${ENV_NAME:-coursepilot-env}"
APP="${APP:-coursepilot}"
CPU="${CPU:-1.0}"
MEMORY="${MEMORY:-2.0Gi}"
MODEL="${COURSEPILOT_MODEL_DEPLOY:-gpt-5.6-luna}"
REQUIRE_USER_KEY="${REQUIRE_USER_KEY:-0}"
TAG="${TAG:-$(git rev-parse --short HEAD 2>/dev/null || date +%Y%m%d%H%M%S)$(git diff --quiet 2>/dev/null || echo -dirty)}"

cd "$(dirname "$0")/../.."
[ -f Dockerfile ] || { echo "run from the CoursePilot project"; exit 1; }

# --- secrets from the environment or .env (never echoed) --------------------------------------------
dotenv() { [ -f .env ] && grep -E "^[[:space:]]*(export[[:space:]]+)?$1=" .env | tail -1 | sed -E "s/^[^=]*=//; s/^['\"]//; s/['\"]$//" || true; }
ACCESS_CODE="${COURSEPILOT_ACCESS_CODE:-$(dotenv COURSEPILOT_ACCESS_CODE)}"
if [ "$REQUIRE_USER_KEY" = "1" ]; then
  OPENAI_KEY=""          # visitors bring their own key; the server holds none
else
  OPENAI_KEY="${OPENAI_API_KEY:-$(dotenv OPENAI_API_KEY)}"
  [ -n "$OPENAI_KEY" ] || { echo "OPENAI_API_KEY not found (or run with REQUIRE_USER_KEY=1)"; exit 1; }
fi
NEW_CODE=""
if [ -z "$ACCESS_CODE" ] && ! az containerapp show -g "$RG" -n "$APP" >/dev/null 2>&1; then
  ACCESS_CODE="$(openssl rand -base64 12 | tr -dc 'A-Za-z0-9' | head -c 12)"; NEW_CODE=1
fi

# --- one registry name per subscription (globally unique, lowercase) --------------------------------
SUB_ID="$(az account show --query id -o tsv)"
ACR="${ACR:-coursepilot$(printf '%s' "$SUB_ID" | shasum | cut -c1-8)}"
echo "subscription: $(az account show --query name -o tsv)"
echo "resource group: $RG ($LOCATION) · registry: $ACR · app: $APP · image tag: $TAG"

echo "==> registering resource providers (first run only takes a minute)"
for ns in Microsoft.App Microsoft.ContainerRegistry Microsoft.OperationalInsights; do
  az provider register --namespace "$ns" --wait >/dev/null
done
az extension add --name containerapp --upgrade --only-show-errors >/dev/null

echo "==> resource group"
az group create -n "$RG" -l "$LOCATION" -o none

echo "==> container registry (Standard: free for 12 months on this subscription)"
az acr show -n "$ACR" -g "$RG" -o none 2>/dev/null || az acr create -n "$ACR" -g "$RG" --sku Standard -l "$LOCATION" -o none

echo "==> building the image in Azure (no local Docker needed)"
az acr build -r "$ACR" -t "coursepilot:$TAG" -t "coursepilot:latest" . -o none
IMAGE="$ACR.azurecr.io/coursepilot:$TAG"

echo "==> Container Apps environment"
az containerapp env show -n "$ENV_NAME" -g "$RG" -o none 2>/dev/null || \
  az containerapp env create -n "$ENV_NAME" -g "$RG" -l "$LOCATION" --logs-destination none -o none

# Session archive off: the Agent Lab must not list other users' sessions on a shared server.
SECRETS=()
ENVVARS=("COURSEPILOT_MODEL=$MODEL" "COURSEPILOT_SESSION_ARCHIVE=0" "COURSEPILOT_REQUIRE_USER_KEY=$REQUIRE_USER_KEY")
if [ -n "$OPENAI_KEY" ]; then
  SECRETS+=("openai-key=$OPENAI_KEY"); ENVVARS+=("OPENAI_API_KEY=secretref:openai-key")
fi
if [ -n "$ACCESS_CODE" ]; then
  SECRETS+=("access-code=$ACCESS_CODE"); ENVVARS+=("COURSEPILOT_ACCESS_CODE=secretref:access-code")
fi

if az containerapp show -n "$APP" -g "$RG" -o none 2>/dev/null; then
  echo "==> updating the app to $TAG"
  [ ${#SECRETS[@]} -eq 0 ] || az containerapp secret set -n "$APP" -g "$RG" --secrets "${SECRETS[@]}" -o none
  if [ "$REQUIRE_USER_KEY" = "1" ]; then   # drop a server key left over from an earlier deploy
    az containerapp update -n "$APP" -g "$RG" --remove-env-vars OPENAI_API_KEY -o none 2>/dev/null || true
    az containerapp secret remove -n "$APP" -g "$RG" --secret-names openai-key -o none 2>/dev/null || true
  fi
  az containerapp update -n "$APP" -g "$RG" --image "$IMAGE" --set-env-vars "${ENVVARS[@]}" -o none
else
  echo "==> creating the app"
  az containerapp create -n "$APP" -g "$RG" --environment "$ENV_NAME" \
    --image "$IMAGE" --registry-server "$ACR.azurecr.io" --registry-identity system \
    --ingress external --target-port 8501 --transport auto \
    --cpu "$CPU" --memory "$MEMORY" --min-replicas 0 --max-replicas 1 \
    ${SECRETS[@]+--secrets "${SECRETS[@]}"} --env-vars "${ENVVARS[@]}" -o none
  # Streamlit keeps each session in memory: always route a browser back to the same replica.
  az containerapp ingress sticky-sessions set -n "$APP" -g "$RG" --affinity sticky -o none
fi

URL="https://$(az containerapp show -n "$APP" -g "$RG" --query properties.configuration.ingress.fqdn -o tsv)"
echo
echo "Deployed: $URL"
echo "First visit after idle takes ~20-40 s (scale from zero)."
if [ -n "$NEW_CODE" ]; then
  echo "Access code (generated, stored as a secret; save it now, it is not shown again): $ACCESS_CODE"
elif [ -n "$ACCESS_CODE" ]; then
  echo "Access code: the COURSEPILOT_ACCESS_CODE from your environment/.env"
elif [ "$REQUIRE_USER_KEY" != "1" ]; then
  echo "WARNING: no access code. Anyone with the URL can use your OpenAI key; enable sign-in (deploy/azure/README.md)."
fi
[ "$REQUIRE_USER_KEY" = "1" ] && echo "Key mode: visitors must enter their own OpenAI API key (Settings, bottom right)." || \
  echo "Key mode: server key by default; visitors may enter their own in Settings."

