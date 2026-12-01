"""A pipeline's memory lineage fits its box at 1280 px and wider, beside the Memory tab's side column.

From 1200 px the Memory tab puts its side cards in a column of their own beside the lineage (`memory_tab`). The graph
is drawn at the width its runs need, so at 1280 px P12's (620 px) was wider than the column left for it (582 px), and
its box scrolled where the layout check allows no scrolling at all. From 1280 px the graph now scales down to its
box, keeping its proportions; below that its box scrolls, as a named scroll region may. Measured in a browser
(Playwright's Chromium, named by ONETRACE_BROWSER_PYTHON; skipped elsewhere) on every memory page of the demo.
"""

from __future__ import annotations

import json
import os
import subprocess

import pytest

BROWSER_PYTHON = os.environ.get("ONETRACE_BROWSER_PYTHON", "")
WIDE = (1280, 1440, 1920)

SCRIPT = r"""
import json, sys
from playwright.sync_api import sync_playwright
out = []
with sync_playwright() as p:
    b = p.chromium.launch()
    for name, path, width, theme in json.loads(sys.argv[1]):
        page = b.new_page(viewport={"width": width, "height": 900}, color_scheme=theme)
        page.set_content(open(path, encoding="utf-8").read())
        out.append([name, width, theme, page.evaluate('''() => [...document.querySelectorAll("div.lineage-scroll")].map(box => {
          const svg = box.querySelector("svg.lineage"), r = svg.getBoundingClientRect();
          return {scroll: box.scrollWidth, client: box.clientWidth, drawn: Math.round(r.width),
                  natural: +svg.getAttribute("width"), ratio: r.height / r.width,
                  natural_ratio: +svg.getAttribute("height") / +svg.getAttribute("width")}; })''')])
        page.close()
    b.close()
print(json.dumps(out))
"""


@pytest.mark.browser
@pytest.mark.skipif(
    not BROWSER_PYTHON, reason="ONETRACE_BROWSER_PYTHON names no Python with Playwright's Chromium (the gate sets it)"
)
def test_the_lineage_fits_its_box_at_1280_and_wider(shared_demo, tmp_path, examined):
    from onetrace_console import frame

    css = frame.stylesheet().decode("utf-8")
    pages = sorted((shared_demo["folder"] / "store" / "pages").glob("pipeline-p*-memory.html"))
    assert pages, "the demo has no memory page"
    cases = []
    for n, page in enumerate(pages):
        f = tmp_path / f"{n}.html"
        html = page.read_text(encoding="utf-8")
        if "lineage-scroll" not in html:
            continue
        f.write_text(html.replace('<link rel="stylesheet" href="/static/console.css">', f"<style>{css}</style>"))
        cases += [(page.name, str(f), w, t) for w in WIDE for t in ("light", "dark")]
    assert cases, "no memory page draws a lineage"
    script = tmp_path / "fits.py"
    script.write_text(SCRIPT, encoding="utf-8")
    done = subprocess.run([BROWSER_PYTHON, str(script), json.dumps(cases)], capture_output=True, text=True, timeout=600)
    assert done.returncode == 0, done.stderr[-3000:]
    got = json.loads(done.stdout)
    #: A box drawn: the page draws one lineage per hop setting and shows one at a time (`memory_tab`), the others
    #: not displayed, with no size to measure.
    boxes = [(name, width, theme, box) for name, width, theme, found in got for box in found if box["client"] > 0]
    examined(len(boxes), "lineage boxes at each width and theme")
    assert any(box["natural"] > box["client"] for _n, w, _t, box in boxes if w == 1280), "nothing to fit at 1280"
    for name, width, theme, box in boxes:
        #: Nothing scrolls at 1280 and wider; a graph wider than its box is scaled to it, its proportions kept.
        assert box["scroll"] <= box["client"] + 1, (name, width, theme, box)
        assert box["drawn"] <= box["client"] + 1, (name, width, theme, box)
        assert abs(box["ratio"] - box["natural_ratio"]) < 0.02, (name, width, theme, box)
        if box["natural"] <= box["client"]:
            assert abs(box["drawn"] - box["natural"]) <= 1, ("a graph that fits is drawn at its own size", name, box)
