"""Below 1024 px: the text diff opens in its Inline view, and every table that scrolls sits in a named box.

1. Every table in a scroll box on the demo's pages is in a named region: its name shown above it in words of its own,
   the same words the region is named by for a screen reader, focusable from the keyboard (`words.scroll_region`).
   A label never says "scrolls sideways": on a narrow screen the rows stack, and nothing scrolls.
2. In a browser, the comparison's text diff opens in its Inline view below 1024 px and side by side at 1024 px and
   above; its switch still shows the other.
"""

from __future__ import annotations

import html
import json
import os
import re
import subprocess

import pytest

BROWSER_PYTHON = os.environ.get("ONETRACE_BROWSER_PYTHON", "")

BOX = re.compile(r'(<p class="scroll-label"[^>]*>[^<]*</p>)?<div class="scroll-x"([^>]*)>\s*<table')


@pytest.fixture(scope="module")
def pages(shared_demo):
    root = shared_demo["folder"] / "store" / "pages"
    return {p.relative_to(root).as_posix(): p.read_text(encoding="utf-8") for p in sorted(root.rglob("*.html"))}


def test_every_table_in_a_scroll_box_is_named_above_it_in_its_region_s_words(pages, examined):
    seen, wrong = 0, []
    for rel, page in pages.items():
        for label, attrs in BOX.findall(page):
            seen += 1
            name = re.search(r'data-scroll="([^"]+)"', attrs)
            said = re.search(r'aria-label="([^"]*)"', attrs)
            if not (name and said and 'role="region"' in attrs and 'tabindex="0"' in attrs):
                wrong.append((rel, "not a named region", attrs[:120]))
                continue
            shown = re.fullmatch(
                r'<p class="scroll-label" data-scroll-label="([^"]+)" aria-hidden="true">([^<]*)</p>', label or ""
            )
            if not shown or shown.group(1) != name.group(1) or shown.group(2) != said.group(1):
                wrong.append((rel, name.group(1), label[:120] if label else "no label"))
            elif "scrolls sideways" in html.unescape(shown.group(2)):
                wrong.append((rel, name.group(1), "says it scrolls sideways"))
    examined(seen, "tables in scroll boxes")
    assert seen > 100, seen
    assert wrong == [], wrong[:10]


def test_a_scroll_region_shows_its_name_and_is_named_by_it(examined):
    from onetrace_console.words import scroll_region

    drawn = scroll_region("<table><tr><td>x</td></tr></table>", "Inputs, scrolls sideways", "inputs")
    examined(1, "region")
    assert drawn.startswith(
        '<div class="scroll-frame"><p class="scroll-label" data-scroll-label="inputs" aria-hidden="true">Inputs</p>'
        '<div class="scroll-x" data-scroll="inputs" tabindex="0" role="region" aria-label="Inputs">'
    ), drawn


SCRIPT = r"""
import json, sys
from playwright.sync_api import sync_playwright
page_html = open(sys.argv[1], encoding="utf-8").read()
out = {}
with sync_playwright() as p:
    b = p.chromium.launch()
    for width in (390, 768, 1023, 1024, 1280):
        page = b.new_page(viewport={"width": width, "height": 900})
        page.set_content(page_html)
        shown = lambda: page.evaluate('() => [...document.querySelectorAll("[data-diff-view]")].filter(e => !e.hidden).map(e => e.getAttribute("data-diff-view"))')
        r = {"shown": shown(), "pressed": page.evaluate('() => [...document.querySelectorAll("button[data-view][aria-pressed=true]")].map(b => b.getAttribute("data-view"))')}
        other = "side" if r["shown"] == ["inline"] else "inline"
        page.click(f'button[data-view="{other}"]')
        r["after the switch"] = shown()
        out[str(width)] = r
        page.close()
    b.close()
print(json.dumps(out))
"""


@pytest.mark.browser
@pytest.mark.skipif(
    not BROWSER_PYTHON, reason="ONETRACE_BROWSER_PYTHON names no Python with Playwright's Chromium (the gate sets it)"
)
def test_in_a_browser_the_text_diff_opens_inline_below_1024_and_side_by_side_above(tmp_path, examined):
    from onetrace_console.compare_view import tabs

    diff = (
        '<div class="view-switch" data-diff-views hidden role="group" aria-label="text diff">'
        '<button type="button" class="btn-secondary" data-view="side" aria-pressed="true">side by side</button>'
        '<button type="button" class="btn-secondary" data-view="inline" aria-pressed="false">inline</button></div>'
        '<div data-diff-view="side">side</div><div data-diff-view="inline" hidden>inline</div>'
    )
    page = tmp_path / "page.html"
    page.write_text(f"<!doctype html><html><body>{tabs([('text', diff)])}</body></html>", encoding="utf-8")
    script = tmp_path / "diff.py"
    script.write_text(SCRIPT, encoding="utf-8")
    done = subprocess.run([BROWSER_PYTHON, str(script), str(page)], capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stderr[-3000:]
    got = json.loads(done.stdout)
    examined(len(got), "widths")
    for width, r in got.items():
        want = "inline" if int(width) < 1024 else "side"
        assert r["shown"] == [want] and r["pressed"] == [want], (width, r)
        assert r["after the switch"] == ["side" if want == "inline" else "inline"], (width, r)
