#!/usr/bin/env bash
# The Deploy-to-Azure button's images step, run by the template's deployment script (Azure CLI), after the registry
# exists and before the console's app is made.
#
# For each image of the release (the console, and its database role job): on the copy path (the default) it is
# imported into the user's own registry by its digest from GHCR; on the build path ("build from source") it is built
# in the user's registry from the release's public source at its tag. Either way, its config is then read from the
# user's registry and its fingerprint checked against the release's (fingerprint_gate.sh): a mismatch stops the
# deployment, naming the image. The console then runs from the user's registry only.
#
# Inputs, as the template sets them: REGISTRY, MODE (copy or build), VERSION, GHCR, SOURCE, SOURCE_DATE_EPOCH (the
# release commit's time, the recipe's), and for each image its
# REPOSITORY, DIGEST, FINGERPRINT and DOCKERFILE (CONSOLE_*, DBROLE_*), and GATE_SH (the gate's own text).
# Output ($AZ_SCRIPTS_OUTPUT_PATH): {"console": "<registry>/<repository>@<digest>", "dbRole": "…"}.
set -euo pipefail
#: A refusal inside each image's step, which runs in `$(…)`, ends the whole step: bash doesn't carry `set -e` into a
#: command substitution without this.
shopt -s inherit_errexit

gate="$(mktemp)"
printf '%s' "$GATE_SH" > "$gate"
login="${REGISTRY}.azurecr.io"

one() {  # <name> <repository> <digest> <fingerprint> <dockerfile>; prints the image's reference in the user's registry
  local name="$1" repo="$2" digest="$3" want="$4" dockerfile="$5" got config cfg token
  if [ "$MODE" = "copy" ]; then
    az acr import --name "$REGISTRY" --source "${GHCR}/${repo}@${digest}" --image "${repo}:${VERSION}" --force >&2
    got="$digest"
  else
    az acr build --registry "$REGISTRY" --image "${repo}:${VERSION}" --file "$dockerfile" \
      --build-arg "SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH}" --no-cache "${SOURCE}#v${VERSION}" >&2
    got="$(az acr repository show --name "$REGISTRY" --image "${repo}:${VERSION}" --query digest -o tsv)"
  fi
  config="$(az acr manifest show --registry "$REGISTRY" --name "${repo}@${got}" -o json | jq -r '.config.digest')"
  token="$(az acr login --name "$REGISTRY" --expose-token --query accessToken -o tsv)"
  cfg="$(mktemp)"
  curl -fsSL -H "Authorization: Bearer ${token}" "https://${login}/v2/${repo}/blobs/${config}" -o "$cfg"
  bash "$gate" "$name" "$cfg" "$want" >&2 || exit 1
  printf '%s' "${login}/${repo}@${got}"
}

console="$(one onetrace-console "$CONSOLE_REPOSITORY" "$CONSOLE_DIGEST" "$CONSOLE_FINGERPRINT" "$CONSOLE_DOCKERFILE")"
dbrole="$(one onetrace-console-db-role "$DBROLE_REPOSITORY" "$DBROLE_DIGEST" "$DBROLE_FINGERPRINT" "$DBROLE_DOCKERFILE")"
jq -n --arg c "$console" --arg d "$dbrole" '{console: $c, dbRole: $d}' > "$AZ_SCRIPTS_OUTPUT_PATH"
