"""A comparison's text diff falls back to Inline below 1024 px (`compare_view.text_panel` and its switch in
`TABS_SCRIPT`), as the console 1.1 design's rule for it says.

1. The stylesheet draws Side by side in two columns at 1024 px and above only: one rule, at 1024, and none at another
   width.
2. In a browser (ONETRACE_BROWSER_PYTHON; skipped elsewhere), on a demo comparison page that has the switch: at 1280 px
   it opens Side by side, in two columns; narrowed to 900 px it shows Inline; widened again, Side by side. Once the
   reader presses a view, it stays theirs as the window changes.
"""

from __future__ import annotations

import json
import os
import re
import subprocess

import pytest

BROWSER_PYTHON = os.environ.get("ONETRACE_BROWSER_PYTHON")


def test_two_columns_at_1024_px_and_above_only(examined):
    from onetrace_console import frame

    css = frame.stylesheet().decode("utf-8")
    rules = re.findall(r"@media \((min|max)-width:([0-9]+)px\)\{[^@]*?\.side-by-side\{grid-template-columns", css)
    examined(len(rules), "rules that set Side by side's columns by width")
    assert rules == [("min", "1024")], rules


SCRIPT = r"""
import json, sys
from playwright.sync_api import sync_playwright
html = open(sys.argv[1], encoding="utf-8").read()
READ = '''() => { const shown = n => { const e = document.querySelector(`[data-diff-view="${n}"]`); return !!e && !e.hidden };
  const s = document.querySelector(".side-by-side");
  return {side: shown("side"), inline: shown("inline"),
    columns: s ? getComputedStyle(s).gridTemplateColumns.split(" ").length : 0} }'''
out = {}
with sync_playwright() as p:
    b = p.chromium.launch()
    page = b.new_page(viewport={"width": 1280, "height": 900})
    page.set_content(html)
    page.click('a[data-tab][href="#compare-tab-text"]')
    out["1280"] = page.evaluate(READ)
    page.set_viewport_size({"width": 900, "height": 900}); page.wait_for_timeout(100)
    out["900"] = page.evaluate(READ)
    page.set_viewport_size({"width": 1280, "height": 900}); page.wait_for_timeout(100)
    out["1280 again"] = page.evaluate(READ)
    page.click('button[data-view="inline"]')
    page.set_viewport_size({"width": 900, "height": 900}); page.wait_for_timeout(100)
    page.set_viewport_size({"width": 1280, "height": 900}); page.wait_for_timeout(100)
    out["chosen inline, then 900 and 1280"] = page.evaluate(READ)
    page2 = b.new_page(viewport={"width": 900, "height": 900})
    page2.set_content(html)
    page2.click('a[data-tab][href="#compare-tab-text"]')
    page2.click('button[data-view="side"]')
    out["900, side chosen"] = page2.evaluate(READ)
    print(json.dumps(out))
    b.close()
"""


def has_switch(page: str) -> bool:
    """Whether a comparison page holds the text diff's switch itself, both its buttons: not only the words
    `data-diff-views`, which every comparison page's script holds. The demo's run keys, and so which comparison comes
    first, change with each build; three of its comparisons have no text diff, and a test that took one waited 30 s for
    a button there is none of."""
    return bool(re.search(r'<div class="view-switch" data-diff-views[^>]*>', page)) and 'data-view="inline"' in page


def test_a_page_whose_script_alone_names_the_switch_is_not_taken_for_one(examined):
    script_only = "<script>var v=document.querySelector('[data-diff-views]');</script>"
    switch = (
        '<div class="view-switch" data-diff-views hidden role="group"><button data-view="side">Side by side</button>'
        '<button data-view="inline">Inline</button></div>'
    )
    examined(2, "pages")
    assert has_switch(script_only) is False
    assert has_switch(script_only + switch) is True


@pytest.mark.browser
@pytest.mark.skipif(
    not BROWSER_PYTHON, reason="ONETRACE_BROWSER_PYTHON names no Python with Playwright's Chromium (the gate sets it)"
)
def test_in_a_browser_it_follows_the_width_until_the_reader_chooses(shared_demo, tmp_path, examined):
    from onetrace_console import frame
    from onetrace_console.render import render_diff
    from onetrace_console.store import Store

    store = Store(shared_demo["folder"] / "store" / "store")
    page = None
    for c in store.comparisons():
        got = render_diff(c, store, generated_at="2026-11-26T00:00:00+00:00", public=False)
        got = got.decode("utf-8") if isinstance(got, bytes) else got
        if has_switch(got):
            page = got
            break
    assert page, "a demo comparison with the text diff's switch"
    page = frame.fill(page.encode(), "diff/x.html", onedoor=False, user=None).decode()
    page = page.replace(
        '<link rel="stylesheet" href="/static/console.css">', f"<style>{frame.stylesheet().decode()}</style>"
    )
    html = tmp_path / "page.html"
    html.write_text(page, encoding="utf-8")
    script = tmp_path / "views.py"
    script.write_text(SCRIPT, encoding="utf-8")
    done = subprocess.run([BROWSER_PYTHON, str(script), str(html)], capture_output=True, text=True, timeout=600)
    assert done.returncode == 0, done.stderr[-3000:]
    got = json.loads(done.stdout)
    examined(len(got), "readings")
    assert got["1280"] == {"side": True, "inline": False, "columns": 2}, got
    assert got["900"]["side"] is False and got["900"]["inline"] is True, got
    assert got["1280 again"] == {"side": True, "inline": False, "columns": 2}, got
    assert got["chosen inline, then 900 and 1280"]["inline"] is True, got
    assert got["chosen inline, then 900 and 1280"]["side"] is False, got
    assert got["900, side chosen"] == {"side": True, "inline": False, "columns": 1}, got
