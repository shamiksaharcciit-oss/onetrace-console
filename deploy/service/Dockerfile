# The console as a service (section 4 of docs/design/service.md): one image for every replica. Built from the
# repository's root (`docker build -f deploy/service/Dockerfile .`), in CI only (.github/workflows/image-check.yml),
# twice, its two digests compared. Never built on the machine these were written on.
#
# - The base is python:3.12-slim by the digest the console's other images pin.
# - The build stage makes the console's own wheel from this tree, with setuptools by hash (requirements-build.txt) and
#   the tree's reproducible backend; the final stage has no compiler and installs, each by hash: the console's pins
#   (requirements.lock, through tools/install_pinned.py, for its install report), the s3, azure, postgres and approvals extras'
#   locks, and the wheel made in the build stage, by the sha256 it has there.
# - It runs as a user with no shell and no home of its own, uid 10001, and writes only /data (the store root, a volume)
#   and /tmp. Run it with its root file system read-only.
# - Every setting comes from the environment or a mounted file (`ONETRACE_CONSOLE_…`, config_env): none is baked in,
#   and no secret. Its probes are /healthz and /readyz.

# Every COPY gives its files mode 0644 (`--chmod`), so the image's layers don't depend on the build host's modes: a
# Windows checkout makes every file 0755, and the wheel's backend keeps a file's execute bit. A copied folder is 0644
# too, which only root can enter: the build stage's never leave it, and in the final stage /approvals and /dist are
# removed and what stays under /pins is set to 0755 for folders and 0644 for files, so the console's user (10001)
# reads it. Fixed modes, the same on every host; nothing the image runs is executed by its own mode.
FROM python:3.12-slim@sha256:f77ac9e44ae96ef2c90b8053ea08c31f8be030f824196b0ae4db6d462c84e51f AS build
#: The commit's time, given by the build (`--build-arg SOURCE_DATE_EPOCH=...`), so two builds make one wheel.
ARG SOURCE_DATE_EPOCH=0
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONDONTWRITEBYTECODE=1 SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH}
WORKDIR /src
COPY --chmod=0644 pyproject.toml MANIFEST.in LICENSE README.md PYPI_DESCRIPTION.md requirements-build.txt ./
COPY --chmod=0644 tools/build_backend/ ./tools/build_backend/
COPY --chmod=0644 src/ ./src/
RUN python -m pip install --require-hashes -r requirements-build.txt \
    && python -m pip wheel --no-deps --no-build-isolation -w /dist .

FROM python:3.12-slim@sha256:f77ac9e44ae96ef2c90b8053ea08c31f8be030f824196b0ae4db6d462c84e51f
#: The commit's time again, for this stage's RUN steps alone (an ARG is its stage's own): pip compiles each module it
#: installs, and with it the .pyc are checked-hash, so two builds' layers are the same. Not in the image's environment.
ARG SOURCE_DATE_EPOCH=0
#: SSL_CERT_FILE names the base image's CA bundle (Debian's ca-certificates) for OpenSSL: psycopg-binary bundles its own
#: libpq and OpenSSL, which find no system roots, so `sslrootcert=system` refused every server without it. Not a console
#: setting; deploy/service/check_image.sh checks it in a built image.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    ONETRACE_CONSOLE_STORE_ROOT=/data \
    SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt
WORKDIR /pins
COPY --chmod=0644 requirements.lock requirements-s3.lock requirements-azure.lock requirements-postgres.lock requirements-approvals.lock ./
#: The approvals extra's wheel, oneloop-verify, which isn't on PyPI: from the build context named `approvals`
#: (`docker buildx build --build-context approvals=wheelhouse/approvals ...`, or the release's assets folder), never
#: from this repository's context, which leaves the wheelhouse out. Without that context the build stops here.
COPY --chmod=0644 --from=approvals oneloop_verify-0.2.2-py3-none-any.whl /approvals/
COPY --chmod=0644 tools/install_pinned.py ./tools/install_pinned.py
COPY --chmod=0644 src/onetrace_console/install_report.py ./src/onetrace_console/install_report.py
COPY --chmod=0644 --from=build /dist/ /dist/
RUN python tools/install_pinned.py \
    && python -m pip install --require-hashes -r requirements-s3.lock -r requirements-azure.lock -r requirements-postgres.lock \
    && python -m pip install --require-hashes --no-index --find-links /approvals -r requirements-approvals.lock \
    && rm -rf /approvals \
    && printf 'onetrace-console @ file://%s --hash=sha256:%s\n' "$(ls /dist/*.whl)" "$(sha256sum /dist/*.whl | cut -c1-64)" > console.txt \
    && python -m pip install --no-deps --require-hashes -r console.txt \
    && rm -rf /dist /pins/src \
    && find /pins -type d -exec chmod 0755 {} + \
    && find /pins -type f -exec chmod 0644 {} +
RUN useradd --no-create-home --uid 10001 --shell /usr/sbin/nologin console \
    && mkdir -p /data \
    && chown console:console /data \
    && mkdir -p /etc/onetrace-console \
    && printf '{}\n' > /etc/onetrace-console/config.json
#: An empty configuration file, named: with none named the console runs in local mode, on loopback alone, and reads no
#: setting from the environment. Every setting is still its default or the environment's; sign-in is on by default.
ENV ONETRACE_CONSOLE_CONFIG=/etc/onetrace-console/config.json
USER 10001
WORKDIR /data
VOLUME ["/data"]
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import ssl, urllib.request as u\ntry:\n    u.urlopen('https://127.0.0.1:8080/healthz', timeout=3, context=ssl._create_unverified_context()).read()\nexcept OSError:\n    u.urlopen('http://127.0.0.1:8080/healthz', timeout=3).read()"]
CMD ["python", "-m", "onetrace_console", "serve"]
