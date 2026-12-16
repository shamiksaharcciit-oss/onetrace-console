#!/bin/sh
# The console's PostgreSQL role, made by the server's bootstrap identity (`<name>-db-bootstrap`, an Entra admin of the
# server), never by the console's own identity. Run as a Container Apps job; safe to run again:
#
# - the role missing: made for the console's identity by its object id
#   (pgaadauth_create_principal_with_oid, type 'service', not an admin, no MFA flag), then the grants;
# - the role there for the same object id: the grants alone, again;
# - the role there for any other identity, or not an Entra role: stop, non-zero, saying so. This job never drops,
#   renames or changes a role it didn't make for this identity.
#
# The grants are the shipped app_role_grants.sql: app_role.sql's own \connect and GRANT lines (app_role.sql also makes
# the role by name, for the step by hand). The role's object id is read with the documented
# pg_catalog.pgaadauth_list_principals(false) (rolename, objectId, ...), whichever way the role was made: by name with
# app_role.sql (a 1.1 deployment) or by object id here. Environment: PGHOST (the server), PGUSER (the bootstrap
# identity's name), ROLE (`<name>-console`), CONSOLE_OID (the console identity's object id), AZURE_CLIENT_ID (the
# bootstrap identity's client id); IDENTITY_ENDPOINT and IDENTITY_HEADER are the platform's.
#
# Exit codes: 0 done; 1 no token for the database; 2 refused, the role is another identity's or no Entra role (fix it
# by hand, as the README says); 3 the server couldn't be reached or a query failed (run the job again).
set -eu
: "${PGHOST:?}" "${PGUSER:?}" "${ROLE:?}" "${CONSOLE_OID:?}" "${AZURE_CLIENT_ID:?}" "${IDENTITY_ENDPOINT:?}" "${IDENTITY_HEADER:?}"
SQL_FILE="${APP_ROLE_SQL:-/job/app_role_grants.sql}"

token=$(wget -q -O - --header "X-IDENTITY-HEADER: ${IDENTITY_HEADER}" \
  "${IDENTITY_ENDPOINT}?resource=https%3A%2F%2Fossrdbms-aad.database.windows.net&api-version=2019-08-01&client_id=${AZURE_CLIENT_ID}" \
  | sed -n 's/.*"access_token"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p')
if [ -z "$token" ]; then
  echo "db-role: the bootstrap identity got no token for the database" >&2
  exit 1
fi
#: A connection or query failure, at any of the three psql calls: exit 3, never 2 (2 is a refusal, fixed by hand).
query_failed() {
  echo "db-role: could not query the server: $1 failed (psql exit $2). Run the job again once the server answers." >&2
  exit 3
}

export PGPASSWORD="$token" PGDATABASE=postgres PGSSLMODE="${PGSSLMODE:-verify-full}" PGSSLROOTCERT="${PGSSLROOTCERT:-system}"

#: What the server holds for ROLE: "none"; "entra <its object id>", from pgaadauth_list_principals; or "other" (a role
#: that is no Entra principal). The object id's column is read under either spelling, `objectId` or `objectid`.
held=$(psql -At -v ON_ERROR_STOP=1 -v role="$ROLE" <<'SQL'
SELECT CASE
  WHEN NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'role') THEN 'none'
  ELSE coalesce((SELECT 'entra ' || lower(coalesce(row_to_json(p)->>'objectId', row_to_json(p)->>'objectid'))
                   FROM pg_catalog.pgaadauth_list_principals(false) AS p
                   WHERE coalesce(row_to_json(p)->>'rolename', row_to_json(p)->>'roleName') = :'role'), 'other')
END;
SQL
) || query_failed "reading $ROLE" $?
case "$held" in
  none)
    psql -At -v ON_ERROR_STOP=1 -v role="$ROLE" -v oid="$CONSOLE_OID" <<'SQL' || query_failed "making $ROLE" $?
SELECT * FROM pgaadauth_create_principal_with_oid(:'role', :'oid', 'service', false, false);
SQL
    echo "db-role: made $ROLE for the console's identity ($CONSOLE_OID)"
    ;;
  entra*)
    case "${held#entra }" in
      "$(printf '%s' "$CONSOLE_OID" | tr 'A-F' 'a-f')")
        echo "db-role: $ROLE is the console's identity's already; its grants are applied again" ;;
      *)
        echo "db-role: refusing: $ROLE exists for another identity (${held#entra }); this job changes no role it didn't make for $CONSOLE_OID. Fix it as the server's Entra admin (the admin group), as the README says." >&2
        exit 2 ;;
    esac
    ;;
  *)
    echo "db-role: refusing: $ROLE exists and is not an Entra principal; this job changes no such role. Fix it as the server's Entra admin (the admin group), as the README says." >&2
    exit 2
    ;;
esac

psql -v ON_ERROR_STOP=1 -v role="$ROLE" -f "$SQL_FILE" || query_failed "applying the grants to $ROLE" $?
echo "db-role: grants applied to $ROLE"
