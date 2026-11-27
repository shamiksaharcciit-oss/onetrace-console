"""The memory timeline's table fits its card at 1024 px and wider; it scrolls, inside its own box, only on narrow screens.

Its Key and Value cells hold fingerprints in a monospace run, which broke only between words, so at 1024 px the table
was wider than its box and its Version column went out of sight. Measured in a browser (Playwright's Chromium, named by
ONETRACE_BROWSER_PYTHON; skipped elsewhere) on every memory page of the demo.
"""

from __future__ import annotations

import json
import os
import subprocess

import pytest

BROWSER_PYTHON = os.environ.get("ONETRACE_BROWSER_PYTHON", "")
WIDE = (1024, 1440, 1700, 1920)
NARROW = 375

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
          const t = document.querySelector("table[data-section=memory-timeline]"), box = t.closest(".scroll-x");
          const heads = [...t.querySelectorAll("thead th")], last = heads[heads.length - 1].getBoundingClientRect();
          //: A step's or store's name, and the version, broken mid-word: a line of a cell's text that ends inside a word.
          const midword = [];
          for (const td of t.querySelectorAll("tbody td:nth-child(1), tbody td:nth-child(3), tbody td:nth-child(6)")) {
            const text = td.textContent, range = document.createRange(), walker = document.createTreeWalker(td, 4);
            let prevTop = null, prevChar = "";
            for (let node = walker.nextNode(); node; node = walker.nextNode()) {
              for (let i = 0; i < node.length; i++) {
                range.setStart(node, i); range.setEnd(node, i + 1);
                const r = range.getClientRects()[0]; if (!r) continue;
                const ch = node.data[i];
                if (prevTop !== null && r.top > prevTop + 2 && /[A-Za-z0-9]/.test(prevChar) && /[A-Za-z0-9]/.test(ch))
                  midword.push(text.trim().slice(0, 40));
                prevTop = r.top; prevChar = ch;
              }
            }
          }
          return {box_scroll: box.scrollWidth, box_client: box.clientWidth, version_right: Math.round(last.right),
                  midword: midword,
                  box_right: Math.round(box.getBoundingClientRect().right), doc: document.documentElement.scrollWidth,
                  win: document.documentElement.clientWidth} }''')])
        page.close()
    b.close()
print(json.dumps(out))
"""


@pytest.mark.browser
@pytest.mark.skipif(
    not BROWSER_PYTHON, reason="ONETRACE_BROWSER_PYTHON names no Python with Playwright's Chromium (the gate sets it)"
)
def test_the_memory_timeline_fits_its_card_at_1024_and_wider(shared_demo, tmp_path, examined):
    from onetrace_console import frame

    css = frame.stylesheet().decode("utf-8")
    pages = sorted((shared_demo["folder"] / "store" / "pages" / "runs").glob("*/memory.html"))
    assert pages, "the demo has no memory page"
    cases = []
    for n, page in enumerate(pages):
        f = tmp_path / f"{n}.html"
        html = page.read_text(encoding="utf-8")
        f.write_text(html.replace('<link rel="stylesheet" href="/static/console.css">', f"<style>{css}</style>"))
        cases += [(page.parent.name[:12], str(f), w) for w in (*WIDE, NARROW)]
    script = tmp_path / "fits.py"
    script.write_text(SCRIPT, encoding="utf-8")
    done = subprocess.run([BROWSER_PYTHON, str(script), json.dumps(cases)], capture_output=True, text=True, timeout=600)
    assert done.returncode == 0, done.stderr[-3000:]
    got = json.loads(done.stdout)
    examined(len(got), "memory pages at each width")
    for name, width, r in got:
        assert r["doc"] <= r["win"], (name, width, r)
        assert not r["midword"], (name, width, r["midword"])
        if width in WIDE:
            assert r["box_scroll"] <= r["box_client"] + 1 and r["version_right"] <= r["box_right"] + 1, (name, width, r)
