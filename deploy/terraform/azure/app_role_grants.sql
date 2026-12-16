-- The grants alone, for the database role job (deploy/db-role-job), which makes the role itself by its object id.
-- The same \connect and GRANT lines as app_role.sql, which keeps its own for the step by hand; a test holds them
-- equal (tests/test_db_role_job.py).

\connect onetrace
GRANT CONNECT, CREATE, TEMPORARY ON DATABASE onetrace TO :"role";
GRANT USAGE, CREATE ON SCHEMA public TO :"role";
