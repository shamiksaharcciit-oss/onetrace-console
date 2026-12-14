"""What the console writes while the Postgres index is rebuilt, after the rebuild has read the store and before its
swap, is in the new generation: a comparison made, a run given another team, a run arriving during the first build.
Each first shows that the write was done and that the rebuild's `between` ran, so a failure is the missing row and
nothing else; the last lines of each show the next rebuild holds it."""

from __future__ import annotations

import urllib.parse
import urllib.request

import pytest

pytest.importorskip("psycopg")

import psycopg  # noqa: E402

from onetrace_console import index_cli, index_pg, index_source  # noqa: E402
from onetrace_console.ingest import accept  # noqa: E402
from onetrace_console.store import Store  # noqa: E402
from tests import pg_cluster  # noqa: E402
from tests.http_limits import limit  # noqa: E402
from tests.test_explain_panel import pair  # noqa: E402, F401 - a fixture, requested by `local`
from tests.test_explain_setup import local  # noqa: E402, F401 - a fixture, requested by name
from tests.test_index_pg import conn, pg_server, stored  # noqa: E402, F401 - fixtures, requested by name


def _runs_page(base: str, label: str) -> str:
    with urllib.request.urlopen(f"{base}/runs?pipeline={urllib.parse.quote(label)}", timeout=limit(60)) as r:
        return r.read().decode("utf-8")


def test_a_comparison_made_during_a_rebuild_is_in_the_new_generation(conn, local, monkeypatch):  # noqa: F811
    from tests.test_audit_events import _post

    base, _root, store, comparison, _config = local
    store.withdraw_comparison(comparison.key)
    old, _ = index_pg.rebuild(conn, store)
    monkeypatch.setenv(index_cli.DSN_VARIABLE, pg_cluster.dsn_of(conn))
    seen = {}

    def made() -> None:
        #: A reader asks for it (POST /compare) once the rebuild has read the store, before its swap.
        seen["status"] = _post(f"{base}/compare?a={comparison.run_a}&b={comparison.run_b}")[0]
        with psycopg.connect(pg_cluster.dsn_of(conn)) as other:
            seen["live"] = index_pg.live(other)[0]
            seen["rows"] = list(index_pg.read_rows(other).tables["comparisons"])

    new, _ = index_pg.rebuild(conn, store, between=made)
    assert seen == {"status": 200, "live": old, "rows": [(comparison.key,)]}, "written to the live generation, the old"
    assert new != old and index_pg.live(conn)[0] == new
    assert store.get_comparison(comparison.key) is not None, "the store holds it"
    label = index_pg.run_index_doc(conn)[0]["runs"][0]["pipeline_label"]
    page = _runs_page(base, label)
    rows = list(index_pg.read_rows(conn).tables["comparisons"])
    said = index_pg.check(conn, store)
    print("new generation's comparisons:", rows, "| index check:", said)
    print(
        "Runs page: from the index:",
        'data-section="listed-from-index"' in page,
        "| pair listed:",
        comparison.key in page,
    )
    index_pg.rebuild(conn, store)
    print("after the next rebuild:", list(index_pg.read_rows(conn).tables["comparisons"]), index_pg.check(conn, store))
    print("Runs page after it: pair listed:", comparison.key in _runs_page(base, label))
    assert rows == [(comparison.key,)], "the comparison made during the rebuild is not in the new generation"
    assert said == []


def test_a_run_given_another_team_during_a_rebuild_is_moved_in_the_new_generation(
    conn,  # noqa: F811
    tmp_path,
    delivery,
    monkeypatch,
):
    from onetrace_console import team_assign

    s = Store(tmp_path / "store")
    run = accept(delivery, s, team="a").run
    index_pg.rebuild(conn, s)
    monkeypatch.setenv(index_cli.DSN_VARIABLE, pg_cluster.dsn_of(conn))
    got = []
    index_pg.rebuild(conn, s, between=lambda: got.append(team_assign.assign(s, tmp_path, run, "b")))
    assert len(got) == 1 and s.get_run(got[0].new_key).team == "b" and s.get_run(got[0].old_key) is None
    shown = {t: [r["key"] for r in index_source.read(tmp_path, t, store=s)["runs"]] for t in ("a", "b")}
    said = index_pg.check(conn, s)
    print("old key", got[0].old_key[:12], "new key", got[0].new_key[:12], "shown", shown, "| index check:", said)
    index_pg.rebuild(conn, s)
    print("after the next rebuild:", [r["key"] for r in index_source.read(tmp_path, "b", store=s)["runs"]])
    assert shown["a"] == [], "the old team is shown no run it no longer has"
    assert shown["b"] == [got[0].new_key], "the run moved during the rebuild is listed for no team"
    assert said == []


def test_a_run_arriving_during_the_first_build_is_in_it(conn, stored, delivery, monkeypatch):  # noqa: F811
    s, first = stored
    monkeypatch.setenv(index_cli.DSN_VARIABLE, pg_cluster.dsn_of(conn))
    late = []

    def arrive() -> None:
        run = accept(delivery, s, team="late").run
        index_source.arrived(s, run.key)
        late.append(run.key)

    assert index_pg.live(conn) is None, "no index is built yet"
    index_pg.rebuild(conn, s, between=arrive)
    assert len(late) == 1 and s.get_run(late[0]) is not None
    shown = {r["key"] for r in index_source.read(s.root, store=s)["runs"]}
    said = index_pg.check(conn, s)
    print("first", first.key[:12], "late", late[0][:12], "shown", shown, "| index check:", said)
    index_pg.rebuild(conn, s)
    print("after the next rebuild:", {r["key"] for r in index_source.read(s.root, store=s)["runs"]})
    assert shown == {first.key, late[0]}, "the run that arrived during the first build is not listed"
    assert said == []
