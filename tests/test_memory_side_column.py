"""A pipeline's Memory tab (screen 17): at 1440 px the two side cards, "Runs that read the value" and "The flags, from
the record alone", sit in a column right of the lineage, its top level with the lineage's; at 390 px they stack under
it, at its width.
"""

from __future__ import annotations

import json
import os
import re
import subprocess

import pytest

BROWSER_PYTHON = os.environ.get("ONETRACE_BROWSER_PYTHON", "")

SCRIPT = r"""
import json, sys
from playwright.sync_api import sync_playwright

page_html = open(sys.argv[1], encoding="utf-8").read()
box = '(s) => { const e = document.querySelector(s); if (!e) return null; const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; }'
out = {}
with sync_playwright() as p:
    b = p.chromium.launch()
    for width in (1440, 390):
        page = b.new_page(viewport={"width": width, "height": 900})
        page.set_content(page_html)
        out[str(width)] = {
            name: page.evaluate(box, sel)
            for name, sel in (
                ("lineage", "[data-memory-key] figure"),
                ("readers", "[data-section=memory-readers]"),
                ("flags", "[data-section=flags-key]"),
            )
        }
        page.close()
    b.close()
print(json.dumps(out))
"""


def test_the_side_cards_are_drawn_once_in_the_side_column(shared_demo, examined):
    page = (shared_demo["folder"] / "store" / "pages" / "pipeline-p12-memory.html").read_text(encoding="utf-8")
    side = re.search(r'<aside class="lineage-side" data-section="lineage-side">(.*?)</aside>', page, re.S)
    examined(1, "page")
    assert side, "no side column"
    assert 'data-section="memory-readers"' in side.group(1) and 'data-section="flags-key"' in side.group(1)
    assert page.count('data-section="flags-key"') == 1 and page.count('data-section="memory-readers"') == 1


@pytest.mark.browser
@pytest.mark.skipif(
    not BROWSER_PYTHON, reason="ONETRACE_BROWSER_PYTHON names no Python with Playwright's Chromium (the gate sets it)"
)
def test_in_a_browser_the_side_cards_sit_right_at_1440_and_under_at_390(shared_demo, tmp_path, examined):
    from onetrace_console import frame

    page = (shared_demo["folder"] / "store" / "pages" / "pipeline-p12-memory.html").read_text(encoding="utf-8")
    css = frame.stylesheet().decode("utf-8")
    page = page.replace('<link rel="stylesheet" href="/static/console.css">', f"<style>{css}</style>", 1)
    (tmp_path / "page.html").write_text(page, encoding="utf-8")
    (tmp_path / "boxes.py").write_text(SCRIPT, encoding="utf-8")
    done = subprocess.run(
        [BROWSER_PYTHON, str(tmp_path / "boxes.py"), str(tmp_path / "page.html")],
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert done.returncode == 0, done.stderr[-3000:]
    got = json.loads(done.stdout)
    examined(len(got), "widths")
    wide, narrow = got["1440"], got["390"]
    assert all(wide.values()) and all(narrow.values()), got
    for card in ("readers", "flags"):
        #: 1440: right of the lineage, the column's top level with the lineage's.
        assert wide[card][0] >= wide["lineage"][2], (card, wide)
    assert abs(wide["readers"][1] - wide["lineage"][1]) < 80, wide
    for card in ("readers", "flags"):
        #: 390: under the lineage.
        assert narrow[card][1] >= narrow["lineage"][3], (card, narrow)
    assert narrow["flags"][1] >= narrow["readers"][3], narrow
