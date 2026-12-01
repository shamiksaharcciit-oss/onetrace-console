"""The sidebar's foot as the mockups draw it, on every page, sealed or served.

1. The mode line ("Local mode · example data", or the console's own mode) is a box of its own at the foot of the
   sidebar, its dot in the console's amber (filled with the amber ground, ringed in the amber ink): the version and the
   theme switch under it.
2. A sealed page's frame line ("Sealed …; menu and footer as they were then") sits in that foot, under the box, not
   under the menu's links: the sealed sidebar looks as the served one does, the line its only addition.
"""

from __future__ import annotations

import json
import os
import re
import subprocess

import pytest

MISREAD = "pzz-67-invoice-agent-misread"
BROWSER_PYTHON = os.environ.get("ONETRACE_BROWSER_PYTHON", "")
BOX = (
    "nav.frame footer>div:first-child{display:flex;align-items:center;margin:0 0 8px;padding:8px 10px;"
    "border:1px solid var(--nav-on-bg);border-radius:var(--r-card)}"
)
DOT = (
    'nav.frame footer>div:first-child::before{content:"";flex:none;width:7px;height:7px;margin-right:8px;'
    "border-radius:50%;background:var(--cc-bg);box-shadow:0 0 0 2px var(--cc-ink)}"
)


@pytest.fixture(scope="module")
def demo(shared_demo):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    return folder / "store" / "pages", {r.run_id: r for r in store.runs()}


def _page(demo, name: str) -> str:
    pages, runs = demo
    return (pages / "runs" / runs[MISREAD].key / name).read_text(encoding="utf-8")


def test_the_mode_line_is_a_box_with_an_amber_dot(examined):
    from onetrace_console.frame import stylesheet

    sheet = stylesheet().decode("utf-8")
    examined(1, "stylesheet")
    assert BOX in sheet
    assert DOT in sheet
    assert "background:var(--nav-ink-faint);vertical-align:middle}" not in sheet


@pytest.mark.parametrize("name", ["case.html", "proof.html", "answer.html"])
def test_a_sealed_page_s_frame_line_is_in_the_foot_under_the_box(demo, name, examined):
    page = _page(demo, name)
    foot = re.search(r"<footer><div>([^<]*)</div>(.*?)</footer>", page, re.S)
    examined(1, name)
    assert foot, name
    assert page.count("data-sealed-frame") == 1
    assert re.match(r'(?:<div[^>]*>.*?</div>)*<p data-sealed-frame="">Sealed ', foot.group(2), re.S), foot.group(2)[
        :200
    ]
    assert page.index("data-sealed-frame") > page.index("<footer>")


SCRIPT = r"""
import json, sys
from playwright.sync_api import sync_playwright
out = []
with sync_playwright() as p:
    b = p.chromium.launch()
    for name, path in json.loads(sys.argv[1]):
        page = b.new_page(viewport={"width": 1440, "height": 900})
        page.set_content(open(path, encoding="utf-8").read())
        out.append([name, page.evaluate('''() => {
          const mode = document.querySelector("nav.frame footer>div"), s = getComputedStyle(mode);
          const dot = getComputedStyle(mode, "::before"), r = mode.getBoundingClientRect();
          const line = document.querySelector("nav.frame [data-sealed-frame]");
          const colour = v => { const d = document.createElement("i"); d.style.color = `var(${v})`;
            mode.append(d); const c = getComputedStyle(d).color; d.remove(); return c; };
          return {border: s.borderTopWidth, radius: parseFloat(s.borderTopLeftRadius), dot: dot.backgroundColor,
                  amber: colour("--cc-bg"), bottom: r.bottom, line: line ? line.getBoundingClientRect().top : null,
                  nav: document.querySelector("nav.frame").getBoundingClientRect().bottom} }''')])
        page.close()
    b.close()
print(json.dumps(out))
"""


@pytest.mark.browser
@pytest.mark.skipif(
    not BROWSER_PYTHON, reason="ONETRACE_BROWSER_PYTHON names no Python with Playwright's Chromium (the gate sets it)"
)
def test_the_box_is_drawn_and_the_sealed_line_sits_under_it(demo, tmp_path, examined):
    from onetrace_console import frame

    css = frame.stylesheet().decode("utf-8")
    cases = []
    _pages, runs = demo
    for name in ("case.html", "compared.html"):
        page = _page(demo, name)
        if name == "compared.html":
            #: The unsealed page's frame is filled as the server serves it.
            rel = f"runs/{runs[MISREAD].key}/{name}"
            page = frame.fill(page.encode("utf-8"), rel, onedoor=False, user=None, public=True).decode("utf-8")
        f = tmp_path / name
        f.write_text(page.replace('<link rel="stylesheet" href="/static/console.css">', f"<style>{css}</style>"))
        cases.append((name, str(f)))
    script = tmp_path / "foot.py"
    script.write_text(SCRIPT, encoding="utf-8")
    done = subprocess.run([BROWSER_PYTHON, str(script), json.dumps(cases)], capture_output=True, text=True, timeout=600)
    assert done.returncode == 0, done.stderr[-3000:]
    got = dict(json.loads(done.stdout))
    examined(len(got), "pages")
    for name, r in got.items():
        assert r["border"] == "1px" and r["radius"] > 0, (name, r)
        assert r["dot"] == r["amber"], (name, r)
    assert got["case.html"]["line"] is not None and got["case.html"]["line"] >= got["case.html"]["bottom"], got
    assert got["compared.html"]["line"] is None
