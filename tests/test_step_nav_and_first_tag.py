"""The step panel's ‹ › buttons, and the "First diff" tag over the step path's first difference.

1. Each step's panel on a run's page has, at the right of its head, a ‹ link to the previous step's panel and a › link
   to the next one's (the panels' own anchors, no script), each named for a screen reader by the step it opens; the
   first panel's ‹ and the last one's › are drawn but lead nowhere.
2. On the step path, the step where the first difference that matters is carries a small "First diff" tag above its
   mark (its chip under it still says "First difference"), on a phone too.
"""

from __future__ import annotations

import html
import re

import pytest

MISREAD = "pzz-67-invoice-agent-misread"


@pytest.fixture(scope="module")
def demo(shared_demo):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    return folder / "store" / "pages", {r.run_id: r for r in store.runs()}


def _page(demo) -> str:
    pages, runs = demo
    return (pages / "runs" / runs[MISREAD].key / "compared.html").read_text(encoding="utf-8")


def test_each_panel_links_to_the_previous_and_next_step(demo, examined):
    from onetrace_console import step_panel

    page = _page(demo)
    panels = re.findall(
        r'<section class="step-panel" data-section="step-panel" id="step-panel-(\d+)"(.*?)</section>', page, re.S
    )
    examined(len(panels), "panels of pzz-67")
    assert len(panels) >= 3, [n for n, _b in panels]
    ids = [n for n, _b in panels]
    names = [
        re.search(r'data-step-panel="step">.*?<code[^>]*>([^<]*)</code>', body, re.S).group(1) for _n, body in panels
    ]
    for i, (n, body) in enumerate(panels):
        nav = re.search(r'<nav class="step-nav" aria-label="([^"]*)">(.*?)</nav>', body, re.S)
        assert nav, n
        assert html.unescape(nav.group(1)) == step_panel.STEP_NAV
        prev, nxt = re.findall(r"<(a|span) ([^>]*)>([^<]*)</(?:a|span)>", nav.group(2))
        assert prev[2] == "‹" and nxt[2] == "›", nav.group(2)
        if i == 0:
            assert prev[0] == "span" and 'aria-disabled="true"' in prev[1], prev
        else:
            assert prev[0] == "a" and f'href="#step-panel-{ids[i - 1]}"' in prev[1], prev
            assert f'aria-label="{step_panel.PREVIOUS.format(step=names[i - 1])}"' in html.unescape(prev[1]), prev
        if i == len(panels) - 1:
            assert nxt[0] == "span" and 'aria-disabled="true"' in nxt[1], nxt
        else:
            assert nxt[0] == "a" and f'href="#step-panel-{ids[i + 1]}"' in nxt[1], nxt
            assert f'aria-label="{step_panel.NEXT.format(step=names[i + 1])}"' in html.unescape(nxt[1]), nxt
        #: In the head, beside the step's name: before the panel's title.
        assert body.index('class="step-nav"') < body.index("<h2>")


def test_the_first_difference_carries_its_tag_above_its_mark(demo, examined):
    from onetrace_console import run_strip

    page = _page(demo)
    items = re.findall(r'<li data-step-state="([a-z-]+)">(.*?)</li>', page, re.S)
    examined(len(items), "steps of pzz-67")
    tagged = [state for state, body in items if 'class="first-tag"' in body]
    assert tagged == ["first"], tagged
    body = next(b for s, b in items if s == "first")
    tag = re.search(r'<span class="first-tag">([^<]*)</span>', body)
    assert tag and html.unescape(tag.group(1)) == run_strip.FIRST_TAG == "First diff"
    assert body.index('class="first-tag"') < body.index('class="step-dot"')
    assert "First difference" in body


def test_the_tag_and_the_buttons_have_their_look(examined):
    from onetrace_console.frame import stylesheet
    from onetrace_console.run_strip import CSS as STRIP
    from onetrace_console.step_panel import CSS as PANEL

    sheet = stylesheet().decode("utf-8")
    examined(1, "stylesheet")
    assert STRIP in sheet and PANEL in sheet
    assert re.search(r"\.cp ol\.run-steps \.first-tag\{[^}]*text-transform:uppercase[^}]*color:var\(--cc-ink\)", STRIP)
    assert re.search(r"\.cp section\.step-panel nav\.step-nav\{[^}]*float:right", PANEL)
    #: On a phone the tag takes the text's column, beside the mark, as the step's number, name and chip do.
    phone = re.search(r"@media \(max-width:600px\)\{(.*?)\n\}", STRIP, re.S).group(1)
    assert ".cp ol.run-steps>li :is(.first-tag,.step-n,.step-name,.pill){grid-column:2}" in phone
    assert re.search(
        r"\.cp section\.step-panel nav\.step-nav>:is\(a,span\)\{[^}]*border:1px solid var\(--line\)", PANEL
    )
