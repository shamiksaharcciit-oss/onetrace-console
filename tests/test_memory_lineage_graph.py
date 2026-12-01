"""The pipeline's Memory tab draws each store and key as a lineage graph (`memory_graph_svg`), above its table.

1. A column a run, in the order the table lists their reads and writes; each run's read a circle and its write a
   square (a dashed placeholder where it wrote nothing), each labelled with the run.
2. A write the rule flags "written by a run that didn't hold up" is red; one flagged only "after untrusted input" is
   amber (`memory_lineage.flags`).
3. Each read of a value links, by a dashed arrow, from the nearest earlier write of an equal value: an equal digest,
   said beneath as the same bytes, not a cause.
4. A legend says what each mark means.
On P12: pzz-65, pzz-66, pzz-67 and pzz-68; pzz-67 wrote nothing; pzz-65's write is red.
"""

from __future__ import annotations

import html
import re

import pytest


@pytest.fixture(scope="module")
def page(shared_demo):
    pages = shared_demo["folder"] / "store" / "pages"
    return (pages / "pipeline-p12-memory.html").read_text(encoding="utf-8")


def _figure(page: str) -> str:
    """The figure as it opens: its default view (`test_memory_hop_views`), its legend and its note."""
    m = re.search(r'<figure class="lineage" data-section="lineage-graph"[^>]*>.*?</figure>', page, re.S)
    assert m, "no lineage graph"
    fig = m.group(0)
    view = re.search(r'<div class="lineage-view" [^>]*data-default>.*?</svg></div>', fig, re.S)
    assert view, "no default view"
    return view.group(0) + fig[fig.index('<ul class="lineage-legend">') :]


def test_a_column_a_run_each_with_its_read_and_its_write(page, examined):
    fig = _figure(page)
    runs = re.findall(r'<text class="run" data-run="([^"]+)"[^>]*>([^<]*)<title>', fig)
    examined(len(runs), "columns")
    assert [html.unescape(t)[:6] for _k, t in runs] == ["pzz-65", "pzz-66", "pzz-67", "pzz-68"]
    nodes = re.findall(r'<(circle|rect) [^>]*data-node="([a-z]+)" data-run="([^"]+)"', fig)
    by_run: dict[str, set[str]] = {}
    for _shape, kind, run in nodes:
        by_run.setdefault(run, set()).add(kind)
    keys = [k for k, _t in runs]
    assert by_run[keys[2]] >= {"read", "none"}, by_run[keys[2]]
    assert by_run[keys[0]] >= {"write"}


def test_flagged_writes_are_coloured_by_their_flags(page, examined):
    fig = _figure(page)
    writes = re.findall(r'<rect class="([^"]*)" [^>]*data-node="write" data-run="([^"]+)"', fig)
    runs = dict(re.findall(r'<text class="run" data-run="([^"]+)"[^>]*>([^<]*)<title>', fig))
    examined(len(writes), "writes")
    first = next(cls for cls, run in writes if html.unescape(runs[run]).startswith("pzz-65"))
    assert "unheld" in first.split()


def test_each_read_links_from_the_nearest_earlier_equal_write(page, examined):
    from onetrace_console import memory_graph_svg as g

    fig = _figure(page)
    arrows = re.findall(r'<path class="link[^"]*" data-from="([^"]+)" data-to="([^"]+)"', fig)
    runs = dict(re.findall(r'<text class="run" data-run="([^"]+)"[^>]*>([^<]*)<title>', fig))
    examined(len(arrows), "links")
    said = [(html.unescape(runs[a])[:6], html.unescape(runs[b])[:6]) for a, b in arrows]
    assert ("pzz-65", "pzz-66") in said
    assert all(a != b for a, b in said)
    assert g.EQUAL_NOTE in html.unescape(fig)


def test_a_legend_says_what_each_mark_means(page, examined):
    from onetrace_console import memory_graph_svg as g

    fig = _figure(page)
    legend = re.findall(r'<li data-legend="([a-z]+)">([^<]*)</li>', fig)
    examined(len(legend), "legend entries")
    assert [k for k, _w in legend] == list(g.LEGEND)


def test_the_graph_scrolls_in_its_own_box_never_the_page(examined):
    """Wider than a phone, it scrolls inside its own box: the figure and its key's section may shrink below it."""
    from onetrace_console.memory_graph_svg import CSS

    examined(1, "rules")
    assert ".cp figure.lineage{margin:0 0 12px;min-width:0;max-width:100%}" in CSS
    assert ".cp section[data-memory-key]{min-width:0}" in CSS
    assert ".cp div.lineage-scroll{overflow-x:auto;max-width:100%}" in CSS
    #: No line of the stylesheet is a source comment ("#:"): a browser drops the rule it runs into.
    from onetrace_console.frame import stylesheet

    assert "\n#:" not in stylesheet().decode("utf-8")
