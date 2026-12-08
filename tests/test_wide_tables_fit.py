"""The runs list, the Runs page and the pipelines list fit their boxes at 1280 px and wider, and the runs list's run
names break onto a new line only after a hyphen.

Each scrolled inside its named box at 1280 px: the runs list by a run name with no hyphen to break at (a Hermes run's
own id) and its "Declined at <step>" chips, the Runs page by the same name and the started bar's floor, the pipelines
list by a pipeline's declared stage names (an SDK's dotted names, such as openai.chat.completions.create). Each now
breaks where it must, so the table fits. The runs list did again when the step a run stopped at moved out of its chip
to stand beside it ("at approve_payment"), with the reason its record gives: beside the chip, they break where they
must too, as the step did inside it. Measured in a browser (Playwright's Chromium, named by ONETRACE_BROWSER_PYTHON;
skipped elsewhere) on the demo's pages, framed as a public console serves them.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from html.parser import HTMLParser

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
    #: Each reading said in the run's account, passed or failed: the box, the width, its scroll width in its client
    #: width, and each column's least width.
    for name, width, r in got:
        if r is not None:
            least = " ".join(str(n) for n in r["least"])
            examined(1, f"reading: {name} at {width}: scroll {r['scroll']} in client {r['client']}; least {least}")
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


#: The runs list's rule for what stands beside a declined chip: the step's name and the record's reason break where
#: they must.
BESIDE_DECLINED = ".shell .page table.timeline[data-section=runs-table] td .pill[data-declined]~.beside"


class _Top(HTMLParser):
    """The top-level elements of a cell's markup: [tag, attrs, text], and any text that stands outside them."""

    def __init__(self):
        super().__init__()
        self.top, self.loose, self.depth = [], [], 0

    def handle_starttag(self, tag, attrs):
        if self.depth == 0:
            self.top.append([tag, dict(attrs), ""])
        self.depth += 1

    def handle_endtag(self, tag):
        self.depth -= 1

    def handle_data(self, data):
        if self.depth:
            self.top[-1][2] += data
        elif data.strip():
            self.loose.append(data)


def test_what_stands_beside_a_declined_chip_in_the_runs_list_breaks_where_it_must():
    """Without a browser: in the runs list, the step a run stopped at ("at approve_payment", a name with no space or
    hyphen in it) and the reason its record gives stand beside the declined chip, each a sibling of the chip, and the
    stylesheet lets each break where it must. Unbroken, the step's whole name was the least width of "How far it got"
    and took the table past its box at 1280 (1009 pixels in 938)."""
    from onetrace_console import frame
    from onetrace_console.run_head import declined_pill

    css = frame.stylesheet().decode("utf-8")
    rules = re.findall(r"([^{}]+)\{([^{}]*)\}", css)
    bodies = [b for sel, b in rules if BESIDE_DECLINED in [s.strip() for s in sel.split(",")]]
    assert any("overflow-wrap:anywhere" in b for b in bodies), (BESIDE_DECLINED, bodies)
    step, reason = "approve_payment", "the slot at 14:00 is outside the maintenance window 02:00 to 04:00"
    cells = {policy: declined_pill(step, reason, policy=policy) for policy in (True, False)}
    for policy, cell in cells.items():
        top = _Top()
        top.feed(cell)
        chip, *beside = top.top
        assert chip[0] == "span" and "pill" in chip[1]["class"].split() and chip[1].get("data-declined") == "true"
        assert step not in chip[2] and reason not in chip[2], chip
        assert top.loose == [] and beside, (policy, cell)
        assert all(t == "span" and a.get("class") == "beside" for t, a, _ in beside), (policy, beside)
        said = [text for _, _, text in beside]
        assert said == ([f"at {step}"] if policy else [f"at {step}", reason]), (policy, said)
