"""A run's graph, shown as a table on its Proof view, fits the window at 390 px.

The table ("Show as table" under a langgraph run's graph) names each node, its stage and its recorded position. Its
node names (`openai.chat.completions.create (1st)`) are long words, so at 390 px the table was 35 px wider than the
window. Measured in a browser (Playwright's Chromium, named by ONETRACE_BROWSER_PYTHON; skipped elsewhere) on every
Proof view of the demo that has the table, its folds open.
"""

from __future__ import annotations

import json
import os
import subprocess

import pytest

BROWSER_PYTHON = os.environ.get("ONETRACE_BROWSER_PYTHON", "")
WIDTHS = (390, 1440)

SCRIPT = r"""
import json, sys
from playwright.sync_api import sync_playwright
out = []
with sync_playwright() as p:
    b = p.chromium.launch()
    for name, path, width in json.loads(sys.argv[1]):
        page = b.new_page(viewport={"width": width, "height": 900})
        page.set_content(open(path, encoding="utf-8").read())
        out.append([name, width, page.evaluate('''() => {
          for (const d of document.querySelectorAll("details")) d.open = true;
          const t = document.querySelector("table[data-section=graph-nodes]");
          const cells = [...t.querySelectorAll("th,td")].map(c => Math.round(c.getBoundingClientRect().right));
          return {table_right: Math.round(t.getBoundingClientRect().right), cell_right: Math.max(...cells),
                  doc: document.documentElement.scrollWidth, win: document.documentElement.clientWidth} }''')])
        page.close()
    b.close()
print(json.dumps(out))
"""


@pytest.mark.browser
@pytest.mark.skipif(
    not BROWSER_PYTHON, reason="ONETRACE_BROWSER_PYTHON names no Python with Playwright's Chromium (the gate sets it)"
)
def test_the_graph_table_fits_the_window_at_390(shared_demo, tmp_path, examined):
    from onetrace_console import frame

    css = frame.stylesheet().decode("utf-8")
    pages = [
        p
        for p in sorted((shared_demo["folder"] / "store" / "pages" / "runs").glob("*/proof.html"))
        if 'data-section="graph-nodes"' in p.read_text(encoding="utf-8")
    ]
    assert pages, "no Proof view of the demo shows its graph as a table"
    cases = []
    for n, page in enumerate(pages):
        f = tmp_path / f"{n}.html"
        html = page.read_text(encoding="utf-8")
        f.write_text(html.replace('<link rel="stylesheet" href="/static/console.css">', f"<style>{css}</style>"))
        cases += [(page.parent.name[:12], str(f), w) for w in WIDTHS]
    script = tmp_path / "fits.py"
    script.write_text(SCRIPT, encoding="utf-8")
    done = subprocess.run([BROWSER_PYTHON, str(script), json.dumps(cases)], capture_output=True, text=True, timeout=600)
    assert done.returncode == 0, done.stderr[-3000:]
    got = json.loads(done.stdout)
    examined(len(got), "graph tables at each width")
    for name, width, r in got:
        assert r["doc"] <= r["win"], (name, width, r)
        assert r["table_right"] <= r["win"] and r["cell_right"] <= r["win"], (name, width, r)
