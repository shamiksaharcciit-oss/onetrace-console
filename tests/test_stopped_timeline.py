""" "How it was stopped" as a timeline: one row per recorded fact, each with its icon, a line joining them.

1. Each row keeps the record's own line (what the stopping step was fed, the decision at it, its outcome and the
   reason it records, the declared steps that didn't run), and before it a round mark holding its icon: an arrow in
   for what was fed, a gavel for the decision, a no-entry sign for the outcome, an empty ring for the steps that didn't
   run. The icons are for the eye only (aria-hidden); the heading stays "How it was stopped".
2. A line joins each mark to the next, down the column, on the run's page and on its Proof page, at desktop and phone
   widths alike.
"""

from __future__ import annotations

import html
import json
import os
import re
import subprocess

import pytest

MISREAD = "pzz-67-invoice-agent-misread"
BROWSER_PYTHON = os.environ.get("ONETRACE_BROWSER_PYTHON", "")
WANT = [("fed", "in"), ("decision", "gavel"), ("outcome", "no-entry"), ("not-run", "empty")]


@pytest.fixture(scope="module")
def demo(shared_demo):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    return folder / "store" / "pages", {r.run_id: r for r in store.runs()}


def _page(demo, name: str) -> str:
    pages, runs = demo
    return (pages / "runs" / runs[MISREAD].key / name).read_text(encoding="utf-8")


def _aside(page: str) -> str:
    m = re.search(r'<aside class="stopped" data-section="stopped">.*?</aside>', page, re.S)
    assert m, "no column"
    return m.group(0)


def _text(fragment: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", fragment)).split())


@pytest.mark.parametrize("name", ["compared.html", "proof.html"])
def test_each_row_has_its_mark_and_its_icon(demo, name, examined):
    from onetrace_console import stopped

    aside = _aside(_page(demo, name))
    rows = re.findall(
        r'<li data-stopped="([a-z-]+)"><span class="stop-mark" data-icon="([a-z-]+)">(<svg [^>]*>.*?</svg>)</span>'
        r'<span class="stop-text">(.*?)</span></li>',
        aside,
        re.S,
    )
    examined(len(rows), f"rows on {name}")
    assert [(kind, icon) for kind, icon, _svg, _t in rows] == WANT
    for _kind, icon, svg, _t in rows:
        assert 'aria-hidden="true"' in svg and 'focusable="false"' in svg, svg
        assert stopped.ICONS[icon] in svg, icon
    assert '<ul class="plain stop-line">' in aside
    words = _text(aside)
    assert html.unescape(re.search(r"<h2>([^<]*)</h2>", aside).group(1)) == stopped.TITLE == "How it was stopped"
    for word in ("contained", "Contained", "Nothing was paid", "nothing was paid"):
        assert word not in words, word
    said = {kind: _text(t) for kind, _icon, _svg, t in rows}
    assert said["decision"] == f"{stopped.DECISION.format(step='pay')} deny", said
    assert said["not-run"] == f"{stopped.NOT_RUN} remember_vendor", said


def test_the_marks_are_joined_down_the_column(examined):
    from onetrace_console import stopped
    from onetrace_console.frame import stylesheet

    examined(1, "stylesheet")
    assert stopped.CSS in stylesheet().decode("utf-8")
    assert re.search(
        r"aside\.stopped ul\.stop-line>li:not\(:last-child\)::after\{[^}]*background:var\(--line\)", stopped.CSS
    )
    assert re.search(r"aside\.stopped ul\.stop-line>li\{[^}]*grid-template-columns:26px minmax\(0,1fr\)", stopped.CSS)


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
          const box = e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; };
          const items = [...document.querySelectorAll("aside.stopped ul.stop-line>li")];
          return {items: items.map(box), marks: items.map(li => box(li.querySelector(".stop-mark"))),
                  texts: items.map(li => box(li.querySelector(".stop-text"))),
                  lines: items.map(li => { const s = getComputedStyle(li, "::after");
                    return {shown: s.content !== "none" && s.display !== "none", left: parseFloat(s.left),
                            top: parseFloat(s.top), width: parseFloat(s.width), height: parseFloat(s.height)}; }),
                  doc: document.documentElement.scrollWidth, win: document.documentElement.clientWidth} }''')])
        page.close()
    b.close()
print(json.dumps(out))
"""


@pytest.mark.browser
@pytest.mark.skipif(
    not BROWSER_PYTHON, reason="ONETRACE_BROWSER_PYTHON names no Python with Playwright's Chromium (the gate sets it)"
)
def test_each_mark_s_line_runs_down_to_the_next(demo, tmp_path, examined):
    from onetrace_console import frame

    css = frame.stylesheet().decode("utf-8")
    cases = []
    for name in ("compared.html", "proof.html"):
        f = tmp_path / name
        page = _page(demo, name)
        f.write_text(page.replace('<link rel="stylesheet" href="/static/console.css">', f"<style>{css}</style>"))
        cases += [(name, str(f), w) for w in (1440, 390)]
    script = tmp_path / "line.py"
    script.write_text(SCRIPT, encoding="utf-8")
    done = subprocess.run([BROWSER_PYTHON, str(script), json.dumps(cases)], capture_output=True, text=True, timeout=600)
    assert done.returncode == 0, done.stderr[-3000:]
    got = json.loads(done.stdout)
    examined(len(got), "pages at each width")
    for name, width, r in got:
        assert r["doc"] <= r["win"], (name, width, r["doc"])
        marks, lines = r["marks"], r["lines"]
        assert len(marks) == 4, (name, width)
        assert not lines[-1]["shown"], (name, width)
        for i in range(3):
            x0, y0 = r["items"][i][0], r["items"][i][1]
            here, nxt, line = marks[i], marks[i + 1], lines[i]
            #: The marks in one column, the text beside each.
            assert abs(here[0] - nxt[0]) <= 1, (name, width, i, here, nxt)
            assert r["texts"][i][0] >= here[2], (name, width, i)
            #: The line through the mark's middle, from under it to the next mark.
            assert line["shown"], (name, width, i)
            assert abs(x0 + line["left"] + line["width"] / 2 - (here[0] + here[2]) / 2) <= 1.5, (name, width, i, line)
            assert here[3] - 1 <= y0 + line["top"] <= here[3] + 4, (name, width, i, line, here)
            assert abs(y0 + line["top"] + line["height"] - nxt[1]) <= 4, (name, width, i, line, nxt)
