"""The runs list, the Runs page and the pipelines list fit their boxes at 1280 px and wider, and the runs list's run
names break onto a new line only after a hyphen.

Each scrolled inside its named box at 1280 px: the runs list by a run name with no hyphen to break at (a Hermes run's
own id) and its "Declined at <step>" chips, the Runs page by the same name and the started bar's floor, the pipelines
list by a pipeline's declared stage names (an SDK's dotted names, such as openai.chat.completions.create). Each now
breaks where it must, so the table fits. Measured in a browser (Playwright's Chromium, named by ONETRACE_BROWSER_PYTHON;
skipped elsewhere) on the demo's pages, framed as a public console serves them.
"""

from __future__ import annotations

import json
import os
import subprocess

import pytest

BROWSER_PYTHON = os.environ.get("ONETRACE_BROWSER_PYTHON", "")
WIDE = (1280, 1440)
#: Where the runs list's names are held to break only after a hyphen: desktop widths, as the layout check holds them.
NAMES = (1024, *WIDE)

SCRIPT = r"""
import json, sys
from playwright.sync_api import sync_playwright
out = []
with sync_playwright() as p:
    b = p.chromium.launch()
    for name, path, width in json.loads(sys.argv[1]):
        page = b.new_page(viewport={"width": width, "height": 900})
        page.set_content(open(path, encoding="utf-8").read())
        out.append([name, width, page.evaluate('''(n) => {
          const box = document.querySelector('div.scroll-x[data-scroll="' + n + '"]');
          if (!box) return null;
          const t = box.querySelector("table");
          t.style.width = "1px";
          const least = [...t.querySelectorAll("thead th")].map(h => Math.round(h.getBoundingClientRect().width));
          t.style.width = "";
          //: The runs list's run names break onto a new line only after a hyphen (tools/layout_check.py's rule).
          const broken = [];
          for (const el of box.querySelectorAll("table[data-section=runs-table] td:first-child .mono")) {
            const t = el.firstChild;
            if (!t || t.nodeType !== 3) continue;
            const s = t.textContent;
            let top = null;
            for (let i = 0; i < s.length; i++) {
              const r = document.createRange(); r.setStart(t, i); r.setEnd(t, i + 1);
              const rect = r.getClientRects()[0];
              if (!rect) continue;
              if (top !== null && rect.top > top + 1 && s[i - 1] !== "-") { broken.push(s + " before " + s.slice(i)); break; }
              top = rect.top;
            }
          }
          return {scroll: box.scrollWidth, client: box.clientWidth, doc: document.documentElement.scrollWidth,
                  win: document.documentElement.clientWidth, least: least, broken: broken} }''', name)])
        page.close()
    b.close()
print(json.dumps(out))
"""


@pytest.mark.browser
@pytest.mark.skipif(
    not BROWSER_PYTHON, reason="ONETRACE_BROWSER_PYTHON names no Python with Playwright's Chromium (the gate sets it)"
)
def test_the_runs_tables_and_the_pipelines_list_fit_their_boxes_at_1280_and_wider(shared_demo, tmp_path, examined):
    from onetrace_console import frame, run_index, runs_page

    css = frame.stylesheet().decode("utf-8")
    built = shared_demo["folder"] / "store" / "pages"
    index = run_index.read(shared_demo["folder"] / "store")
    assert index is not None
    drawn = {
        "runs": ("executions-all.html", (built / "executions-all.html").read_text(encoding="utf-8")),
        "pipelines": ("pipelines.html", (built / "pipelines.html").read_text(encoding="utf-8")),
        "runs-page": ("runs", runs_page.page(index, {}, public=True)),
    }
    cases = []
    for name, (rel, page) in drawn.items():
        framed = frame.fill(page.encode("utf-8"), rel, onedoor=False, user=None, public=True).decode("utf-8")
        framed = framed.replace('<link rel="stylesheet" href="/static/console.css">', f"<style>{css}</style>")
        assert "<style>" in framed and 'data-scroll="' + name + '"' in framed, name
        f = tmp_path / f"{name}.html"
        f.write_text(framed, encoding="utf-8")
        cases += [(name, str(f), w) for w in NAMES]
    script = tmp_path / "fits.py"
    script.write_text(SCRIPT, encoding="utf-8")
    done = subprocess.run([BROWSER_PYTHON, str(script), json.dumps(cases)], capture_output=True, text=True, timeout=600)
    assert done.returncode == 0, done.stderr[-3000:]
    got = json.loads(done.stdout)
    examined(len(got), "tables at each width")
    for name, width, r in got:
        assert r is not None, (name, width)
        if width in WIDE:
            assert r["doc"] <= r["win"] and r["scroll"] <= r["client"], (
                name,
                width,
                r["scroll"],
                r["client"],
                r["least"],
            )
        assert r["broken"] == [], (name, width, r["broken"][:3])
