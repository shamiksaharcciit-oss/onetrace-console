"""A comparison's main page leads as the Compare runs screen does: the Comparisons eyebrow, "Compare runs" and its sub
line, a crumb back to Comparisons and to the pair's pipeline, and the two runs as boxes A and B with Swap between them.

The page's tab title stays the pair ("Investigate · A → B"), and its other tabs (Proof, Authorization, the text diff)
keep that heading. What the records establish and the configuration stay as drawn, under the boxes.
"""

from __future__ import annotations

import re
from html import unescape

import pytest

from onetrace_console.compare_view import COMPARE_LEAD, COMPARE_TITLE, CRUMB_ROOT


@pytest.fixture(scope="module")
def demo(shared_demo):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    return Store(folder / "store" / "store"), folder / "store" / "pages"


def _text(fragment: str) -> str:
    return unescape(re.sub(r"<[^>]+>", "", fragment))


def test_the_main_page_leads_with_compare_runs_its_sub_line_and_its_eyebrow(demo, examined):
    store, pages = demo
    seen = 0
    for c in store.comparisons():
        html = (pages / "diff" / f"{c.key}.html").read_text(encoding="utf-8")
        head = html.split('<div class="compare-head"')[0]
        assert re.search(r'<p class="eyebrow" data-eyebrow="comparisons">Comparisons</p>\s*<h1>', head), c.key
        assert f"<h1>{COMPARE_TITLE}</h1>" in head, c.key
        assert f'<p class="sub" data-section="compare-lead">{COMPARE_LEAD}</p>' in head, c.key
        seen += 1
    examined(seen, "comparisons' main pages")
    assert seen == len(store.comparisons())
    assert COMPARE_TITLE == "Compare runs"
    assert COMPARE_LEAD == "Find the change. Then check whether the outcome changed."


def test_the_two_runs_are_boxes_a_and_b_with_swap_between_them(demo, examined):
    from onetrace_console.words import shown_name

    store, pages = demo
    seen = 0
    for c in store.comparisons():
        a, b = store.get_run(c.run_a), store.get_run(c.run_b)
        if 'data-section="runs-ab"' in (pages / "diff" / f"{c.key}.html").read_text(encoding="utf-8"):
            continue  # a graph-shaped pair names its runs in its own A/B line, on both tabs as before
        for href in (f"{c.key}.html", f"{c.key}-proof.html"):
            html = (pages / "diff" / href).read_text(encoding="utf-8")
            pair = re.search(r'<div class="run-pair" data-section="run-pair">(.*?)</div>', html, re.S)
            assert pair, href
            boxes = re.findall(r'<p class="run-box" data-side="([ab])">(.*?)</p>', pair.group(1), re.S)
            assert [s for s, _ in boxes] == ["a", "b"], href
            assert _text(boxes[0][1]).startswith("A") and shown_name(a.run_id) in _text(boxes[0][1]), href
            assert _text(boxes[1][1]).startswith("B") and shown_name(b.run_id) in _text(boxes[1][1]), href
            between = pair.group(1).split('data-side="a"')[1].split('data-side="b"')[0]
            assert "Swap runs" in between, href
            assert "Comparing" not in _text(pair.group(1)), href
            seen += 1
    examined(seen, "comparison pages' run boxes")
    assert seen > 20


def test_the_crumb_leads_back_to_comparisons_and_to_the_pair_s_pipeline(demo, examined):
    from onetrace_console.pipeline_pages import named
    from onetrace_console.verdicts import pipeline_of

    store, pages = demo
    one = other = 0
    for c in store.comparisons():
        html = (pages / "diff" / f"{c.key}.html").read_text(encoding="utf-8")
        crumbs = re.search(r'<p class="crumbs" data-section="crumbs">(.*?)</p>', html, re.S)
        assert crumbs, c.key
        assert crumbs.group(1).startswith(f'<a href="../comparisons.html">{CRUMB_ROOT}</a>'), c.key
        pa, pb = (pipeline_of(store.get_run(k), store) for k in (c.run_a, c.run_b))
        if pa is not None and pb is not None and pa.label == pb.label:
            want = f' / <a href="../pipeline-{pa.label.lower()}.html">{named(pa)}</a>'
            assert crumbs.group(1) == f'<a href="../comparisons.html">{CRUMB_ROOT}</a>{want}', c.key
            one += 1
        else:
            assert crumbs.group(1) == f'<a href="../comparisons.html">{CRUMB_ROOT}</a>', c.key
            other += 1
    examined(one + other, "comparisons' crumbs")
    assert one


def test_the_other_tabs_keep_the_pair_as_their_heading(demo, examined):
    from onetrace_console.views import investigate_title

    store, pages = demo
    seen = 0
    for c in store.comparisons():
        want = investigate_title(c, store)
        for href in (f"{c.key}.html", f"{c.key}-proof.html", f"{c.key}-authorization.html"):
            html = (pages / "diff" / href).read_text(encoding="utf-8")
            assert f"<title>{want}</title>".replace("&", "&amp;") in html or f"<title>{want}</title>" in html, href
        for href in (f"{c.key}-proof.html", f"{c.key}-authorization.html"):
            html = (pages / "diff" / href).read_text(encoding="utf-8")
            assert "<h1>" in html and f"<h1>{COMPARE_TITLE}</h1>" not in html, href
            seen += 1
    examined(seen, "comparisons' other tabs")
    assert seen
