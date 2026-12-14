"""A long run's minimap on its comparison page (`compare_view.minimap`), as the console 1.1 design draws it.

1. Only past a stated length: a pair of more than LONG_RUN steps has it, and the page says how many steps and the
   length it is drawn past; a shorter pair has none.
2. One mark per step, in the pair's order, each a link to that step's row (`#step-<index>`), marked as its step card
   is (Same, First difference, Downstream, Same again, Couldn't check, Noise only) and saying so in words: its label
   names the step, its stage and its mark. An axis names the first and the last step, and a legend names each mark the
   map draws, and only those.
3. On a comparison page it sits just above the step cards.
4. In a browser (ONETRACE_BROWSER_PYTHON; skipped elsewhere), a 40-step map at 390, 768, 1024 and 1280 px in both
   themes: every mark pressable at its middle, the page never wider than the window.
"""

from __future__ import annotations

import html
import json
import os
import re
import subprocess

import pytest

BROWSER_PYTHON = os.environ.get("ONETRACE_BROWSER_PYTHON")
VERDICTS = ["same"] * 17 + ["FIRST DIFFERENCE"] + ["downstream"] * 8 + ["reconverged"] * 13 + ["COULD NOT CHECK"]


def _facts(verdicts: list[str]):
    from onetrace_console.compare_view import Facts, Step

    steps = [Step(str(n), f"stage_{n:02d}", v, "") for n, v in enumerate(verdicts, start=1)]
    first = next((i for i, s in enumerate(steps) if s.verdict == "FIRST DIFFERENCE"), None)
    return Facts(steps=steps, first=first)


def _marks(f) -> list[tuple[str, str]]:
    from onetrace_console.compare_view import marks_of

    return marks_of(f, all_noise=False)


def test_only_a_pair_past_the_stated_length_has_a_minimap_and_it_says_the_length(examined):
    from onetrace_console import compare_view

    n = compare_view.LONG_RUN
    short, long_ = _facts(["same"] * n), _facts(["same"] * (n + 1))
    examined(2, "pairs")
    assert compare_view.minimap(short, _marks(short)) == ""
    page = compare_view.minimap(long_, _marks(long_))
    words = " ".join(re.sub(r"<[^>]+>", " ", page).split())
    assert f"{n + 1} steps" in words and f"more than {n}" in words, words


def test_each_step_is_one_mark_in_order_linking_its_row_marked_and_said_as_its_card_is(examined):
    from onetrace_console import compare_view

    f = _facts(VERDICTS)
    page = compare_view.minimap(f, _marks(f))
    cells = re.findall(r'<a href="#step-([0-9]+)" class="cell" data-mark="([a-z]+)" aria-label="([^"]+)"', page)
    examined(len(cells), "marks")
    assert [int(i) for i, _m, _l in cells] == list(range(1, len(VERDICTS) + 1))
    want = {"same": "same", "FIRST DIFFERENCE": "first", "downstream": "downstream", "reconverged": "again"}
    assert [m for _i, m, _l in cells] == [want.get(v, "couldnt") for v in VERDICTS]
    assert cells[17][2] == "Step 18, stage_18: First difference"
    assert html.unescape(cells[-1][2]) == "Step 40, stage_40: Couldn't compare this step"
    words = " ".join(re.sub(r"<[^>]+>", " ", page).split())
    assert "Step 1" in words and "Step 40" in words
    legend = re.findall(r'<li data-mark="([a-z]+)">', page.split('class="legend"', 1)[1])
    assert legend == ["same", "first", "downstream", "again", "couldnt"]


def test_a_noise_only_pair_s_marks_are_its_cards(examined):
    from onetrace_console.compare_view import NOISE_ONLY_MARK, marks_of

    f = _facts(["same"] * 20 + ["FIRST DIFFERENCE", "downstream", "same"])
    got = marks_of(f, all_noise=True)
    examined(len(got), "marks")
    assert got[20] == ("noise", NOISE_ONLY_MARK) and got[21] == ("noise", NOISE_ONLY_MARK) and got[0][0] == "same"


def test_on_a_comparison_page_the_minimap_sits_just_above_the_step_cards(shared_demo, monkeypatch, examined):
    from onetrace_console import compare_view
    from onetrace_console.render import render_diff
    from onetrace_console.store import Store

    monkeypatch.setattr(compare_view, "LONG_RUN", 0)
    store = Store(shared_demo["folder"] / "store" / "store")
    pages = []
    for c in store.comparisons():
        page = render_diff(c, store, generated_at="2026-11-26T00:00:00+00:00", public=False)
        page = page.decode("utf-8") if isinstance(page, bytes) else page
        if 'data-section="step-cards"' in page:
            pages.append(page)
    examined(len(pages), "comparison pages with step cards")
    assert pages
    for page in pages:
        at = page.index('data-section="minimap"')
        assert at < page.index('data-section="step-cards"')
        between = page[at : page.index('data-section="step-cards"')]
        assert between.count("<section") == 1, "nothing between the map and the cards"


SCRIPT = r"""
import json, sys
from playwright.sync_api import sync_playwright
html = open(sys.argv[1], encoding="utf-8").read()
out = {}
with sync_playwright() as p:
    b = p.chromium.launch()
    for theme in ("light", "dark"):
        for width in (390, 768, 1024, 1280):
            page = b.new_page(viewport={"width": width, "height": 800})
            page.set_content(html.replace('<html lang="en">', f'<html lang="en" data-theme="{theme}">', 1))
            out[f"{theme} {width}"] = page.evaluate('''() => {
              const cells = [...document.querySelectorAll("[data-section=minimap] a.cell")];
              const hit = cells.filter(e => { const r = e.getBoundingClientRect();
                const h = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
                return r.width >= 6 && r.height >= 16 && h === e }).length;
              return {cells: cells.length, hit, width: document.documentElement.clientWidth,
                scroll_width: document.documentElement.scrollWidth} }''')
            page.close()
    b.close()
print(json.dumps(out))
"""


@pytest.mark.browser
@pytest.mark.skipif(
    not BROWSER_PYTHON, reason="ONETRACE_BROWSER_PYTHON names no Python with Playwright's Chromium (the gate sets it)"
)
def test_in_a_browser_every_mark_is_pressable_and_the_page_fits(tmp_path, examined):
    from onetrace_console import compare_view, frame
    from onetrace_console.render import _document

    f = _facts(VERDICTS)
    body = f'<div class="cp">{compare_view.minimap(f, _marks(f))}</div>'
    page = frame.fill(_document("A comparison", body).encode(), "diff/x.html", onedoor=False, user=None).decode()
    page = page.replace(
        '<link rel="stylesheet" href="/static/console.css">', f"<style>{frame.stylesheet().decode()}</style>"
    )
    html = tmp_path / "page.html"
    html.write_text(page, encoding="utf-8")
    script = tmp_path / "map.py"
    script.write_text(SCRIPT, encoding="utf-8")
    done = subprocess.run([BROWSER_PYTHON, str(script), str(html)], capture_output=True, text=True, timeout=600)
    assert done.returncode == 0, done.stderr[-3000:]
    got = json.loads(done.stdout)
    examined(len(got), "widths and themes")
    for key, r in got.items():
        assert r["cells"] == len(VERDICTS) and r["hit"] == len(VERDICTS), (key, r)
        assert r["scroll_width"] <= r["width"], (key, r)
