"""The top bar on a run's sealed pages, as on every served page (`frame.fill_sealed`): the record's pills, Copy link,
the keys' button and Jump to, filled before the seal so the fingerprint covers them.

1. Each run's answer, case and proof page carries the bar: its record's pills (`record_pills`) first, then the
   controls (`jump_to.controls`), and the keys' sheet. A local console's settings button is not in it: what it says
   is read as the page is served, and a sealed page is not drawn again.
2. Its pills are the run's own: "Contradicts its record" on p7-41, "Records agree" on p9-46.
3. A static export has no console to answer Jump to, Copy link or the keys' page, and a file has no top bar: its
   sealed pages lose the bar, its pills with it, and the sheet, as its other pages are drawn (`export_static`).
4. On a run page, the breadcrumb sits in the bar from 1100 px, as on a served page.
"""

from __future__ import annotations

import re

import pytest

P9_46 = "p9-46-torque-baseline"
P7_41 = "p7-41-cold-chain-decision-tampered"
VIEWS = ("answer.html", "case.html", "proof.html")


def _top(page: str) -> str:
    m = re.search(r'<div class="top" data-frame="top">', page)
    assert m, "no top bar"
    from onetrace_console.sealed import _element

    return page[m.start() : _element(page, m.start(), "div")]


@pytest.fixture(scope="module")
def demo(shared_demo):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    pages = {}
    for run_id in (P9_46, P7_41):
        run = next(r for r in store.runs() if r.run_id == run_id)
        for view in VIEWS:
            pages[(run_id, view)] = (folder / "store" / "pages" / "runs" / run.key / view).read_text(encoding="utf-8")
    return pages


def test_each_sealed_run_page_carries_the_bar_pills_first(demo, examined):
    from onetrace_console import jump_to

    examined(len(demo), "sealed run pages")
    for (run_id, view), page in demo.items():
        top = _top(page)
        assert top.index('data-frame="pills"') < top.index('data-frame="keys"'), (run_id, view)
        assert "data-copy-view" in top and "data-jump-to" in top and 'popovertarget="frame-keys"' in top
        assert page.count('id="frame-keys"') == 1 and jump_to.SCRIPT in page
        assert 'data-frame="settings"' not in top and "settings-menu" not in top, (run_id, view)
        assert re.search(r"<!--fingerprint-->[0-9a-f]{64}<!--/fingerprint-->", page)


def test_the_pills_are_the_run_s_own(demo, examined):
    from onetrace_console import records

    examined(len(demo), "sealed run pages")
    for (run_id, view), page in demo.items():
        pills = re.findall(r'<span class="pill [a-z]+" data-pill="record"[^>]*>([^<]+)</span>', _top(page))
        want = records.LABEL[records.NO] if run_id == P7_41 else records.LABEL[records.YES]
        assert pills == [want], (run_id, view, pills)


def test_an_export_s_sealed_pages_have_no_top_bar(tmp_path, examined):
    from onetrace_console.export_static import export
    from tests.test_bisect_page import SAME, _series

    _store, runs = _series(tmp_path / "made", [SAME, SAME], arrival=[1, 2])
    out = tmp_path / "export"
    export(tmp_path / "made", [r.key for r in runs.values()], out)
    sealed = [p for v in VIEWS for p in out.rglob(v)]
    examined(len(sealed), "exported sealed pages")
    assert sealed
    for p in sealed:
        page = p.read_text(encoding="utf-8")
        assert 'data-frame="top"' not in page and 'data-frame="pills"' not in page, p.name
        assert 'data-frame="keys"' not in page and "data-jump-to" not in page and 'id="frame-keys"' not in page
        assert "data-copy-view" not in page, p.name


def test_the_run_page_breadcrumb_sits_in_the_bar(examined):
    from onetrace_console.frame import TOP_BAR_CSS

    examined(1, "stylesheet")
    assert (
        ".shell:has(nav.frame [data-frame=top])>main.page [data-section=run-head]>p.crumbs{position:relative;z-index:1;"
        in TOP_BAR_CSS
    )
