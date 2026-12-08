"""A run's memory across runs, hop by hop (`memory_graph`), on its memory page and on a step's page.

1. The run's memory page draws four views, 1 to 4 hops, the default (2) shown by CSS alone and each other view an
   anchor the control links to; the reader's choice is kept in the browser only (`HOPS_SCRIPT`, in the CSP's list,
   sending nothing anywhere).
2. P15's memory-changed run: upstream, one hop, the good run's step that wrote what it read, with an equal digest and
   the flag its write carries; nothing downstream. The good run's page names the memory-changed run downstream.
3. A step's page draws the same from that step alone, and links to its run's memory page.
4. P12's good run's upstream is the run broken on purpose, its write flagged "written by a run that didn't hold up".
"""

from __future__ import annotations

import html
import re

import pytest

A, B = "pzz-73-langgraph-claim-good", "pzz-74-langgraph-claim-memory-changed"


@pytest.fixture(scope="module")
def demo(shared_demo):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    return folder / "store" / "pages", {r.run_id: r for r in store.runs()}


def _graph(page: str) -> str:
    found = re.search(r'<section data-section="memory-graph".*?</section>', page, re.S)
    assert found, "no memory graph"
    return found.group(0)


def _view(graph: str, hops: int) -> str:
    start = graph.index(f'<div id="hops-{hops}" data-hops-view="{hops}">')
    end = graph.find('<div id="hops-', start + 1)
    return graph[start : end if end > 0 else len(graph)]


def _text(part: str) -> str:
    part = re.sub(r"(?s)<(style|script)[^>]*>.*?</\1>", " ", part)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", part)))


def _side(view: str, side: str) -> list[str]:
    block = re.search(rf'<div data-graph="{side}">(.*?)</div>', view, re.S).group(1)
    return re.findall(r'<li data-graph-run="([0-9a-f]{64})">(.*?)</li>', block, re.S)


def test_four_views_the_default_shown_by_css_and_the_choice_kept_in_the_browser(demo, examined):
    from onetrace_console import memory_graph as mg
    from onetrace_console.public import inline_scripts

    pages, runs = demo
    graph = _graph((pages / "runs" / runs[B].key / "memory.html").read_text(encoding="utf-8"))
    examined(1, "the memory run's memory page")
    assert re.findall(r'<a href="#hops-(\d)" data-hops="\d">', graph) == ["1", "2", "3", "4"]
    assert [h for h in "1234" if f'<div id="hops-{h}" data-hops-view="{h}">' in graph] == list("1234")
    assert '[data-hops-view="2"]{display:block}' in graph and "[data-hops-view]:target{display:block}" in graph
    assert mg.HOPS_SCRIPT in graph and mg.HOPS_SCRIPT in inline_scripts()
    assert "localStorage" in mg.HOPS_SCRIPT and not re.search(r"fetch|XMLHttpRequest|sendBeacon", mg.HOPS_SCRIPT)


def test_the_memory_run_s_upstream_is_the_good_run_s_write_and_nothing_downstream(demo, examined):
    from onetrace_console import chips
    from onetrace_console import memory_lineage as ml

    pages, runs = demo
    graph = _graph((pages / "runs" / runs[B].key / "memory.html").read_text(encoding="utf-8"))
    one = _view(graph, 1)
    up = _side(one, "upstream")
    examined(len(up), "upstream rows")
    assert [k for k, _ in up] == [runs[A].key], up
    flag = chips.BY_SLUG[ml.AFTER_UNKNOWN.replace(" ", "-")]  # the flag is drawn as the table's chip, in its word
    assert "an equal digest" in _text(up[0][1]) and flag.word in _text(up[0][1])
    assert f'data-chip="{flag.slug}"' in up[0][1]
    assert re.search(rf'href="\.\./{runs[A].key}/stage-\d+\.html"', up[0][1])
    assert "No recorded run, as far as this reaches." in _text(
        re.search(r'<div data-graph="downstream">.*?</div>', one, re.S).group(0)
    )
    good = _graph((pages / "runs" / runs[A].key / "memory.html").read_text(encoding="utf-8"))
    assert runs[B].key in [k for k, _ in _side(_view(good, 1), "downstream")]


def test_a_step_page_draws_from_that_step_and_links_its_run_s_memory(demo, examined):
    from onetrace_console import store_state

    pages, runs = demo
    folder = pages / "runs" / runs[B].key
    with_graph = [
        p for p in sorted(folder.glob("stage-*.html")) if 'data-section="memory-graph"' in p.read_text(encoding="utf-8")
    ]
    examined(len(with_graph), "the memory run's step pages with a graph")
    assert with_graph
    recall = next(
        p
        for p in with_graph
        if "langgraph.node#recall" in p.read_text(encoding="utf-8") or "recall" in p.read_text(encoding="utf-8")
    )
    page = recall.read_text(encoding="utf-8")
    assert [k for k, _ in _side(_view(_graph(page), 1), "upstream")] == [runs[A].key]
    assert f'<p data-hops-link><a href="memory.html">{html.escape(store_state.HOPS_LINK)}</a></p>' in page


def test_p12_s_good_run_reads_what_the_run_broken_on_purpose_wrote_and_it_is_flagged(demo, examined):
    from onetrace_console import memory_lineage as ml

    pages, runs = demo
    page = (pages / "runs" / runs["pzz-66-invoice-agent-good"].key / "memory.html").read_text(encoding="utf-8")
    up = _side(_view(_graph(page), 1), "upstream")
    examined(len(up), "upstream rows")
    bad = [row for k, row in up if k == runs["pzz-65-invoice-agent-permit-other-amount"].key]
    #: The flag a chip, its whole words its title (tests/test_memory_page_chips.py).
    assert bad and f'title="{html.escape(ml.WRITTEN_BY_UNHELD, quote=True)}"' in bad[0], up
