-- The console's PostgreSQL role: its managed identity's, with what the index and the replicas' tables need on the
-- database onetrace, and nothing on any other database. Run once after `terraform apply` (or the Bicep's deployment),
-- by a member of the server's admin group signed in with Entra ID, as README.md says:
--
--   export PGPASSWORD="$(az account get-access-token --resource-type oss-rdbms --query accessToken -o tsv)"
--   psql "host=<server fqdn> dbname=postgres user=<admin group's name> sslmode=verify-full" \
--     -v ON_ERROR_STOP=1 -v role=<name>-console -f app_role.sql
--
-- role is the output postgres_role: the managed identity's name, which the server maps to the identity.

-- The role, for the identity: not an admin, and not marked as signing in with MFA (a managed identity can't).
SELECT * FROM pgaadauth_create_principal(:'role', false, false);

\connect onetrace

-- The console makes its own tables: the index's schemas and its live table (index_pg), and the replicas' tables in
-- public (replica_pg). It owns what it makes; nothing else is granted.
GRANT CONNECT, CREATE, TEMPORARY ON DATABASE onetrace TO :"role";
GRANT USAGE, CREATE ON SCHEMA public TO :"role";
