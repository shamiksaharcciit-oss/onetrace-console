"""The search box fits a narrow screen: its field takes the row it is in, up to 44rem, so a query longer than the
field's default width is shown, not cut off; at 375 px, light and dark, the box stays inside the page. Read from the
stylesheet here, and measured in Chromium where the gate names a Python with Playwright."""

from __future__ import annotations

import json
import os
import subprocess

import pytest

BROWSER_PYTHON = os.environ.get("ONETRACE_BROWSER_PYTHON", "")
QUERY = "verdict:FAIL setting:*.chunk_size=512"

SCRIPT = r"""
import json, sys
from playwright.sync_api import sync_playwright
page = open(sys.argv[1], encoding="utf-8").read()
out = {}
with sync_playwright() as p:
    b = p.chromium.launch()
    for scheme in ("light", "dark"):
        pg = b.new_page(viewport={"width": 375, "height": 800}, color_scheme=scheme)
        pg.set_content(page)
        out[scheme] = pg.evaluate('''() => {
            const f = document.querySelector('[data-search-box]'), i = f.querySelector('input[type=search]');
            const r = f.getBoundingClientRect();
            return {shown: i.clientWidth, needed: i.scrollWidth, right: Math.round(r.right),
                    width: innerWidth, sideways: document.documentElement.scrollWidth > innerWidth};
        }''')
    b.close()
print(json.dumps(out))
"""


def _page() -> str:
    from onetrace_console import search_page
    from onetrace_console.frame import stylesheet

    css = stylesheet().decode("utf-8")
    return (
        f'<html><head><style>{css}</style></head><body><main class="cp">{search_page.box(q=QUERY)}</main></body></html>'
    )


def test_the_field_takes_its_row_on_every_search_box():
    from onetrace_console.frame import stylesheet

    css = stylesheet().decode("utf-8")
    assert ".cp :is(form.search-box,fieldset.search-box) input[type=search]{display:block;width:100%;" in css
    assert ".cp :is(form.search-box,fieldset.search-box) label{display:block}" in css


@pytest.mark.browser
@pytest.mark.skipif(
    not BROWSER_PYTHON, reason="ONETRACE_BROWSER_PYTHON names no Python with Playwright's Chromium (the gate sets it)"
)
def test_at_375_px_the_query_is_shown_whole_and_the_box_fits(tmp_path, examined):
    page, script = tmp_path / "box.html", tmp_path / "measure.py"
    page.write_text(_page(), encoding="utf-8")
    script.write_text(SCRIPT, encoding="utf-8")
    done = subprocess.run([BROWSER_PYTHON, str(script), str(page)], capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stderr[-2000:]
    got = json.loads(done.stdout)
    examined(len(got), "themes measured")
    for scheme, m in got.items():
        assert m["shown"] >= m["needed"], (scheme, m)
        assert m["right"] <= m["width"] and not m["sideways"], (scheme, m)
