"""A PostgreSQL for the index's tests: a cluster of the test session's own, made with `initdb` from the binaries
`ONETRACE_TEST_PG_BIN` names (a build from PostgreSQL's source), listening on a socket in a folder of its own and on
no TCP port, and stopped at the end; or the server `ONETRACE_TEST_PG_DSN` names (CI's service container). Each test
gets a database of its own."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import uuid
from contextlib import contextmanager
from pathlib import Path

BIN = os.environ.get("ONETRACE_TEST_PG_BIN", "")
DSN = os.environ.get("ONETRACE_TEST_PG_DSN", "")


def available() -> str | None:
    """Why there is no PostgreSQL for the tests, or None where there is one."""
    if DSN:
        return None
    if not BIN:
        return "no PostgreSQL named: ONETRACE_TEST_PG_BIN (a build's bin folder) or ONETRACE_TEST_PG_DSN"
    if not (Path(BIN) / "initdb").is_file():
        return f"ONETRACE_TEST_PG_BIN names no initdb: {BIN}"
    return None


@contextmanager
def cluster():
    """A server's connection string: the one named, or a cluster made and stopped here."""
    if DSN:
        yield DSN
        return
    #: A short folder: a socket's path is at most 107 bytes.
    where = Path(tempfile.mkdtemp(prefix="pg-", dir="/tmp" if os.path.isdir("/tmp") else None))
    data, sock = where / "data", where / "s"
    sock.mkdir()
    pg = Path(BIN)
    try:
        subprocess.run(
            [pg / "initdb", "-D", data, "-U", "postgres", "--auth=trust", "--no-sync", "-E", "UTF8", "--locale=C"],
            check=True,
            capture_output=True,
        )
        subprocess.run(
            [
                pg / "pg_ctl",
                "-D",
                data,
                "-l",
                where / "log",
                "-w",
                "-o",
                f"-c listen_addresses='' -k {sock} -c fsync=off",
                "start",
            ],
            check=True,
            capture_output=True,
        )
        yield f"host={sock} user=postgres dbname=postgres"
    finally:
        subprocess.run([pg / "pg_ctl", "-D", data, "-m", "immediate", "-w", "stop"], capture_output=True)
        shutil.rmtree(where, ignore_errors=True)


def dsn_of(conn) -> str:
    """`conn`'s connection string with its password, to hand on to another connection, process or command:
    psycopg's `conn.info.dsn` never holds the password, so it alone signs in only where the server asks for none."""
    from psycopg.conninfo import make_conninfo

    password = conn.info.password
    return make_conninfo(conn.info.dsn, password=password) if password else conn.info.dsn


@contextmanager
def database(server: str):
    """A database of its own on `server`, dropped after: its connection string."""
    import psycopg

    name = f"t_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(server, autocommit=True) as admin:
        admin.execute(f'CREATE DATABASE "{name}"')
    try:
        yield (
            f"{server} dbname={name}"
            if "dbname=" not in server
            else server.replace("dbname=postgres", f"dbname={name}")
        )
    finally:
        with psycopg.connect(server, autocommit=True) as admin:
            admin.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
