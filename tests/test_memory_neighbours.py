"""Each lineage view's neighbours, and each key's readers, on the pipeline's Memory tab (`memory_graph_svg`, `memory_tab`).

1. In each view, three panels for the picked run, read by the view's own rule (`memory_lineage.upstream`,
   `downstream`, within its hops, from this store and key alone): the runs that wrote an equal value earlier, each
   marked where it didn't hold up; this run, and what the record says of its read and its write; the runs that read
   an equal value later. A panel with none says so.
2. On P12 at the default view (pzz-67, 2 hops): earlier, pzz-65 (didn't hold up) and pzz-66; this run read a value
   equal to a write by a run that didn't hold up, then wrote nothing; later, none.
3. Each key's readers: the runs after its first writer that read an equal value, as chips, their count, and that the
   list is one to check, run by run: an equal digest alone is not grounds for an incident. On P12: pzz-66, pzz-67
   and pzz-68.
"""

from __future__ import annotations

import html
import re

import pytest

VIEW = re.compile(r'<div class="lineage-view" id="([^"]+)" data-pick="([^"]+)" data-hops="(\d)"( data-default)?>')


def _views(page: str) -> list[tuple[str, str, str, str, str]]:
    """(id, pick, hops, default, the whole view) for each view, nested elements included."""
    from onetrace_console.sealed import _element

    return [(*m.groups(""), page[m.start() : _element(page, m.start(), "div")]) for m in VIEW.finditer(page)]


@pytest.fixture(scope="module")
def demo(shared_demo):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    page = (folder / "store" / "pages" / "pipeline-p12-memory.html").read_text(encoding="utf-8")
    return page, {r.key: r.run_id for r in store.runs()}


def _text(part: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", part))).strip()


def _panels(view: str) -> dict[str, str]:
    return {
        k: _text(body)
        for k, body in re.findall(r'<div class="neighbour" data-neighbour="([a-z]+)">(.*?)</div>', view, re.S)
    }


def test_the_default_view_s_neighbours(demo, examined):
    from onetrace_console import memory_graph_svg as g

    page, _ids = demo
    views = _views(page)
    examined(len(views), "views")
    default = next(body for _i, _p, _h, d, body in views if d)
    panels = _panels(default)
    assert list(panels) == ["earlier", "this", "later"], panels
    assert panels["earlier"].startswith(g.EARLIER_HEAD)
    assert "pzz-65-invoice-agent-permit-other-amount · " + g.DIDNT_HOLD_UP in panels["earlier"]
    assert "pzz-66-invoice-agent-good" in panels["earlier"]
    assert panels["this"] == f"{g.THIS_HEAD} pzz-67-invoice-agent-misread {g.READ_UNHELD} · {g.WROTE_NOTHING}"
    #: Not cut by hops: pzz-68 read an equal value after pzz-67.
    assert panels["later"] == f"{g.LATER_HEAD} pzz-68-invoice-agent-fingerprint-changed", panels["later"]


def test_every_view_has_its_three_panels(demo, examined):
    page, _ids = demo
    views = _views(page)
    examined(len(views), "views")
    assert len(views) == 16
    assert all(list(_panels(body)) == ["earlier", "this", "later"] for *_r, body in views)


def test_each_key_s_readers(demo, examined):
    from onetrace_console import memory_tab as mt

    page, _ids = demo
    card = re.search(r'<section class="memory-readers" data-section="memory-readers">(.*?)</section>', page, re.S)
    assert card
    chips = re.findall(r'<li class="reader"[^>]*>(?:<[^>]+>)*([^<]+)<', card.group(1))
    examined(len(chips), "readers")
    assert [html.unescape(c)[:6] for c in chips] == ["pzz-66", "pzz-67", "pzz-68"]
    said = _text(card.group(1))
    assert said.startswith(mt.READERS_HEAD.format(run="pzz-65-invoice-agent-permit-other-amount"))
    assert mt.READERS_COUNT.format(n=3, runs="runs") in said and mt.READERS_NOTE in said
