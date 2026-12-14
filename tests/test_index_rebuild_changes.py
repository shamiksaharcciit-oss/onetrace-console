"""1.1's known issue: with a PostgreSQL index, changes made while `index rebuild` ran could be missing afterwards: a
comparison, a run moved to another team, and a run arriving while the index was built for the first time. A rebuild
read the store once, built the new generation, and at its swap brought over only the runs that had arrived into the old
generation. Every change the console indexes is now kept in a journal beside the generations, written in the change's
own transaction even where no index is built yet, and the swap replays every change since the rebuild began.
"""

from __future__ import annotations

import pytest

pytest.importorskip("psycopg")

import psycopg  # noqa: E402

from onetrace_console import index_pg  # noqa: E402
from onetrace_console.ingest import accept  # noqa: E402
from onetrace_console.store import Store  # noqa: E402
from tests.test_explain_panel import pair  # noqa: E402, F401 - a fixture, requested by `local`
from tests.test_explain_setup import local  # noqa: E402, F401 - a fixture, requested by name
from tests.test_index_pg import _with_password, conn, pg_server  # noqa: E402, F401 - fixtures, requested by name


def test_a_comparison_made_during_a_rebuild_is_in_the_new_generation(conn, local, examined):
    _base, _root, store, comparison, _config = local
    store.withdraw_comparison(comparison.key)
    index_pg.rebuild(conn, store)

    def compared():
        #: Made and indexed into the live generation after the rebuild read the store.
        store.put_comparison(comparison)
        with psycopg.connect(_with_password(conn)) as other:
            assert index_pg.index_comparison(other, store, comparison.key) is True

    index_pg.rebuild(conn, store, between=compared)
    examined(1, "rebuild")
    assert list(index_pg.read_rows(conn).tables["comparisons"]) == [(comparison.key,)]
    assert index_pg.check(conn, store) == []


def test_a_run_moved_during_a_rebuild_is_moved_in_the_new_generation(conn, tmp_path, delivery, monkeypatch, examined):
    from onetrace_console import index_cli, team_assign

    s = Store(tmp_path / "store")
    run = accept(delivery, s, team="a").run
    index_pg.rebuild(conn, s)
    monkeypatch.setenv(index_cli.DSN_VARIABLE, _with_password(conn))
    got = []

    def moved():
        got.append(team_assign.assign(s, tmp_path, run, "b"))

    index_pg.rebuild(conn, s, between=moved)
    examined(1, "rebuild")
    keys = [k for (k,) in index_pg.read_rows(conn).tables["runs"]]
    assert got[0].new_key in keys and got[0].old_key not in keys, keys
    assert index_pg.check(conn, s) == []


def test_a_run_arriving_during_the_first_build_is_indexed(conn, tmp_path, delivery, examined):
    s = Store(tmp_path / "store")
    accept(delivery, s, team="a")
    late = []

    def arrive():
        run = accept(delivery, s, team="late").run
        late.append(run.key)
        with psycopg.connect(_with_password(conn)) as other:
            #: No index is built yet: nothing to index into, and the arrival is kept for the build to take.
            assert index_pg.index_arrival(other, s, run.key) is False

    schema, _ = index_pg.rebuild(conn, s, between=arrive)
    examined(1, "first build")
    assert schema == "idx_1"
    assert (late[0],) in index_pg.read_rows(conn).tables["runs"]
    assert index_pg.check(conn, s) == []
