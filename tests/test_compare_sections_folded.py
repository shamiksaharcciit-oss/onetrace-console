"""A comparison page's sections that "What changed" shows sit in its tabs: diff's own part (its plain verdict, the
graph, a graph-shaped pair's table, the set it localized, how to repeat it) in "Step by step", the same change in
other runs in "Kind of change", and each run's tokens and cost in "Tokens and cost". Below the tabs stays only what the
"Proof" view holds (the step table, the SDK's reports as it wrote them, localize's report) and the page's foot.
Nothing a section says is lost: each is on the page once. A pair whose records don't agree, or couldn't be checked,
has its tabs on "Proof", so its other parts stay as they were. A link to a step in a closed tab opens that tab."""

from __future__ import annotations

import re

import pytest

from tests.test_compare_view import structure

#: diff's parts that "What changed" showed below the tabs, each now in them, by its mark.
FOLDED = ("diff-envelope", "diff-repeat", "same-change")


def _tabs_part(page: str) -> str:
    start = page.index('<section class="compare-tabs"')
    return page[start : page.index("</script></section>", start)]


@pytest.fixture(scope="module")
def pages(shared_demo):
    from onetrace_console import views
    from onetrace_console.render import render_diff
    from onetrace_console.store import Store

    store = Store(shared_demo["folder"] / "store" / "store")
    out = []
    for c in store.comparisons():
        red = views.pair_said(c, store)[1] in views.RED
        for public in (False, True):
            page = render_diff(c, store, generated_at="2026-11-17T00:00:00+00:00", public=public)
            out.append((page.decode("utf-8") if isinstance(page, bytes) else page, red))
    return out


def test_below_the_tabs_only_proof_s_parts_and_the_foot_stay(pages, examined):
    from onetrace_console import views

    agree = [page for page, red in pages if not red]
    examined(len(agree), "comparison pages, local and public, whose records agree")
    for page in agree:
        _inner, items = views.parts(page, lambda tag, a: tag == "div" and "cp" in (a.get("class") or "").split())
        places = views._places_diff(items, False)
        main = next(n for n, p in enumerate(items) if views.key(p) == "compare-main")
        what = [views.key(p) for p, place in zip(items[main + 1 :], places[main + 1 :]) if place == "what"]
        #: The foot's closed line: what a graph-shaped pair's pages do not draw.
        assert what in ([], ["not-shown"]), what


def test_each_folded_section_is_in_the_tabs_once(pages, examined):
    seen = set()
    for page, red in pages:
        #: A graph-shaped pair's localize report is kept, as the SDK wrote it, in the foot's closed line.
        page = page.split('<details data-section="not-shown">')[0]
        tabs = _tabs_part(page) if not red else ""
        for mark in FOLDED:
            n = len(re.findall(rf'data-section="{mark}"', page))
            assert n <= 1, (mark, n)
            if not red:
                assert len(re.findall(rf'data-section="{mark}"', tabs)) == n, (mark, n)
                seen |= {mark} if n else set()
        if not red:
            assert page.count('data-section="graph"') == tabs.count('data-section="graph"')
            assert page.count('data-section="localized"') - len(re.findall(r'data-section="localized"', tabs)) == (
                page.count('data-section="localize-envelope"')
            ), "only localize's own set stays below, on Proof"
    examined(len(seen), "folded sections seen")
    assert seen == set(FOLDED)


def test_proof_still_holds_its_parts(pages):
    from onetrace_console import views

    for page, red in pages:
        if red:
            continue
        _what, proof = views.split(page, "diff", "a.html", "a-proof.html", "said", "yes")
        #: A graph-shaped pair's table is "What changed"'s, in its tab; a straight-line pair's is on "Proof".
        graph = 'data-section="not-shown"' in page
        assert ('data-section="stage-table"' in proof) != graph
        assert '<details data-layer="3">' in proof


def test_the_new_tabs_are_named_and_placed_after_the_others(pages):
    from onetrace_console.compare_view import TABS

    assert (TABS["steps"], TABS["usage"]) == ("Step by step", "Tokens and cost")
    for page, red in pages:
        if red:
            continue
        tabs = structure(page)["tabs"]
        others = [
            tabs.index(t) for t in ("text", "kind", "reference", "nearness", "spans", "model", "fields") if t in tabs
        ]
        assert "steps" in tabs and tabs.index("steps") > max(others), tabs


def test_a_link_to_a_step_opens_the_tab_it_is_in():
    from onetrace_console.compare_view import TABS_SCRIPT

    assert "closest('[data-tab-panel]')" in TABS_SCRIPT and "hashchange" in TABS_SCRIPT
    assert "var at=reveal(location.hash);if(at)at.scrollIntoView();else pick(tabs[0],false);" in TABS_SCRIPT
