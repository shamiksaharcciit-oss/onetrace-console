"""The index's rows (`index_rows`), derived from the store by the run index's own derivation, and the differences
`index check` reports between an index's rows and the store's. No database: these are the rows as values."""

from __future__ import annotations

import copy
import hashlib
import json

from onetrace_console import index_rows, run_index
from onetrace_console.ingest import accept
from onetrace_console.store import Store


def _stored(tmp_path, delivery):
    s = Store(tmp_path / "store")
    run = accept(delivery, s).run
    return s, run


def test_each_run_s_row_names_its_record_by_sha256_and_holds_the_run_index_s_own_entry(tmp_path, delivery, examined):
    s, run = _stored(tmp_path, delivery)
    rows = index_rows.derive(s)
    (key,) = rows.tables["runs"]
    row = rows.tables["runs"][key]
    record = (tmp_path / "store" / "runs" / f"{run.key}.json").read_bytes()
    assert key == (run.key,)
    assert row["record_sha256"] == hashlib.sha256(record).hexdigest()
    (entry,) = run_index.build(s)["runs"]
    assert json.loads(row["entry"]) == json.loads(json.dumps(entry))
    steps = rows.tables["steps"]
    examined(len(steps), "step rows")
    assert [k for k in sorted(steps)] == [(run.key, i) for i in range(len(entry["steps"]))]
    assert {t for (_, t) in rows.tables["search_terms"]} == set(index_rows.TERMS)


def test_an_index_that_holds_what_the_store_gives_has_no_difference(tmp_path, delivery):
    s, _ = _stored(tmp_path, delivery)
    assert index_rows.differences(index_rows.derive(s), index_rows.derive(s)) == []


def test_a_row_removed_a_row_changed_and_a_run_missing_are_each_reported(tmp_path, delivery, examined):
    s, run = _stored(tmp_path, delivery)
    want = index_rows.derive(s)
    examined(want.count(), "rows")

    removed = copy.deepcopy(want)
    del removed.tables["steps"][(run.key, 0)]
    assert index_rows.differences(want, removed) == [f"steps run_key {run.key}, ordinal 0: a record with no row"]

    changed = copy.deepcopy(want)
    changed.tables["runs"][(run.key,)]["record_sha256"] = "0" * 64
    (said,) = index_rows.differences(want, changed)
    assert said.startswith(f"runs run_key {run.key}: record_sha256 is '{'0' * 64}' in the index, ")

    missing = index_rows.Rows()
    said = index_rows.differences(want, missing)
    assert f"runs run_key {run.key}: a record with no row" in said
    assert len(said) == want.count()

    extra = copy.deepcopy(want)
    extra.tables["runs"][("f" * 64,)] = dict(want.tables["runs"][(run.key,)])
    assert index_rows.differences(want, extra) == [f"runs run_key {'f' * 64}: a row with no record"]


def test_a_row_must_have_exactly_its_table_s_columns():
    import pytest

    with pytest.raises(ValueError):
        index_rows.Rows().add("teams", {"team": "a"})
    with pytest.raises(ValueError):
        index_rows.Rows().add("teams", {"team": "a", "run_key": "k", "other": 1})


def test_the_rows_give_back_the_run_index_and_the_runs_page_drawn_from_them_is_the_folder_console_s(
    tmp_path, delivery, examined
):
    """A page drawn from the index reads the run index the rows hold, which is the store's own, so it is the same page."""
    from onetrace_console import runs_page

    s, _ = _stored(tmp_path, delivery)
    accept(delivery, s, team="b")
    built = json.loads(json.dumps(run_index.build(s)))
    from_rows = index_rows.as_run_index(index_rows.derive(s))
    examined(len(from_rows["runs"]), "runs in the run index")
    assert from_rows == built
    with run_index.drawing(built):
        folder = runs_page.page(built, {}, public=False)
    with run_index.drawing(from_rows):
        indexed = runs_page.page(from_rows, {}, public=False)
    assert indexed == folder
