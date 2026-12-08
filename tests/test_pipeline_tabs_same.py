"""Every page of a pipeline shows the same tabs (screen 25, Noise fields).

A pipeline's Runs, Memory, Drift and First to leave pages are drawn with the run index, and its Noise fields page is
drawn when asked, by the running console. The tabs read the index to know whether the pipeline has a Memory tab; the
Noise fields page was drawn outside a drawing, read no index, and so left the Memory tab out ("Runs, Drift, First to
leave the reference, Noise fields") on every pipeline whose other pages show it. Now each pipeline's five pages name
the same tabs, in the same order, the Memory tab among them where its runs read or wrote a store.
"""

from __future__ import annotations

import re
import urllib.error
import urllib.request

import pytest

from tests.conftest import demo_copy
from tests.http_limits import limit

TAB = re.compile(r'data-pipeline-tab="([^"]+)"')


def _tabs(page: str) -> list[str]:
    nav = re.search(r'<nav class="pipeline-tabs".*?</nav>', page, re.S)
    return TAB.findall(nav.group(0)) if nav else []


def _get(url: str) -> tuple[int, str]:
    try:
        with urllib.request.urlopen(url, timeout=limit(30)) as r:
            return r.status, r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def _drawn(pages, label: str) -> dict[str, list[str]]:
    """The tabs on each of the pipeline's pages the build draws, by the page's file name."""
    low = label.lower()
    names = [f"pipeline-{low}.html", f"pipeline-{low}-memory.html", f"drift-{low}.html", f"bisect-{low}.html"]
    return {n: _tabs((pages / n).read_text(encoding="utf-8")) for n in names if (pages / n).is_file()}


@pytest.fixture
def served_demo(server, shared_demo, monkeypatch, tmp_path):
    """The console, serving a copy of the public demo's console folder (its store and its run index)."""
    from onetrace_console.serve import Handler
    from onetrace_console.store import Store

    base, _root = server
    root = demo_copy(shared_demo, tmp_path / "demo") / "store"
    monkeypatch.setattr(Handler, "store_root", root)
    monkeypatch.setattr(Handler, "store", Store(root / "store"))
    return base, root


def test_p12_s_five_pages_show_the_same_tabs_memory_among_them(served_demo, examined):
    base, root = served_demo
    drawn = _drawn(root / "pages", "P12")
    status, noise = _get(f"{base}/pipelines/p12/noise")
    assert status == 200, noise[:300]
    every = {**drawn, "pipelines/p12/noise (served)": _tabs(noise)}
    examined(len(every), "P12's pages, each with its tabs")
    assert len(every) == 5, sorted(every)
    want = ["Runs", "Memory", "Drift", "First to leave the reference", "Noise fields"]
    assert every == dict.fromkeys(every, want), every


def test_every_pipeline_s_noise_fields_page_shows_the_tabs_its_other_pages_show(served_demo, examined):
    from onetrace_console.overview import pipelines

    base, root = served_demo
    from onetrace_console.store import Store

    seen = 0
    for p in pipelines(Store(root / "store")):
        drawn = _drawn(root / "pages", p.label)
        if not drawn:
            continue
        status, noise = _get(f"{base}/pipelines/{p.label.lower()}/noise")
        assert status == 200, (p.label, noise[:300])
        tabs = {tuple(t) for t in drawn.values()}
        assert len(tabs) == 1, (p.label, drawn)
        assert _tabs(noise) == list(next(iter(tabs))), (p.label, _tabs(noise), drawn)
        seen += 1
    examined(seen, "pipelines, each page's tabs against its Noise fields page")
    assert seen
