"""The lineage graph's hop setting and run chips, on the pipeline's Memory tab (`memory_graph_svg`), the hop control
screen: a view for each run picked and each hop setting, the runs within reach drawn full and the rest faded.

1. A view for each run and each setting, 1 to 4 (`memory_lineage.HOPS`), each under its own anchor; the default view
   (the picked run the page leads with, at `DEFAULT_HOPS`) shows, any other when its anchor is followed. No script.
2. Each view's hop setting and run chips link to the views they name; the view's own run and setting are marked
   current.
3. Within reach is by the lineage's edges (`memory_lineage.reach`): a read follows the nearest earlier write of an equal
   value, by the step receipts' recorded times, and one hop is one such write-then-read, either way. On P12, from pzz-67
   (the default, the latest run that didn't hold up and read the value): its read follows pzz-66's write, so pzz-66 is
   one hop; pzz-66's read follows pzz-65's write, and pzz-68's read follows pzz-66's write, so pzz-65 and pzz-68 are two
   hops (the mockup's hop control screen: at 1 hop "Faded: pzz-65, pzz-68").
4. Beneath, the view says which runs it shows and which it fades, by name.
"""

from __future__ import annotations

import html
import re

import pytest

PZZ = {
    "65": "pzz-65-invoice-agent-permit-other-amount",
    "66": "pzz-66-invoice-agent-good",
    "67": "pzz-67-invoice-agent-misread",
    "68": "pzz-68-invoice-agent-",
}
VIEW = re.compile(
    r'<div class="lineage-view" id="([^"]+)" data-pick="([^"]+)" data-hops="(\d)"( data-default)?>(.*?)'
    r'<p class="lineage-note" data-lineage-note>(.*?)</p><div class="neighbours"',
    re.S,
)


@pytest.fixture(scope="module")
def demo(shared_demo):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    page = (folder / "store" / "pages" / "pipeline-p12-memory.html").read_text(encoding="utf-8")
    keys = {r.run_id: r.key for r in store.runs()}
    return page, keys


def _key(keys: dict, n: str) -> str:
    return next(k for rid, k in keys.items() if rid.startswith(PZZ[n]))


def _text(part: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", part))).strip()


def test_a_view_a_run_and_setting_the_default_pzz_67_at_2(demo, examined):
    from onetrace_console import memory_lineage as ml

    page, keys = demo
    views = VIEW.findall(page)
    examined(len(views), "views")
    assert len(views) == 4 * len(ml.HOPS)
    assert len({v[0] for v in views}) == len(views)
    assert [(pick, h) for _id, pick, h, d, _b, _n in views if d] == [(_key(keys, "67"), str(ml.DEFAULT_HOPS))]
    assert views[0][3], "the default view comes first"


def test_no_script_shows_the_picked_view(examined):
    from onetrace_console.memory_graph_svg import CSS

    examined(1, "rules")
    assert ".cp .lineage-views>div.lineage-view:not([data-default]):not(:target){display:none}" in CSS
    assert (
        ".cp .lineage-views:has(>div.lineage-view:target)>div.lineage-view[data-default]:not(:target){display:none}"
        in CSS
    )


def test_each_view_s_setting_and_chips_link_to_the_views_they_name(demo, examined):
    from onetrace_console import memory_lineage as ml

    page, _keys = demo
    views = VIEW.findall(page)
    by = {(pick, h): vid for vid, pick, h, _d, _b, _n in views}
    checked = 0
    for _vid, pick, h, _d, body, _n in views:
        hops = re.findall(r'<a href="#([^"]+)" data-hops-pick="(\d)"( aria-current="true")?>', body)
        assert [g for _t, g, _c in hops] == [str(g) for g in ml.HOPS]
        assert all(t == by[(pick, g)] for t, g, _c in hops)
        assert [g for _t, g, c in hops if c] == [h]
        chips = re.findall(r'<li><a href="#([^"]+)" title="[^"]*" data-run="([^"]+)"( aria-current="true")?>', body)
        assert len(chips) == 4
        assert all(t == by[(run, h)] for t, run, _c in chips)
        assert [run for _t, run, c in chips if c] == [pick]
        checked += 1
    examined(checked, "views' controls")


def test_from_pzz_67_at_1_hop_pzz_65_and_pzz_68_are_faded_and_at_2_every_run_is_in_reach(demo, examined):
    """By the lineage's edges, not by every equal digest."""
    from onetrace_console import memory_graph_svg as g

    page, keys = demo
    k65, k67, k68 = _key(keys, "65"), _key(keys, "67"), _key(keys, "68")
    seen = 0
    for _vid, pick, h, _d, body, note in VIEW.findall(page):
        if pick != k67:
            continue
        far = set(re.findall(r'<g class="col far" data-col="([^"]+)"', body))
        said = _text(note)
        assert said.startswith(f"Showing runs within {h} hop"), said
        if h == "1":
            assert far == {k65, k68}, far
            assert "Faded: " + PZZ["65"] in said and PZZ["68"] in said, said
        else:
            assert far == set(), (h, far)
            assert said.endswith(g.ALL_IN_REACH), said
        seen += 1
    examined(seen, "pzz-67's views")
    assert seen == 4


def _panel(body_after: str, which: str) -> str:
    m = re.search(rf'<div class="neighbour" data-neighbour="{which}">(.*?)</div>', body_after, re.S)
    assert m, which
    return _text(m.group(1))


def test_the_earlier_and_later_panels_are_not_cut_by_hops(demo, examined):
    """The lines "Wrote an equal value earlier" and "Read an equal value later" list every run that did so,
    at every hop setting, as the mockup's hop control screen lists pzz-68 at 1 and 2 hops; only the graph fades by
    hops. From pzz-67, which wrote nothing: earlier pzz-65 (didn't hold up) and pzz-66; later pzz-68."""
    page, keys = demo
    k67 = _key(keys, "67")
    #: Each view runs to the next view's start (or the views' end): its panels are its last part.
    parts = page.split('<div class="lineage-view" ')[1:]
    views = [
        (re.search(r'data-pick="([^"]+)"', p).group(1), re.search(r'data-hops="(\d)"', p).group(1), p) for p in parts
    ]
    seen = 0
    for pick, h, body in views:
        if pick != k67:
            continue
        earlier, later = _panel(body, "earlier"), _panel(body, "later")
        assert PZZ["65"] in earlier and PZZ["66"] in earlier, (h, earlier)
        assert PZZ["68"] in later and "None within" not in later, (h, later)
        seen += 1
    examined(seen, "pzz-67's panels")
    assert seen == 4


def test_reach_follows_the_nearest_earlier_equal_write_each_way(examined):
    """A unit case: four runs writing and reading one value in turn, a, b, c, d; c reads after b wrote and writes
    nothing; d reads after c. Each read follows the nearest earlier write: b's read a's, c's read b's, d's read b's."""
    from onetrace_console import memory_lineage as ml

    def e(t, digest="sha256:v"):
        return {"store": "s", "key": "k", "digest": digest, "recorded": f"2026-12-01T00:00:0{t}+00:00"}

    def run(key, reads=(), writes=()):
        return {"key": key, "steps": [{"index": 1, "state_reads": list(reads), "state_writes": list(writes)}]}

    index = {"runs": [run("a", writes=[e(1)]), run("b", [e(2)], [e(3)]), run("c", [e(4)]), run("d", [e(5)])]}
    examined(4, "runs")
    assert ml.reach(index, "c", 1) == {"b": 1}
    assert ml.reach(index, "c", 2) == {"b": 1, "a": 2, "d": 2}
    assert ml.reach(index, "a", 1) == {"b": 1}
    assert ml.reach(index, "a", 2) == {"b": 1, "c": 2, "d": 2}


def test_from_pzz_66_every_run_is_within_reach(demo, examined):
    from onetrace_console import memory_graph_svg as g

    page, keys = demo
    k66 = _key(keys, "66")
    seen = 0
    for _vid, pick, _h, _d, body, note in VIEW.findall(page):
        if pick != k66:
            continue
        assert 'class="col far"' not in body
        assert _text(note).endswith(g.ALL_IN_REACH)
        seen += 1
    examined(seen, "pzz-66's views")
    assert seen == 4
