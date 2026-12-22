"""The Memory tab offers each of its runs' memory-flags file as a download.

A pipeline's Memory tab lists each of its runs that read or wrote a store, each linked to that run's file
(`onetrace-console-memory-flags/1`), written beside the pages at `memory-flags/<run key>.json` with them: the run's
lineage at the default hops, made at the pages' own time, so the same store draws the same bytes.

The pages are the public demo's (P12 and P15 hold store state).
"""

from __future__ import annotations

import json
import re

import pytest


@pytest.fixture(scope="module")
def built(shared_demo):
    root = shared_demo["folder"] / "store"
    tabs = {p.name: p.read_text(encoding="utf-8") for p in (root / "pages").glob("pipeline-*-memory.html")}
    return root, tabs


def _linked(tab: str) -> list[str]:
    return re.findall(r'<a href="memory-flags/([0-9a-f]{64})\.json" download data-memory-flags="\1">', tab)


def test_each_memory_tab_links_one_file_for_each_of_its_runs_with_store_state(built, examined):
    root, tabs = built
    #: Every Memory tab offers a file: on a console without the download, none does.
    assert tabs and {name: bool(_linked(tab)) for name, tab in tabs.items()} == {name: True for name in tabs}
    from onetrace_console import memory_tab, run_index
    from onetrace_console.store import Store

    index = run_index.read(root)
    store = Store(root / "store")
    from onetrace_console.overview import pipelines

    wanted = {
        memory_tab.page_href(p.label): [r["key"] for r in memory_tab.runs_with_state(p, index)]
        for p in pipelines(store)
        if memory_tab.holds_state(p, index)
    }
    examined(sum(len(v) for v in wanted.values()), "runs with store state, over the Memory tabs")
    assert wanted and all(wanted.values())
    assert {name: _linked(tab) for name, tab in tabs.items()} == wanted


def test_each_linked_file_is_that_run_s_export_at_the_default_hops(built, examined):
    root, tabs = built
    keys = sorted({k for tab in tabs.values() for k in _linked(tab)})
    assert keys, "the Memory tabs link no memory-flags file"
    from onetrace_console import memory_flags, run_index
    from onetrace_console import memory_lineage as ml
    from onetrace_console.store import Store

    index = run_index.read(root)
    store = Store(root / "store")
    examined(len(keys), "linked memory-flags files")
    read = memory_flags.prepared(store)
    for key in keys:
        text = (root / "pages" / memory_flags.href(key)).read_text(encoding="utf-8")
        got = json.loads(text)
        want = memory_flags.export(store, index, key, ml.DEFAULT_HOPS, made_at=got["made_at"], read=read)
        assert got == want, key
        assert text == memory_flags.text(want), key
        assert got["format"] == memory_flags.FORMAT and got["hops"] == ml.DEFAULT_HOPS
