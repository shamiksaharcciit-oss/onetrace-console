"""The Postgres index (`index_pg`): a rebuild from nothing holds what the store gives; `check` reports a row removed,
a row changed and a run missing; a run arriving during a rebuild is indexed; an index at a version this console doesn't
know is refused; a run given another team moves in the index with the store, or doesn't move at all; the pages show
only the runs the store holds under the team asked for. Against the PostgreSQL `tests/pg_cluster.py` names, a cluster
made from a build's binaries or CI's service container, skipped where none is named; the tests needing no database
(a stand-in index, an index not reached) run everywhere."""

from __future__ import annotations

import json

import pytest

pytest.importorskip("psycopg")

import psycopg  # noqa: E402

from onetrace_console import index_pg, index_rows  # noqa: E402
from onetrace_console.ingest import accept  # noqa: E402
from onetrace_console.store import Store  # noqa: E402
from tests import pg_cluster  # noqa: E402
from tests.test_explain_panel import pair  # noqa: E402, F401 - a fixture, requested by `local`
from tests.test_explain_setup import local  # noqa: E402, F401 - a fixture, requested by name


@pytest.fixture(scope="module")
def pg_server():
    if pg_cluster.available() is not None:
        pytest.skip(str(pg_cluster.available()))
    with pg_cluster.cluster() as dsn:
        yield dsn


@pytest.fixture
def conn(pg_server):
    with pg_cluster.database(pg_server) as dsn, psycopg.connect(dsn) as c:
        yield c


@pytest.fixture
def stored(tmp_path, delivery):
    s = Store(tmp_path / "store")
    run = accept(delivery, s).run
    return s, run


def test_a_rebuild_from_nothing_holds_what_the_store_gives(conn, stored, examined):
    s, run = stored
    schema, count = index_pg.rebuild(conn, s)
    examined(count, "rows indexed")
    assert schema == "idx_1"
    assert index_pg.check(conn, s) == []
    assert index_pg.read_rows(conn).tables == index_rows.derive(s).tables
    assert (run.key,) in index_pg.read_rows(conn).tables["runs"]


def test_a_second_rebuild_makes_a_new_generation_and_drops_the_old(conn, stored):
    s, _ = stored
    index_pg.rebuild(conn, s)
    assert index_pg.rebuild(conn, s)[0] == "idx_2"
    with conn.cursor() as cur:
        cur.execute("SELECT nspname FROM pg_namespace WHERE nspname LIKE 'idx_%' ORDER BY 1")
        assert [r[0] for r in cur.fetchall()] == ["idx_2"]
    assert index_pg.check(conn, s) == []


def test_a_row_removed_a_row_changed_and_a_run_missing_are_each_reported(conn, stored, delivery):
    s, run = stored
    index_pg.rebuild(conn, s)
    with conn.cursor() as cur:
        cur.execute("DELETE FROM idx_1.steps WHERE run_key = %s AND ordinal = 0", (run.key,))
        cur.execute("UPDATE idx_1.runs SET verdict = 'planted' WHERE run_key = %s", (run.key,))
    conn.commit()
    other = accept(delivery, s, team="b").run
    said = index_pg.check(conn, s)
    assert f"steps run_key {run.key}, ordinal 0: a record with no row" in said
    assert any(d.startswith(f"runs run_key {run.key}: verdict is 'planted' in the index") for d in said)
    assert f"runs run_key {other.key}: a record with no row" in said


def test_a_run_arriving_during_a_rebuild_is_indexed(conn, stored, delivery):
    s, first = stored
    index_pg.rebuild(conn, s)
    late = []

    def arrive():
        #: Written to the store and indexed into the live generation, after the rebuild read the store.
        run = accept(delivery, s, team="late").run
        late.append(run.key)
        with psycopg.connect(pg_cluster.dsn_of(conn)) as other:
            assert index_pg.index_arrival(other, s, run.key) is True

    schema, _ = index_pg.rebuild(conn, s, between=arrive)
    assert schema == "idx_2"
    assert (late[0],) in index_pg.read_rows(conn).tables["runs"]
    #: The late run joined the pipeline of the run the rebuild had read, which became that pipeline's baseline: the
    #: new generation holds that run's drift as the store now gives it, not as the rebuild first read it.
    held = json.loads(index_pg.read_rows(conn).tables["runs"][(first.key,)]["entry"])
    assert held["list"].get("drift") == {"baseline": True, "index": "1"}, held["list"].get("drift")
    assert index_pg.check(conn, s) == []


def test_an_index_at_a_version_this_console_does_not_know_is_refused(conn, stored):
    s, _ = stored
    index_pg.rebuild(conn, s)
    with conn.cursor() as cur:
        cur.execute("UPDATE idx_1.index_meta SET schema_version = 99")
    conn.commit()
    with pytest.raises(index_pg.IndexNotReadable, match="schema version 99"):
        index_pg.read_rows(conn)


def test_no_index_built_is_said(conn, stored):
    with pytest.raises(index_pg.IndexNotReadable, match="no index is built"):
        index_pg.read_rows(conn)


def test_the_commands_rebuild_and_check_and_exit_1_on_a_difference(conn, tmp_path, delivery, monkeypatch, capsys):
    from onetrace_console import index_cli
    from onetrace_console.__main__ import main

    monkeypatch.delenv("ONETRACE_CONSOLE_CONFIG", raising=False)
    monkeypatch.chdir(tmp_path)
    s = Store(tmp_path / "store" / "store")
    run = accept(delivery, s).run
    monkeypatch.setenv(index_cli.DSN_VARIABLE, pg_cluster.dsn_of(conn))
    assert main(["index", "rebuild"]) == 0
    assert "index rebuilt:" in capsys.readouterr().out
    assert main(["index", "check"]) == 0
    assert "the index holds what the store gives" in capsys.readouterr().out
    with conn.cursor() as cur:
        cur.execute("DELETE FROM idx_1.runs WHERE run_key = %s", (run.key,))
    conn.commit()
    assert main(["index", "check"]) == 1
    got = capsys.readouterr()
    assert f"runs run_key {run.key}: a record with no row" in got.out
    assert "differences between the index and the store" in got.err


def test_the_runs_page_s_index_is_read_from_the_index_for_each_team(conn, tmp_path, delivery, monkeypatch):
    from onetrace_console import index_cli, index_source, run_index

    s = Store(tmp_path / "store")
    a = accept(delivery, s, team="alpha").run
    accept(delivery, s, team="beta")
    index_pg.rebuild(conn, s)
    monkeypatch.setenv(index_cli.DSN_VARIABLE, pg_cluster.dsn_of(conn))
    every = index_source.read(tmp_path, store=s)
    assert every.pop(index_source.LISTED)["from"] == "index"
    assert every == json.loads(json.dumps(run_index.build(s)))
    alpha = index_source.read(tmp_path, "alpha", store=s)
    assert [r["key"] for r in alpha["runs"]] == [a.key]


def _not_current_until_a_rebuild(conn, s, keys: set[str]) -> None:
    """`index check` names the rows an arrival left not current, and only those, each marked not current in the index
    (so the Runs page says so); a rebuild makes every one current. The arrival's own drift is always one: its
    pipeline's drift report needs the records of the pipeline's runs."""
    import re

    named = {m.group(1) for d in index_pg.check(conn, s) for m in [re.search(r"run_key ([0-9a-f]{64})", d)] if m}
    assert named == keys, (named, keys)
    held = index_pg.read_rows(conn).tables["runs"]
    for key in keys:
        assert "drift" in json.loads(held[(key,)]["entry"]).get("not_current", []), f"{key[:12]} is not marked"
    index_pg.rebuild(conn, s)
    assert index_pg.check(conn, s) == []


def test_a_run_delivered_is_indexed_as_it_arrives(conn, tmp_path, delivery, monkeypatch):
    from onetrace_console import index_cli, index_source

    s = Store(tmp_path / "store")
    first = accept(delivery, s).run
    index_pg.rebuild(conn, s)
    monkeypatch.setenv(index_cli.DSN_VARIABLE, pg_cluster.dsn_of(conn))
    late = accept(delivery, s, team="late").run
    index_source.arrived(s, late.key)
    assert (late.key,) in index_pg.read_rows(conn).tables["runs"]
    #: The late run joined the first run's pipeline, whose drift report changes with it.
    _not_current_until_a_rebuild(conn, s, {first.key, late.key})


def _index_one(dsn: str, root: str, run_key: str, start) -> None:
    from onetrace_console import index_pg

    with psycopg.connect(dsn) as c:
        start.wait()
        index_pg.index_arrival(c, Store(root), run_key)


def test_a_run_indexed_by_three_processes_at_once_is_indexed_once(conn, stored, delivery):
    import multiprocessing

    s, first = stored
    index_pg.rebuild(conn, s)
    late = accept(delivery, s, team="late").run
    spawn = multiprocessing.get_context("spawn")
    start = spawn.Barrier(3)
    procs = [
        spawn.Process(target=_index_one, args=(pg_cluster.dsn_of(conn), str(s.root), late.key, start)) for _ in range(3)
    ]
    for p in procs:
        p.start()
    for p in procs:
        p.join(timeout=300)
    assert [p.exitcode for p in procs] == [0, 0, 0]
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM idx_1.arrivals WHERE run_key = %s", (late.key,))
        assert cur.fetchone()[0] == 3
        cur.execute("SELECT count(*) FROM idx_1.runs WHERE run_key = %s", (late.key,))
        assert cur.fetchone()[0] == 1
    conn.commit()
    _not_current_until_a_rebuild(conn, s, {first.key, late.key})


def test_a_run_given_another_team_leaves_the_old_team_s_index_and_is_in_the_new_team_s(
    conn, tmp_path, delivery, monkeypatch
):
    from onetrace_console import index_cli, team_assign

    s = Store(tmp_path / "store")
    run = accept(delivery, s, team="a").run
    index_pg.rebuild(conn, s)
    monkeypatch.setenv(index_cli.DSN_VARIABLE, pg_cluster.dsn_of(conn))
    got = team_assign.assign(s, tmp_path, run, "b")
    assert got.old_key not in [r["key"] for r in index_pg.run_index_doc(conn, "a")[0]["runs"]]
    assert got.new_key in [r["key"] for r in index_pg.run_index_doc(conn, "b")[0]["runs"]]
    assert index_pg.check(conn, s) == []


def test_a_row_edited_in_the_index_to_another_team_s_run_is_not_shown(conn, tmp_path, delivery, monkeypatch):
    from onetrace_console import index_cli, index_source

    s = Store(tmp_path / "store")
    a = accept(delivery, s, team="a").run
    b = accept(delivery, s, team="b").run
    index_pg.rebuild(conn, s)
    with conn.cursor() as cur:
        cur.execute("UPDATE idx_1.runs SET team = 'a' WHERE run_key = %s", (b.key,))
        cur.execute("UPDATE idx_1.teams SET team = 'a' WHERE run_key = %s", (b.key,))
    conn.commit()
    monkeypatch.setenv(index_cli.DSN_VARIABLE, pg_cluster.dsn_of(conn))
    assert {r["key"] for r in index_pg.run_index_doc(conn, "a")[0]["runs"]} == {a.key, b.key}, "the row is edited"
    assert [r["key"] for r in index_source.read(tmp_path, "a", store=s)["runs"]] == [a.key]


class _Conn:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _Scripted:
    """A stand-in connection whose rebuild lock another holds (or not); every statement kept."""

    def __init__(self, held: bool) -> None:
        self.held, self.sql, self.last = held, [], ""

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def cursor(self):
        return self

    def execute(self, sql, params=()):
        self.sql.append(sql)
        self.last = sql
        return self

    def fetchone(self):
        if "pg_try_advisory_lock" in self.last:
            return (not self.held,)
        return (None,) if "to_regclass" in self.last else (0,)

    def fetchall(self):
        return []

    def commit(self):
        pass

    def rollback(self):
        pass


RUNNING = getattr(index_pg, "RebuildRunning", type("NoRebuildRunning", (Exception,), {}))


def test_a_rebuild_while_another_runs_is_refused_and_drops_or_makes_nothing(stored):
    s, _ = stored
    conn = _Scripted(held=True)
    with pytest.raises(RUNNING, match="another rebuild of this index is running"):
        index_pg.rebuild(conn, s)
    assert not [q for q in conn.sql if "DROP" in q or "CREATE SCHEMA" in q or "INSERT" in q], conn.sql


def test_the_rebuild_command_while_another_runs_refuses_with_1(tmp_path, delivery, monkeypatch, capsys):
    from onetrace_console import index_cli

    accept(delivery, Store(tmp_path / "store"))
    monkeypatch.setenv(index_cli.DSN_VARIABLE, "host=stand-in")
    monkeypatch.setattr(psycopg, "connect", lambda *a, **k: _Scripted(held=True))
    assert index_cli.main(["rebuild"], tmp_path) == 1
    assert "refusing: another rebuild of this index is running" in capsys.readouterr().err


def _stand_in(monkeypatch, doc=None, moved=None):
    """The index named, its connection a stand-in: `run_index_doc` gives `doc`, `index_moved` does `moved`."""
    from onetrace_console import index_cli

    monkeypatch.setenv(index_cli.DSN_VARIABLE, "host=stand-in")
    monkeypatch.setattr(psycopg, "connect", lambda *a, **k: _Conn())
    if doc is not None:
        monkeypatch.setattr(index_pg, "run_index_doc", lambda conn, team=None: (doc, "built"))
    if moved is not None:
        monkeypatch.setattr(index_pg, "index_moved", moved)


def _entry(key: str) -> dict:
    return {"key": key, "run_id": "r"}


def test_the_pages_show_an_index_row_only_where_the_store_holds_that_run_under_that_team(
    tmp_path, delivery, monkeypatch, examined
):
    from onetrace_console import index_source

    s = Store(tmp_path / "store")
    a = accept(delivery, s, team="a").run
    b = accept(delivery, s, team="b").run
    gone = "f" * 64
    doc = {
        "format": 1,
        "runs": [_entry(a.key), _entry(b.key), _entry(gone)],
        "comparisons": [{"key": "c1", "a": a.key, "b": b.key}, {"key": "c2", "a": b.key, "b": a.key}],
    }
    _stand_in(monkeypatch, doc=doc)
    examined(len(doc["runs"]), "index rows read against the store")
    as_a = index_source.read(tmp_path, "a", store=s)
    assert [r["key"] for r in as_a["runs"]] == [a.key], "b's run, in a row a's view read, is not drawn"
    assert as_a["comparisons"] == [], "a comparison with a run not shown is not shown"
    every = index_source.read(tmp_path, store=s)
    assert [r["key"] for r in every["runs"]] == [a.key, b.key], "a key the store doesn't hold is not drawn"
    assert len(every["comparisons"]) == 2


def test_a_run_assign_the_index_can_t_reach_moves_nothing_and_says_so(tmp_path, delivery, monkeypatch):
    from onetrace_console import index_cli, team_assign

    s = Store(tmp_path / "store")
    run = accept(delivery, s, team="a").run
    monkeypatch.setenv(index_cli.DSN_VARIABLE, "host=127.0.0.1 port=9 connect_timeout=2 user=nobody dbname=none")
    with pytest.raises(team_assign.AssignRefused, match="could not be reached.*is not moved"):
        team_assign.assign(s, tmp_path, run, "b")
    assert s.get_run(run.key) is not None and s.get_run(run.key).team == "a"
    assert s.get_run(team_assign.team_key(run, "b")) is None


def test_a_run_assign_the_index_can_t_write_puts_the_run_back_and_says_so(tmp_path, delivery, monkeypatch):
    from onetrace_console import team_assign

    s = Store(tmp_path / "store")
    run = accept(delivery, s, team="a").run

    def refused(conn, store, old, new):
        assert store.get_run(new) is not None, "the store has moved it when the index is written"
        raise psycopg.OperationalError("planted")

    _stand_in(monkeypatch, moved=refused)
    with pytest.raises(team_assign.AssignRefused, match="could not be written.*put back"):
        team_assign.assign(s, tmp_path, run, "b")
    assert s.get_run(run.key) is not None and s.get_run(run.key).team == "a"
    assert s.get_run(team_assign.team_key(run, "b")) is None


def _built(s: Store, key: str) -> dict:
    """The run's entry as the store root's run index gives it: what its record says."""
    from onetrace_console import run_index

    return next(r for r in json.loads(json.dumps(run_index.build(s)))["runs"] if r["key"] == key)


def test_a_verdict_edited_in_the_index_is_not_drawn_the_record_s_is(conn, tmp_path, delivery, monkeypatch):
    from onetrace_console import index_cli, index_source, run_index

    s = Store(tmp_path / "store")
    run = accept(delivery, s).run
    index_pg.rebuild(conn, s)
    with conn.cursor() as cur:
        cur.execute("SELECT entry FROM idx_1.runs WHERE run_key = %s", (run.key,))
        got = cur.fetchone()[0]
        entry = got if isinstance(got, dict) else json.loads(got)
        entry["verdict"] = "PLANTED"
        entry[run_index.LIST]["word"] = "planted"
        cur.execute(
            "UPDATE idx_1.runs SET entry = %s::jsonb, verdict = 'PLANTED', word = 'planted' WHERE run_key = %s",
            (json.dumps(entry), run.key),
        )
    conn.commit()
    monkeypatch.setenv(index_cli.DSN_VARIABLE, pg_cluster.dsn_of(conn))
    (drawn,) = index_source.read(tmp_path, store=s)["runs"]
    record = _built(s, run.key)
    assert drawn["verdict"] == record["verdict"] != "PLANTED"
    assert drawn[run_index.LIST]["word"] == record[run_index.LIST]["word"] != "planted"


def test_each_shown_run_s_verdict_is_read_from_its_record_never_the_row(tmp_path, delivery, monkeypatch, examined):
    from onetrace_console import index_source, run_index

    s = Store(tmp_path / "store")
    run = accept(delivery, s).run
    record = _built(s, run.key)
    row = json.loads(json.dumps(record))
    row["verdict"] = "PLANTED"
    row[run_index.LIST].update(word="planted", word_at="never", seal="0" * 64, unchecked=True)
    _stand_in(monkeypatch, doc={"format": 1, "runs": [row], "comparisons": []})
    (drawn,) = index_source.read(tmp_path, store=s)["runs"]
    examined(1, "rows whose verdict was planted")
    assert drawn["verdict"] == record["verdict"]
    for field in ("unchecked", "word", "word_at", "seal"):
        assert drawn[run_index.LIST][field] == record[run_index.LIST][field], field
    assert drawn["pipeline_label"] == row["pipeline_label"], "the listing is the index's"


# ------------------------------------------------------------------ a comparison, indexed as it is made


def test_a_comparison_the_console_makes_is_handed_to_the_index_as_it_is_made(local, monkeypatch):
    from onetrace_console import index_source
    from onetrace_console.serve import Handler
    from tests.test_audit_events import _post

    base, _root, _store, comparison, _config = local
    handed: list[str] = []
    monkeypatch.setattr(index_source, "compared", lambda store, key: handed.append(key), raising=False)
    url = f"{base}/compare?a={comparison.run_a}&b={comparison.run_b}"
    assert _post(url)[0] == 200
    assert handed == [], "held already: nothing made, nothing to index"
    Handler.store.withdraw_comparison(comparison.key)
    assert _post(url)[0] == 200
    assert handed == [comparison.key]


def test_one_comparison_s_row_is_the_row_the_whole_store_gives_it(local):
    _base, _root, store, comparison, _config = local
    one = getattr(index_rows, "comparison", None)
    assert one is not None, "no row is read from one comparison alone"
    want = {k: v for k, v in index_rows.derive(store).tables["comparisons"].items() if k == (comparison.key,)}
    assert one(store, comparison.key).tables["comparisons"] == want and want
    assert one(store, "0" * 64).count() == 0


def _with_password(conn) -> str:
    """The connection's string with its password, as `pg_cluster.dsn_of` gives it, made from the connection's own
    parameters: the failing-first check runs this file over trees whose `tests/pg_cluster.py` has no `dsn_of`."""
    from psycopg.conninfo import make_conninfo

    password = conn.info.password
    return make_conninfo(**conn.info.get_parameters(), **({"password": password} if password else {}))


def test_a_comparison_made_after_a_rebuild_is_listed_from_the_index_at_once(conn, local, monkeypatch):
    """The console makes the comparison as a reader asks for it (POST /compare), after the index was rebuilt without
    it; the index lists it at once, and check finds nothing to name."""
    from onetrace_console import index_cli, index_source
    from tests.test_audit_events import _post

    base, root, store, comparison, _config = local
    store.withdraw_comparison(comparison.key)
    index_pg.rebuild(conn, store)
    assert index_pg.read_rows(conn).tables["comparisons"] == {}
    monkeypatch.setenv(index_cli.DSN_VARIABLE, _with_password(conn))
    assert _post(f"{base}/compare?a={comparison.run_a}&b={comparison.run_b}")[0] == 200
    assert store.get_comparison(comparison.key) is not None, "the console made no comparison"
    assert list(index_pg.read_rows(conn).tables["comparisons"]) == [(comparison.key,)], (
        "the comparison the console made is not in the index until the next rebuild"
    )
    assert index_pg.check(conn, store) == []
    listed = index_source.read(root, store=store)
    assert listed.pop(index_source.LISTED)["from"] == "index"
    assert [c["key"] for c in listed["comparisons"]] == [comparison.key]


def test_a_second_rebuild_while_one_runs_is_refused_and_the_first_s_build_is_kept(conn, stored):
    s, _ = stored
    refused: list[str] = []

    def second() -> None:
        with psycopg.connect(pg_cluster.dsn_of(conn)) as other:
            with pytest.raises(RUNNING) as got:
                index_pg.rebuild(other, s)
            refused.append(str(got.value))

    schema, _count = index_pg.rebuild(conn, s, between=second)
    assert refused and index_pg.live(conn)[0] == schema and index_pg.check(conn, s) == []
    assert index_pg.rebuild(conn, s)[0] != schema, "the lock is let go once a rebuild ends"


# ------------------------------------------------------------------ an arrival, indexed from its own record


class _Arrival:
    """A stand-in live index holding `entries` as its runs: every statement and its values kept."""

    def __init__(self, entries: list[dict]) -> None:
        self.entries, self.sql, self.last = entries, [], ""

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def cursor(self):
        return self

    def execute(self, sql, params=()):
        self.sql.append((sql, tuple(params)))
        self.last = sql
        return self

    def fetchone(self):
        if "to_regclass" in self.last:
            return ("index_live",)
        return ("idx_1", 1) if "schema, generation" in self.last else (0,)

    def fetchall(self):
        if "SELECT run_key, entry" in self.last:
            return [(e["key"], json.dumps(e)) for e in self.entries]
        return []

    def commit(self):
        pass

    def rollback(self):
        pass

    def written(self, table: str, key: str) -> list[tuple]:
        return [
            p for q, p in self.sql if f".{table} " in q and q.lstrip().startswith(("INSERT", "UPDATE")) and key in p
        ]


def _whole_and_newest(store):
    whole = index_rows.derive(store)
    entries = [json.loads(v["entry"]) for v in whole.tables["runs"].values()]
    newest = max(entries, key=lambda e: e["order"])
    return entries, newest, [e for e in entries if e["key"] != newest["key"]]


def _no_drift(entry: dict) -> dict:
    out = {k: v for k, v in entry.items() if k != "not_current"}
    out["list"] = {k: v for k, v in entry["list"].items() if k != "drift"}
    return out


def _never_the_whole_store(monkeypatch) -> list[str]:
    """Every read of the whole store during the test, recorded: a read a caller catches is still a read."""
    from onetrace_console import run_index

    read: list[str] = []
    real_runs, real_build = Store.runs, run_index.build

    def runs(self, *args, **kwargs):
        read.append("Store.runs")
        return real_runs(self, *args, **kwargs)

    def build(*args, **kwargs):
        read.append("run_index.build")
        return real_build(*args, **kwargs)

    monkeypatch.setattr(Store, "runs", runs)
    monkeypatch.setattr(run_index, "build", build)
    return read


def test_an_arrival_is_indexed_from_its_own_record_and_the_index_never_the_whole_store(local, monkeypatch):
    _base, _root, store, _comparison, _config = local
    _entries, newest, others = _whole_and_newest(store)
    read = _never_the_whole_store(monkeypatch)
    conn = _Arrival(others)
    assert index_pg.index_arrival(conn, store, newest["key"]) is True
    assert read == [], f"an arrival read the whole store: {read}"
    [row] = [p for p in conn.written("runs", newest["key"]) if p[0] == newest["key"]]
    got = json.loads(row[-1])
    parts = got.get("not_current") or []
    assert "drift" in parts and set(parts) <= {"drift", "verdict"}, parts
    if "verdict" not in parts:
        assert _no_drift(got) == _no_drift(newest), "the row is the one a rebuild gives, but for its drift"
    else:
        assert _no_drift(got)["steps"] == _no_drift(newest)["steps"] and got["order"] == newest["order"]
        assert got["pipeline_label"] == newest["pipeline_label"]


def test_an_arrival_sorted_before_an_indexed_run_marks_that_run_s_order_not_current(local, monkeypatch):
    _base, _root, store, _comparison, _config = local
    _entries, newest, others = _whole_and_newest(store)
    tied = json.loads(json.dumps(others[0]))
    tied["run_id"] = "zzz-later-by-name"
    tied["list"]["received"] = newest["list"]["received"]
    read = _never_the_whole_store(monkeypatch)
    conn = _Arrival([tied, *others[1:]])
    assert index_pg.index_arrival(conn, store, newest["key"]) is True
    updates = [p for q, p in conn.sql if q.lstrip().startswith("UPDATE") and p[-1] == tied["key"]]
    assert len(updates) == 1, "the run the arrival moved was not marked not current"
    #: Its order, and its drift: the arrival joined its pipeline.
    assert json.loads(updates[0][0])["not_current"] == ["drift", "order"]
    [row] = [p for p in conn.written("runs", newest["key"]) if p[0] == newest["key"]]
    assert {"drift", "order"} <= set(json.loads(row[-1])["not_current"])
    assert read == [], f"an arrival read the whole store: {read}"


def test_an_arrival_joining_a_pipeline_marks_the_drift_of_its_runs_not_current_and_the_runs_page_says_so(
    tmp_path, delivery, monkeypatch
):
    """A run joining a pipeline changes the pipeline's drift report, made from all its runs' records: here the one run
    indexed becomes its baseline. The arrival, reading no other record, marks that run's drift not current, and the
    Runs page, drawn from the index with the pipeline chosen, says so rather than drawing the drift the index held."""
    from onetrace_console import runs_page

    s = Store(tmp_path / "store")
    first = accept(delivery, s).run
    before = index_rows.derive(s)
    entries = [json.loads(v["entry"]) for v in before.tables["runs"].values()]
    late = accept(delivery, s, team="late").run
    read = _never_the_whole_store(monkeypatch)
    conn = _Arrival(entries)
    assert index_pg.index_arrival(conn, s, late.key) is True
    assert read == [], f"an arrival read the whole store: {read}"
    updates = [json.loads(p[0]) for q, p in conn.sql if q.lstrip().startswith("UPDATE") and p[-1] == first.key]
    assert len(updates) == 1 and "drift" in updates[0]["not_current"], updates
    #: The rows the index now holds: the first run's as the arrival left it, and the arrival's own.
    held = before
    held.tables["runs"][(first.key,)]["entry"] = index_rows._json(updates[0])
    arrived, _moved = index_rows.arrival(s, late.key, entries)
    for table, rows in arrived.tables.items():
        held.tables[table].update(rows)
    page = runs_page.body(
        index_rows.as_run_index(held), {"page": "all", "pipeline": updates[0]["pipeline_label"]}, public=False
    )
    row = page[page.index(f'data-key="{first.key}"') :]
    row = row[: row.index("</tr>")]
    assert 'data-answer="drift" data-index="not-current">Not current in the index</td>' in row, row


def test_a_runs_page_row_from_an_entry_not_current_says_so(local):
    from onetrace_console import runs_page

    _base, _root, store, _comparison, _config = local
    rows = index_rows.derive(store)
    (key, row), *_ = rows.tables["runs"].items()
    entry = json.loads(row["entry"])
    entry["not_current"] = ["drift"]
    row["entry"] = json.dumps(entry)
    page = runs_page.body(index_rows.as_run_index(rows), {"page": "all"}, public=False)
    assert 'data-index="not-current"' in page and "The index is not current for this run (its drift)" in page


def test_an_arrival_against_postgresql_writes_its_own_rows_and_a_rebuild_makes_them_current(conn, local):
    _base, _root, store, _comparison, _config = local
    _entries, newest, _others = _whole_and_newest(store)
    schema, _ = index_pg.rebuild(conn, store)
    with conn.cursor() as cur:
        for table in ("search_terms", "teams", "steps", "runs"):
            cur.execute(f"DELETE FROM {schema}.{table} WHERE run_key = %s", (newest["key"],))
    conn.commit()
    assert index_pg.index_arrival(conn, store, newest["key"]) is True
    got = index_pg.read_rows(conn).tables["runs"][(newest["key"],)]
    entry = json.loads(got["entry"])
    #: Its drift needs its pipeline's runs' records, which an arrival indexed from its own record does not read.
    assert "drift" in entry.get("not_current", []), "the arrival's drift is not marked not current in its row"
    assert entry["pipeline_label"] == newest["pipeline_label"]
    assert entry["order"] == newest["order"] and entry["steps"] == newest["steps"]
    assert [d for d in index_pg.check(conn, store) if newest["key"][:12] in d], "check names the run not current"
    index_pg.rebuild(conn, store)
    assert index_pg.check(conn, store) == []
    assert "not_current" not in index_pg.read_rows(conn).tables["runs"][(newest["key"],)]["entry"]
