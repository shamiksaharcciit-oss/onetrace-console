"""The PostgreSQL index and a run with a receipt labelled 0.9, stored before the console read such a run as not checked.

Start-up re-derives the stored run from its kept bytes (`checks.rederive`), and the run, its pages and the store's own
run index read it as "Not checked" at once. The PostgreSQL index is not written at start: its row keeps the state an
earlier console wrote until `onetrace-console index rebuild`, which reads it again. The release notes say to run it
once; this test holds both halves.
"""

from __future__ import annotations

import dataclasses

import pytest

pytest.importorskip("psycopg")

from onetrace_console import index_pg, records  # noqa: E402
from onetrace_console.checks import rederive  # noqa: E402
from onetrace_console.store import Store  # noqa: E402
from tests.test_format_08_notice import _stored, _with_08_members  # noqa: E402
from tests.test_index_pg import conn, pg_server  # noqa: E402, F401 - fixtures, requested by name


def test_the_index_keeps_an_earlier_state_until_index_rebuild_reads_the_run_again(tmp_path, conn, examined):  # noqa: F811
    store = Store(tmp_path / "store")
    run = _stored(store, _with_08_members(tmp_path / "run08"))
    #: As an earlier console stored and indexed it: "Records agree", under the derivation before this one.
    older = dataclasses.replace(run, derived="derivation-15", agree=records.YES, agree_why="")
    store.put_run(older)
    index_pg.rebuild(conn, store)

    def indexed() -> str:
        return index_pg.read_rows(conn).tables["runs"][(run.key,)]["records_agree"]

    assert indexed() == records.YES
    again = rederive(older, store)
    examined(1, "the 0.9 run's index row")
    assert records.state(again, store) == records.PARTLY_CHECKED
    assert indexed() == records.YES, "start-up wrote the index after all"
    index_pg.rebuild(conn, store)
    assert indexed() == records.PARTLY_CHECKED
