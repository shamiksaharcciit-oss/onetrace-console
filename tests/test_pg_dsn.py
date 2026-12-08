"""The PostgreSQL tests hand a connection's string on with its password. psycopg's `conn.info.dsn` never holds the
password ("The password is never returned"), so a string taken from it signs in only where the server asks for none:
the tests' own cluster (`--auth=trust`), never CI's PostgreSQL, which has a password. Needs no database."""

from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace

from tests import pg_cluster

TESTS = Path(__file__).resolve().parent


def test_no_test_hands_on_a_connection_s_string_from_conn_info_dsn(examined):
    files = sorted(TESTS.glob("*.py"))
    examined(len(files), "test files")
    found = [
        f"{p.name}:{n}"
        for p in files
        #: This file names it, and pg_cluster.dsn_of is the one place that reads it, adding the password back.
        if p.name not in (Path(__file__).name, "pg_cluster.py")
        for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
        if re.search(r"\.info\.dsn\b", line)
    ]
    assert found == [], f"conn.info.dsn drops the password; use pg_cluster.dsn_of(conn): {found}"


def test_dsn_of_keeps_the_password_psycopg_leaves_out(examined):
    assert hasattr(pg_cluster, "dsn_of"), "no pg_cluster.dsn_of"
    #: As psycopg gives them: the string without the password, the password on its own.
    conn = SimpleNamespace(
        info=SimpleNamespace(dsn="host=127.0.0.1 port=5432 user=postgres dbname=t_1", password="w0rd")
    )
    examined(1, "stand-in connection")
    from psycopg.conninfo import conninfo_to_dict

    got = conninfo_to_dict(pg_cluster.dsn_of(conn))
    assert got == {"host": "127.0.0.1", "port": "5432", "user": "postgres", "dbname": "t_1", "password": "w0rd"}


def test_dsn_of_adds_no_password_where_there_is_none(examined):
    assert hasattr(pg_cluster, "dsn_of"), "no pg_cluster.dsn_of"
    conn = SimpleNamespace(info=SimpleNamespace(dsn="host=/tmp/pg-x/s user=postgres dbname=t_2", password=None))
    examined(1, "stand-in connection, trust")
    from psycopg.conninfo import conninfo_to_dict

    assert "password" not in conninfo_to_dict(pg_cluster.dsn_of(conn))
