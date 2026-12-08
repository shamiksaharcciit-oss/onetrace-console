"""Each step's mark on the step path carries its state's icon, and a line joins the marks, coloured by each state.

1. On a run's page ("Follow the execution"), each step's round mark holds an icon for its state, as the mockups draw
   it: a page for "Noise only", a tick for "Same", a bolt for "First difference" and "Differs", a no-entry sign for
   "Stopped by policy", an empty ring for "Did not run", a question mark for "Couldn't check". The words beside the
   mark stay; the icon is drawn for the eye only (aria-hidden).
2. A line joins each mark to the next, coloured by the state of the step it leaves: green from a step that is the
   baseline's (or differs in noise alone), amber from a step that differs, grey from one that refused or didn't run.
   On a phone the line runs down the page, coloured the same way.
3. The execution graph's boxes (on the run's sealed page, and under its full record) carry the same icon beside their
   state, from the same drawing.
"""

from __future__ import annotations

import json
import os
import re
import subprocess

import pytest

MISREAD = "pzz-67-invoice-agent-misread"
ONE_BOLT_LOW = "p9-48-torque-one-bolt-low"
BROWSER_PYTHON = os.environ.get("ONETRACE_BROWSER_PYTHON", "")


@pytest.fixture(scope="module")
def demo(shared_demo):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    return folder / "store" / "pages", {r.run_id: r for r in store.runs()}


def _page(demo, run_id: str, name: str) -> str:
    pages, runs = demo
    return (pages / "runs" / runs[run_id].key / name).read_text(encoding="utf-8")


def _strip(page: str) -> str:
    from onetrace_console.sealed import _element

    m = re.search(r'<section class="run-strip" data-section="run-strip"', page)
    assert m, "no strip"
    return page[m.start() : _element(page, m.start(), "section")]


def test_each_step_s_mark_carries_its_state_s_icon(demo, examined):
    from onetrace_console.viewer.graph import ICONS

    strip = _strip(_page(demo, MISREAD, "compared.html"))
    marks = re.findall(
        r'<li data-step-state="([a-z-]+)">(?:<a [^>]*>)?(?:<span class="first-tag">[^<]*</span>)?<span class="step-dot" data-icon="([a-z-]+)">'
        r"(<svg [^>]*>.*?</svg>)</span>",
        strip,
    )
    examined(len(marks), "steps of pzz-67")
    assert [(state, icon) for state, icon, _svg in marks] == [
        ("noise-only", "page"),
        ("same", "tick"),
        ("first", "bolt"),
        ("refused", "no-entry"),
        ("not-run", "empty"),
    ]
    for _state, icon, svg in marks:
        assert 'aria-hidden="true"' in svg and 'focusable="false"' in svg, svg
        assert ICONS[icon] in svg, icon
    #: The words stay beside each mark.
    assert re.findall(r'<span class="pill [a-z]+" data-chip="[^"]+"[^>]*>([^<]*)</span>', strip) == [
        "Noise only",
        "Same",
        "First difference",
        "Stopped by policy",
        "Did not run",
    ]


def test_every_state_has_its_icon_and_the_graph_s_words_take_the_same(examined):
    from onetrace_console import run_strip
    from onetrace_console.viewer.graph import ICONS, STATE_ICONS

    examined(len(run_strip.STATES), "states")
    for state, (words, _tone) in run_strip.STATES.items():
        assert run_strip.ICON_OF[state] in ICONS, state
        if words in STATE_ICONS:
            assert STATE_ICONS[words] == run_strip.ICON_OF[state], words
    assert STATE_ICONS["Differs"] == STATE_ICONS["First difference"] == "bolt"
    assert STATE_ICONS["Stopped by policy"] == "no-entry"
    assert STATE_ICONS["Same again"] == STATE_ICONS["Same"] == "tick"
    assert STATE_ICONS["Couldn't check"] == "question"


def test_a_line_joins_the_marks_coloured_by_each_step_s_state(examined):
    from onetrace_console.frame import stylesheet
    from onetrace_console.run_strip import CSS

    examined(1, "stylesheet")
    assert CSS in stylesheet().decode("utf-8")
    #: One row of steps at desktop widths, so the line from a row's last step never points past it.
    assert ".cp ol.run-steps{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(0,1fr)" in CSS
    assert re.search(r"\.cp ol\.run-steps>li:not\(:last-child\)::after\{[^}]*background:var\(--line\)", CSS)
    assert (
        ".cp ol.run-steps>li:is([data-step-state=same],[data-step-state=reconverged],"
        "[data-step-state=noise-only])::after{background:var(--ok-ink)}" in CSS
    )
    assert (
        ".cp ol.run-steps>li:is([data-step-state=first],[data-step-state=changed])::after{background:var(--cc-ink)}"
        in CSS
    )


def test_the_graph_s_boxes_carry_the_same_icons(demo, examined):
    from onetrace_console.viewer.graph import ICONS, STATE_ICONS

    pages = {
        "pzz-67 compared.html": _page(demo, MISREAD, "compared.html"),
        "p9-48 case.html": _page(demo, ONE_BOLT_LOW, "case.html"),
    }
    examined(len(pages), "pages with the execution graph")
    for name, page in pages.items():
        m = re.search(r'<svg class="graph".*?</svg>', page, re.S)
        assert m, name
        drawn = 0
        for box in re.split(r'(?=<rect class="node")', m.group(0))[1:]:
            chip = re.search(r'<text class="chip"[^>]*>([^<]*)</text>', box)
            icon = re.search(r'<g class="state-icon" data-icon="([a-z-]+)"[^>]*>(.*?)</g>', box, re.S)
            words = chip.group(1).replace("&#x27;", "'") if chip else ""
            if words not in STATE_ICONS:
                assert icon is None, (name, box[:200])
                continue
            assert icon, (name, words)
            assert icon.group(1) == STATE_ICONS[words] and icon.group(2) == ICONS[icon.group(1)], (name, words)
            drawn += 1
        assert drawn, name
    graph48 = re.search(r'<svg class="graph".*?</svg>', pages["p9-48 case.html"], re.S).group(0)
    assert re.search(
        r'First difference</text>(?:(?!<rect class="node").)*<g class="state-icon" data-icon="bolt"', graph48, re.S
    )


SCRIPT = r"""
import json, sys
from playwright.sync_api import sync_playwright
out = []
with sync_playwright() as p:
    b = p.chromium.launch()
    for path, width in json.loads(sys.argv[1]):
        page = b.new_page(viewport={"width": width, "height": 900})
        page.set_content(open(path, encoding="utf-8").read())
        out.append([width, page.evaluate('''() => {
          const items = [...document.querySelectorAll("ol.run-steps>li")];
          const box = e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; };
          const lines = items.map(li => {
            const s = getComputedStyle(li, "::after");
            return {shown: s.content !== "none" && s.display !== "none", colour: s.backgroundColor,
                    left: parseFloat(s.left), top: parseFloat(s.top), width: parseFloat(s.width),
                    height: parseFloat(s.height)};
          });
          const colour = v => { const d = document.createElement("i"); d.style.color = `var(${v})`;
            document.querySelector("ol.run-steps").append(d); const c = getComputedStyle(d).color; d.remove();
            return c; };
          return {dots: items.map(li => box(li.querySelector(".step-dot"))), items: items.map(box), lines,
                  ok: colour("--ok-ink"), cc: colour("--cc-ink"), line: colour("--line"),
                  doc: document.documentElement.scrollWidth, win: document.documentElement.clientWidth} }''')])
        page.close()
    b.close()
print(json.dumps(out))
"""


@pytest.mark.browser
@pytest.mark.skipif(
    not BROWSER_PYTHON, reason="ONETRACE_BROWSER_PYTHON names no Python with Playwright's Chromium (the gate sets it)"
)
def test_the_line_runs_from_each_mark_to_the_next_in_its_state_s_colour(demo, tmp_path, examined):
    from onetrace_console import frame

    css = frame.stylesheet().decode("utf-8")
    page = _page(demo, MISREAD, "compared.html")
    f = tmp_path / "page.html"
    f.write_text(page.replace('<link rel="stylesheet" href="/static/console.css">', f"<style>{css}</style>"))
    script = tmp_path / "line.py"
    script.write_text(SCRIPT, encoding="utf-8")
    done = subprocess.run(
        [BROWSER_PYTHON, str(script), json.dumps([(str(f), 1440), (str(f), 390)])],
        capture_output=True,
        text=True,
        timeout=600,
    )
    assert done.returncode == 0, done.stderr[-3000:]
    got = json.loads(done.stdout)
    examined(len(got), "widths")
    #: The line leaving noise-only, same, first and refused; none from the last step.
    want = ["ok", "ok", "cc", "line"]
    for width, r in got:
        assert r["doc"] <= r["win"], (width, r["doc"])
        assert not r["lines"][-1]["shown"], (width, "a line from the last step")
        for i, key in enumerate(want):
            line, (x0, y0, _x1, _y1) = r["lines"][i], r["items"][i]
            here, nxt = r["dots"][i], r["dots"][i + 1]
            assert line["shown"], (width, i)
            assert line["colour"] == r[key], (width, i, line["colour"], key, r[key])
            if width == 1440:
                #: Across, from this mark's right edge to the next mark's left edge, through their middles.
                assert abs(x0 + line["left"] - here[2]) <= 2, (i, line, here)
                assert abs(x0 + line["left"] + line["width"] - nxt[0]) <= 2, (i, line, nxt)
                assert abs(y0 + line["top"] + line["height"] / 2 - (here[1] + here[3]) / 2) <= 2, (i, line, here)
            else:
                #: Down, from under this mark, through its middle.
                assert abs(x0 + line["left"] + line["width"] / 2 - (here[0] + here[2]) / 2) <= 2, (i, line, here)
                assert y0 + line["top"] >= here[3] - 1, (i, line, here)
