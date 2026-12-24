#!/usr/bin/env bash
# The console's three jobs, started in order and waited for, before its app is made (`startJobs`, the Deploy to
# Azure button's): the role job (the console's PostgreSQL role), init-store (the store's device key), then
# the index job (`onetrace-console index rebuild`). A job that doesn't end Succeeded stops the deployment, naming it;
# the next job isn't started.
#
# Run by the template's deployment script (Azure CLI) as an identity holding the Container Apps Jobs Operator role on
# each of the three jobs and nothing else. A role assignment can take minutes to take effect: a start, or the first read
# of a run, refused for authorization is tried again every RETRY_SECONDS for ROLE_WAIT_SECONDS, and then refused,
# naming the job.
#
# init-store writes the device key once per store and exits 1 where the store already holds one: where it has a run
# that already Succeeded (a deployment run again into the same group), it isn't started again.
#
# Inputs: RESOURCE_GROUP; JOBS, the jobs' names in order, space-separated; ROLE_WAIT_SECONDS (300), RETRY_SECONDS (15),
# POLL_SECONDS (10), JOB_WAIT_SECONDS (600).
set -euo pipefail

role_wait="${ROLE_WAIT_SECONDS:-300}"
retry="${RETRY_SECONDS:-15}"
poll="${POLL_SECONDS:-10}"
job_wait="${JOB_WAIT_SECONDS:-600}"

refused_for_role() { grep -q -E 'AuthorizationFailed|\(403\)|status code 403|Forbidden' <<<"$1"; }

# az, asked for errors only, tried again while the role isn't yet in effect; prints its standard output, the value.
# Its standard error is kept apart (a warning there never becomes part of a value) and read only to tell a refusal for
# authorization from any other failure. Stops the step, naming the job, otherwise.
az_as_role() {  # <job> <what> <az args...>
  local job="$1" what="$2" out said deadline
  shift 2
  said="$(mktemp)"
  deadline=$((SECONDS + role_wait))
  while :; do
    if out="$(az "$@" --only-show-errors 2>"$said")"; then
      rm -f "$said"
      printf '%s' "$out"
      return 0
    fi
    if refused_for_role "$(cat "$said")"; then
      if [ "$SECONDS" -lt "$deadline" ]; then
        sleep "$retry"
        continue
      fi
      echo "refusing: the job $job could not be $what: role not yet in effect" >&2
      exit 1
    fi
    # Not a refusal for authorization: az's own words, its last lines, then the refusal, so the log says what failed.
    tail -n 5 "$said" >&2
    echo "refusing: the job $job could not be $what" >&2
    exit 1
  done
}

for job in $JOBS; do
  if [[ "$job" == *-init-store ]]; then
    done_before="$(az_as_role "$job" "read" containerapp job execution list --resource-group "$RESOURCE_GROUP" \
      --name "$job" --query "[?properties.status=='Succeeded'] | length(@)" -o tsv)"
    if [ "${done_before:-0}" -gt 0 ]; then
      echo "$job: Succeeded before; not started again (the store keeps its key)"
      continue
    fi
  fi
  run="$(az_as_role "$job" "started" containerapp job start --resource-group "$RESOURCE_GROUP" --name "$job" \
    --query name -o tsv)"
  deadline=$((SECONDS + job_wait))
  while :; do
    status="$(az_as_role "$job" "read" containerapp job execution show --resource-group "$RESOURCE_GROUP" \
      --name "$job" --job-execution-name "$run" --query properties.status -o tsv)"
    case "$status" in
      Succeeded)
        echo "$job: Succeeded"
        break
        ;;
      Running | Processing | Unknown | "")
        if [ "$SECONDS" -ge "$deadline" ]; then
          echo "refusing: the job $job did not end within ${job_wait} s" >&2
          exit 1
        fi
        sleep "$poll"
        ;;
      *)
        echo "refusing: the job $job ended $status" >&2
        exit 1
        ;;
    esac
  done
done
