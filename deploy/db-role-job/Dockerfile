# The database role job's image: the PostgreSQL client alone, pinned by digest, and the console's shipped
# app_role_grants.sql, the grants as app_role.sql gives them. It never runs the console. Built from the repository's root:
#
#   docker build -f deploy/db-role-job/Dockerfile -t <registry>/onetrace-console-db-role:<tag> .
#
# (its build context is set by Dockerfile.dockerignore beside it, BuildKit's rule, not by the root's .dockerignore)
# and given to the template by its digest (`db_role_job_image`, `<image>@sha256:<digest>`).
FROM postgres:18-alpine@sha256:160c9d77c84f677c94b26bd4756374f9e5a482a2d225b727776e4d8ad864bf58
#: The commit's time, given by the build (`--build-arg SOURCE_DATE_EPOCH=...`), as deploy/service/Dockerfile takes it:
#: declared, so the time is part of the build's cache key and a build at another time reuses none of its steps.
ARG SOURCE_DATE_EPOCH=0
# Explicit modes, so the image doesn't depend on the build host's: the grants read, the script the job runs.
COPY --chmod=0644 deploy/terraform/azure/app_role_grants.sql /job/app_role_grants.sql
COPY --chmod=0755 deploy/db-role-job/db_role.sh /job/db_role.sh
# The folder the job's user (postgres) enters, 0755 whatever the build made it.
RUN chmod 0755 /job
USER postgres
ENTRYPOINT ["/bin/sh", "/job/db_role.sh"]
