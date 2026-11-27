"""`onetrace-console index rebuild` and `onetrace-console index check`: the Postgres index's two commands
(`index_pg`). The index's connection string is read from `ONETRACE_CONSOLE_INDEX__DSN` alone, never from a file, and
never printed: it can hold a password.

- `index rebuild` builds the index from nothing from the store and makes it the live one, and says how many rows. One
  runs at a time: a second, while one runs, refuses with exit 1 and changes nothing.
- `index check` reads every record and every row and prints each difference; it exits 1 on any, and 0 where the
  index holds what the store gives.
"""

from __future__ import annotations

import os
import sys

#: The variable the index's connection string is read from (`ONETRACE_CONSOLE_<KEY>`, a nested key by `__`).
DSN_VARIABLE = "ONETRACE_CONSOLE_INDEX__DSN"
USAGE = "usage: onetrace-console index rebuild | check"


def main(argv: list[str], store_root) -> int:
    if argv not in (["rebuild"], ["check"]):
        print(USAGE, file=sys.stderr)
        return 2
    dsn = os.environ.get(DSN_VARIABLE, "")
    if not dsn:
        print(
            f"refusing: no index is named.\nfix: set {DSN_VARIABLE} to the index's PostgreSQL connection string.",
            file=sys.stderr,
        )
        return 2
    try:
        import psycopg
    except ImportError:
        print(
            "refusing: the index needs the postgres extra.\n"
            "fix: python -m pip install --require-hashes -r requirements-postgres.lock",
            file=sys.stderr,
        )
        return 2
    from pathlib import Path

    from onetrace_console import index_pg
    from onetrace_console.store import Store

    store = Store(Path(store_root) / "store")
    try:
        from onetrace_console import pg_auth
        from onetrace_console.index_source import CONNECT_SECONDS

        with pg_auth.connect("index", dsn, connect_timeout=CONNECT_SECONDS) as conn:
            if argv == ["rebuild"]:
                schema, count = index_pg.rebuild(conn, store)
                print(f"index rebuilt: {count} rows, from every record in the store; live as {schema}")
                return 0
            found = index_pg.check(conn, store)
    except index_pg.RebuildRunning as e:
        print(f"refusing: {e}", file=sys.stderr)
        return 1
    except index_pg.IndexNotReadable as e:
        print(f"index check: {e}", file=sys.stderr)
        return 1
    except psycopg.Error as e:
        #: The driver's own words, which never carry the connection string's password.
        print(f"refusing: the index could not be reached: {type(e).__name__}", file=sys.stderr)
        return 2
    for line in found:
        print(line)
    if found:
        print(f"index check: {len(found)} differences between the index and the store", file=sys.stderr)
        return 1
    print("index check: the index holds what the store gives")
    return 0
