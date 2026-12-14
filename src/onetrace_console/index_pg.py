"""The Postgres index (section 2 of `docs/design/service.md`): the rows `index_rows` derives from the store, kept in
PostgreSQL so pages that list or count read a few rows, not every record. The `[postgres]` extra installs psycopg;
nothing here is imported by the folder console.

- **A generation** is one schema, `idx_<n>`, made by `schema_version`'s SQL file and filled from the store. The live
  generation is named by the one row of `onetrace_index_live`; readers read that row, then the tables in its schema.
- **`rebuild`** makes a new generation from nothing, then in one transaction: indexes each run that arrived while it
  read the store (`arrivals` past the sequence it started at), points `onetrace_index_live` at it and drops the old
  one. A reader sees the old index or the new, never half.
- **`index_arrival`** indexes a run just written to the store into the live generation, and adds it to `arrivals`.
- **The journal** (`onetrace_index_changes`), beside the generations: every change the console indexes (an arrival, a
  comparison, a run moved) is added to it in the change's own transaction, a built index or none. A rebuild's swap
  reads it, and where anything changed since the rebuild began, takes the whole store again under its lock, so a
  change made while it ran (a first build's too) is never lost.
- **`check`** reads every record and every row and names each difference (`index_rows.differences`).

The index is never evidence: every row names its record by sha256, and the index can always be rebuilt.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from importlib import resources
from typing import Any

from onetrace_console import index_rows
from onetrace_console.bounded_json import load_json_bounded

#: The table naming the live generation: one row, its schema and generation.
LIVE = "onetrace_index_live"
#: The journal of changes indexed (`_journal`): what a rebuild's swap reads.
JOURNAL = "onetrace_index_changes"


#: The lock a rebuild holds from its first step to its swap: a session's, as a rebuild spans several transactions.
REBUILD_LOCK = int.from_bytes(hashlib.sha256(b"onetrace-console index rebuild").digest()[:8], "big", signed=True)


class RebuildRunning(RuntimeError):
    """Another rebuild of the same index holds its lock: one runs at a time, so neither takes the other's build."""


def _rebuild_lock(conn) -> bool:
    with conn.cursor() as cur:
        cur.execute("SELECT pg_try_advisory_lock(%s)", (REBUILD_LOCK,))
        return bool(cur.fetchone()[0])


class IndexNotReadable(RuntimeError):
    """The index can't be read as asked: none built, or one at a schema version this console doesn't know."""


def schema_sql(version: int = index_rows.SCHEMA_VERSION) -> str:
    return resources.files("onetrace_console").joinpath(f"index_schema/{version:04d}.sql").read_text(encoding="utf-8")


def _ident(schema: str) -> str:
    if not schema.startswith("idx_") or not schema[4:].isdigit():
        raise IndexNotReadable(f"not an index schema: {schema!r}")
    return '"' + schema + '"'


def live(conn) -> tuple[str, int] | None:
    """The live generation's schema and number, or None where no index was built."""
    with conn.cursor() as cur:
        cur.execute("SELECT to_regclass(%s)", (LIVE,))
        if cur.fetchone()[0] is None:
            return None
        cur.execute(f"SELECT schema, generation FROM {LIVE}")
        got = cur.fetchone()
    return (str(got[0]), int(got[1])) if got else None


def _ensure_live(conn) -> None:
    with conn.cursor() as cur:
        cur.execute(f"CREATE TABLE IF NOT EXISTS {LIVE} (schema text NOT NULL, generation bigint NOT NULL)")
        cur.execute(
            f"CREATE TABLE IF NOT EXISTS {JOURNAL} (sequence bigserial PRIMARY KEY, kind text NOT NULL, "
            "key text NOT NULL, other text NOT NULL DEFAULT '')"
        )


def _journal(cur, kind: str, key: str, other: str = "") -> None:
    """A change the console indexes, kept in the journal in the change's own transaction."""
    cur.execute(f"INSERT INTO {JOURNAL} (kind, key, other) VALUES (%s, %s, %s)", (kind, key, other))


def _journal_at(cur) -> int:
    cur.execute(f"SELECT coalesce(max(sequence), 0) FROM {JOURNAL}")
    return int(cur.fetchone()[0])


def _insert(cur, schema: str, rows: index_rows.Rows) -> None:
    s = _ident(schema)
    for table, (keys, cols) in index_rows.TABLES.items():
        names = [*keys, *cols]
        marks = ", ".join("%s" for _ in names)
        sql = f"INSERT INTO {s}.{table} ({', '.join(names)}) VALUES ({marks}) ON CONFLICT DO NOTHING"
        for key, values in rows.tables[table].items():
            cur.execute(sql, [*key, *(values[c] for c in cols)])


def _only(rows: index_rows.Rows, run_key: str) -> index_rows.Rows:
    """`rows` narrowed to one run's: its row, steps, team and terms."""
    out = index_rows.Rows()
    for table, (keys, _) in index_rows.TABLES.items():
        if "run_key" not in keys:
            continue
        at = keys.index("run_key")
        out.tables[table] = {k: v for k, v in rows.tables[table].items() if k[at] == run_key}
    return out


def _index_runs(cur, schema: str, store, run_keys: list[str]) -> int:
    """Index each of `run_keys` the schema does not hold yet, and write again each run it holds whose rows the store
    now gives otherwise: a run joining a pipeline changes the drift of the runs already in it. Every row is read with
    the whole store's, by the one derivation (`index_rows.derive`), so a run's rows are the ones a rebuild gives it."""
    s = _ident(schema)
    cur.execute(f"SELECT run_key FROM {s}.runs")
    held = {r[0] for r in cur.fetchall()}
    wanted = [k for k in dict.fromkeys(run_keys) if k not in held]
    if not wanted:
        return 0
    rows = index_rows.derive(store)
    had = _rows_of(cur, schema)
    moved = [k for (k,) in rows.tables["runs"] if k in held and _only(rows, k).tables != _only(had, k).tables]
    for key in moved:
        for table, (keys, _) in index_rows.TABLES.items():
            if "run_key" in keys:
                cur.execute(f"DELETE FROM {s}.{table} WHERE run_key = %s", (key,))
    for key in [*wanted, *moved]:
        _insert(cur, schema, _only(rows, key))
    return len(wanted)


def rebuild(conn, store, *, store_prefix: str = "", between=None) -> tuple[str, int]:
    """Build a new generation from nothing and make it the live one; the old one is dropped. `between`, for a test, is
    called once the store has been read and before the swap. Gives the new schema and its count of rows. One runs at a
    time (`REBUILD_LOCK`): a second, while one runs, raises `RebuildRunning` and changes nothing, so neither takes the
    other's generation or drops its build."""
    if not _rebuild_lock(conn):
        raise RebuildRunning("another rebuild of this index is running; run it again once it has ended")
    try:
        _ensure_live(conn)
        conn.commit()
        with conn.cursor() as cur:
            #: Before the store is read: every change journalled after this is taken again at the swap.
            journal_start = _journal_at(cur)
            before = live(conn)
            start = 0
            if before is not None:
                cur.execute(f"SELECT coalesce(max(sequence), 0) FROM {_ident(before[0])}.arrivals")
                start = int(cur.fetchone()[0])
            generation = (before[1] if before else 0) + 1
            schema = f"idx_{generation}"
            cur.execute(f"DROP SCHEMA IF EXISTS {_ident(schema)} CASCADE")
            cur.execute(f"CREATE SCHEMA {_ident(schema)}")
            cur.execute(f"SET LOCAL search_path TO {_ident(schema)}")
            cur.execute(schema_sql())
            rows = index_rows.derive(store)
            _insert(cur, schema, rows)
            cur.execute(
                f"INSERT INTO {_ident(schema)}.index_meta VALUES (%s, %s, %s, %s, %s)",
                (index_rows.SCHEMA_VERSION, store_prefix, generation, datetime.now(UTC), rows.count()),
            )
        conn.commit()
        if between is not None:
            between()
        with conn.cursor() as cur:
            #: The swap: no run is indexed into the old generation while it runs.
            cur.execute(f"LOCK TABLE {LIVE} IN EXCLUSIVE MODE")
            before = live(conn)
            if before is not None:
                cur.execute(
                    f"SELECT run_key FROM {_ident(before[0])}.arrivals WHERE sequence > %s ORDER BY sequence", (start,)
                )
                late = [r[0] for r in cur.fetchall()]
                _index_runs(cur, schema, store, late)
                cur.execute(
                    f"INSERT INTO {_ident(schema)}.arrivals (run_key, received_at) "
                    f"SELECT run_key, received_at FROM {_ident(before[0])}.arrivals ORDER BY sequence"
                )
            #: Anything journalled while the store was read (a comparison, a run moved, an arrival, during a first
            #: build too): the whole store taken again, under this lock, so the new generation holds it.
            cur.execute(f"SELECT kind, key FROM {JOURNAL} WHERE sequence > %s ORDER BY sequence", (journal_start,))
            changed = cur.fetchall()
            if changed:
                again = index_rows.derive(store)
                for table in index_rows.TABLES:
                    cur.execute(f"DELETE FROM {_ident(schema)}.{table}")
                _insert(cur, schema, again)
                cur.execute(f"UPDATE {_ident(schema)}.index_meta SET built_from = %s", (again.count(),))
                if before is None:
                    for kind, key in changed:
                        run = store.get_run(key) if kind == "arrival" else None
                        if run is not None:
                            cur.execute(
                                f"INSERT INTO {_ident(schema)}.arrivals (run_key, received_at) VALUES (%s, %s)",
                                (key, run.received_at),
                            )
            cur.execute(f"DELETE FROM {JOURNAL} WHERE sequence <= %s", (_journal_at(cur),))
            cur.execute(f"DELETE FROM {LIVE}")
            cur.execute(f"INSERT INTO {LIVE} VALUES (%s, %s)", (schema, generation))
            if before is not None and before[0] != schema:
                cur.execute(f"DROP SCHEMA {_ident(before[0])} CASCADE")
        conn.commit()
        return schema, rows.count()
    finally:
        try:
            conn.rollback()
            conn.execute("SELECT pg_advisory_unlock(%s)", (REBUILD_LOCK,))
            conn.commit()
        except Exception:  # noqa: BLE001 - a connection that ended let its lock go with it
            pass


def index_arrival(conn, store, run_key: str) -> bool:
    """Index a run just written to the store into the live generation, and keep its arrival; False where no index is
    built (the store holds the run either way, and the next rebuild indexes it). Its rows are read from its own record
    and from the entries the index already holds (`index_rows.arrival`), never by deriving the whole store: what can't
    be had that way is marked not current in its entry, and in the entries of runs the arrival moved, until the next
    rebuild. A comparison is indexed from itself alone (`index_comparison`)."""
    _ensure_live(conn)
    with conn.cursor() as cur:
        cur.execute(f"LOCK TABLE {LIVE} IN SHARE MODE")
        _journal(cur, "arrival", run_key)
        now = live(conn)
        if now is None:
            conn.commit()
            return False
        s = _ident(now[0])
        cur.execute(f"SELECT run_key, entry FROM {s}.runs")
        indexed = {k: (e if isinstance(e, dict) else load_json_bounded(e, "an index entry")) for k, e in cur.fetchall()}
        if run_key not in indexed:
            rows, moved = index_rows.arrival(store, run_key, list(indexed.values()))
            _insert(cur, now[0], rows)
            for key, parts in moved.items():
                entry = dict(indexed[key])
                entry[index_rows.NOT_CURRENT] = sorted({*entry.get(index_rows.NOT_CURRENT, []), *parts})
                cur.execute(
                    f"UPDATE {s}.runs SET entry = %s WHERE run_key = %s",
                    (json.dumps(entry, sort_keys=True, separators=(",", ":"), ensure_ascii=False), key),
                )
        run = store.get_run(run_key)
        cur.execute(
            f"INSERT INTO {s}.arrivals (run_key, received_at) VALUES (%s, %s)",
            (run_key, run.received_at if run is not None else ""),
        )
    conn.commit()
    return True


def index_comparison(conn, store, key: str) -> bool:
    """A comparison just made, or made again, in the live generation: its row as the store now gives it
    (`index_rows.comparison`), read from that comparison alone. False where no index is built (the next rebuild reads
    the store)."""
    _ensure_live(conn)
    with conn.cursor() as cur:
        cur.execute(f"LOCK TABLE {LIVE} IN SHARE MODE")
        _journal(cur, "comparison", key)
        now = live(conn)
        if now is None:
            conn.commit()
            return False
        cur.execute(f"DELETE FROM {_ident(now[0])}.comparisons WHERE comparison_key = %s", (key,))
        _insert(cur, now[0], index_rows.comparison(store, key))
    conn.commit()
    return True


def index_moved(conn, store, old_key: str, new_key: str) -> bool:
    """A run given a new key (`run assign`), in the live generation and in one transaction: the old key's rows go and
    the new key's arrive, its team's among them, with every comparison naming either key as the store now holds it.
    False where no index is built (nothing to move: the next rebuild reads the store)."""
    _ensure_live(conn)
    with conn.cursor() as cur:
        cur.execute(f"LOCK TABLE {LIVE} IN SHARE MODE")
        _journal(cur, "moved", old_key, new_key)
        now = live(conn)
        if now is None:
            conn.commit()
            return False
        s = _ident(now[0])
        keys = [old_key, new_key]
        for table, (cols_key, _) in index_rows.TABLES.items():
            if "run_key" in cols_key:
                cur.execute(f"DELETE FROM {s}.{table} WHERE run_key = ANY(%s)", (keys,))
        cur.execute(f"DELETE FROM {s}.comparisons WHERE run_a = ANY(%s) OR run_b = ANY(%s)", (keys, keys))
        rows = index_rows.derive(store)
        moved = _only(rows, new_key)
        moved.tables["comparisons"] = {
            k: v for k, v in rows.tables["comparisons"].items() if new_key in (v["run_a"], v["run_b"])
        }
        _insert(cur, now[0], moved)
    conn.commit()
    return True


def read_rows(conn) -> index_rows.Rows:
    """Every row the live generation holds, as `index_rows` gives them."""
    now = live(conn)
    if now is None:
        raise IndexNotReadable("no index is built: run onetrace-console index rebuild")
    s = _ident(now[0])
    with conn.cursor() as cur:
        cur.execute(f"SELECT schema_version FROM {s}.index_meta")
        version = cur.fetchone()
        if version is None or int(version[0]) != index_rows.SCHEMA_VERSION:
            raise IndexNotReadable(
                f"the index is at schema version {version[0] if version else 'none'}, which this console does not "
                f"read ({index_rows.SCHEMA_VERSION}): run onetrace-console index rebuild"
            )
        return _rows_of(cur, now[0])


def _rows_of(cur, schema: str) -> index_rows.Rows:
    """Every row `schema` holds, as `index_rows` gives them."""
    s = _ident(schema)
    out = index_rows.Rows()
    for table, (keys, cols) in index_rows.TABLES.items():
        cur.execute(f"SELECT {', '.join([*keys, *cols])} FROM {s}.{table}")
        for got in cur.fetchall():
            row = dict(zip([*keys, *cols], got))
            out.add(table, {k: _as_derived(v) for k, v in row.items()})
    return out


def _as_derived(value: Any) -> Any:
    """A column as `index_rows` derives it: a JSON column read back as the same text it was written as."""
    if isinstance(value, dict | list):
        return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return value


def check(conn, store) -> list[str]:
    """Every difference between the live index and the store (`index_rows.differences`); none where they agree."""
    return index_rows.differences(index_rows.derive(store), read_rows(conn))


def run_index_doc(conn, team: str | None = None) -> tuple[dict, str]:
    """The run index document the live generation holds (`index_rows.as_run_index`), and when it was built: every
    run's, or `team`'s alone, with the comparisons between that team's runs."""
    rows = read_rows(conn)
    if team is not None:
        kept = {k for k, r in rows.tables["runs"].items() if r["team"] == team}
        keys = {k[0] for k in kept}
        narrowed = index_rows.Rows()
        for table, (cols_key, _) in index_rows.TABLES.items():
            if "run_key" in cols_key:
                at = cols_key.index("run_key")
                narrowed.tables[table] = {k: v for k, v in rows.tables[table].items() if k[at] in keys}
        narrowed.tables["comparisons"] = {
            k: v for k, v in rows.tables["comparisons"].items() if v["run_a"] in keys and v["run_b"] in keys
        }
        rows = narrowed
    now = live(conn)
    assert now is not None
    with conn.cursor() as cur:
        cur.execute(f"SELECT built_at FROM {_ident(now[0])}.index_meta")
        built = cur.fetchone()[0]
    return index_rows.as_run_index(rows), built.isoformat() if built is not None else ""
