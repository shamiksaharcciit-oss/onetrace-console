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
# Output ($AZ_SCRIPTS_OUTPUT_PATH): {"console": "<registry>/<repository>@<digest>", "dbRole": "…", "fingerprints":
# {"console": "<fingerprint>", "dbRole": "…"}}, each the release's, which the gate passed.
set -euo pipefail
#: A refusal inside each image's step, which runs in `$(…)`, ends the whole step: bash doesn't carry `set -e` into a
#: command substitution without this.
shopt -s inherit_errexit

gate="$(mktemp)"
printf '%s' "$GATE_SH" > "$gate"
login="${REGISTRY}.azurecr.io"

one() {  # <name> <repository> <digest> <fingerprint> <dockerfile>; prints the image's reference in the user's registry
  local name="$1" repo="$2" digest="$3" want="$4" dockerfile="$5" got config cfg refresh exchange auth code access
  if [ "$MODE" = "copy" ]; then
    az acr import --name "$REGISTRY" --source "${GHCR}/${repo}@${digest}" --image "${repo}:${VERSION}" --force >&2
    got="$digest"
  else
    az acr build --registry "$REGISTRY" --image "${repo}:${VERSION}" --file "$dockerfile" \
      --build-arg "SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH}" --no-cache "${SOURCE}#v${VERSION}" >&2
    got="$(az acr repository show --name "$REGISTRY" --image "${repo}:${VERSION}" --query digest -o tsv)"
  fi
  config="$(az acr manifest show --registry "$REGISTRY" --name "${repo}@${got}" -o json | jq -r '.config.digest')"
  #: `--expose-token` gives a refresh token, which the registry's /v2/ API doesn't take: it is exchanged at the
  #: registry's /oauth2/token for an access token scoped to pulling this one repository. Neither token is printed or put
  #: on a command line: the refresh token goes on curl's standard input, the access token into a header file only this
  #: step can read (mktemp's 0600), removed when the config is read.
  refresh="$(az acr login --name "$REGISTRY" --expose-token --query accessToken -o tsv)"
  exchange="$(mktemp)" auth="$(mktemp)" cfg="$(mktemp)"
  if ! code="$(printf '%s' "$refresh" | curl -sS -o "$exchange" -w '%{http_code}' -X POST \
      --data-urlencode "grant_type=refresh_token" --data-urlencode "service=${login}" \
      --data-urlencode "scope=repository:${repo}:pull" --data-urlencode "refresh_token@-" \
      "https://${login}/oauth2/token" 2>/dev/null)"; then
    echo "refusing: ${name}: the registry's token exchange could not be reached" >&2
    exit 1
  fi
  if [ "$code" != "200" ]; then
    echo "refusing: ${name}: the registry's token exchange answered HTTP ${code}, not 200" >&2
    exit 1
  fi
  access="$(jq -r '.access_token // empty' "$exchange")"
  if [ -z "$access" ]; then
    echo "refusing: ${name}: the registry's token exchange gave no access token" >&2
    exit 1
  fi
  printf 'Authorization: Bearer %s\n' "$access" > "$auth"
  curl -fsSL -H "@${auth}" "https://${login}/v2/${repo}/blobs/${config}" -o "$cfg"
  rm -f "$exchange" "$auth"
  bash "$gate" "$name" "$cfg" "$want" >&2 || exit 1
  printf '%s' "${login}/${repo}@${got}"
}

console="$(one onetrace-console "$CONSOLE_REPOSITORY" "$CONSOLE_DIGEST" "$CONSOLE_FINGERPRINT" "$CONSOLE_DOCKERFILE")"
dbrole="$(one onetrace-console-db-role "$DBROLE_REPOSITORY" "$DBROLE_DIGEST" "$DBROLE_FINGERPRINT" "$DBROLE_DOCKERFILE")"
#: Each image's fingerprint, in the step's log (`az deployment-scripts show-log`): the gate passed it, so it is the
#: release's. (Each image's step runs in `$(...)`, where its own lines can't reach the log.)
echo "onetrace-console: fingerprint ${CONSOLE_FINGERPRINT} equals the release's (${console})"
echo "onetrace-console-db-role: fingerprint ${DBROLE_FINGERPRINT} equals the release's (${dbrole})"
jq -n --arg c "$console" --arg d "$dbrole" --arg cf "$CONSOLE_FINGERPRINT" --arg df "$DBROLE_FINGERPRINT" \
  '{console: $c, dbRole: $d, fingerprints: {console: $cf, dbRole: $df}}' > "$AZ_SCRIPTS_OUTPUT_PATH"
