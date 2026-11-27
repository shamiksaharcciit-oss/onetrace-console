"""A model-call page's token timeline (`model_call_pages.timeline`), as asked of P12's call pages.

Its bars filled with `--ink-soft`, near-white in the dark theme, so probabilities near 1 read as blank blocks; it had no
scale; the first divergence was a line, not its bar; a bar's token and probability were in its tooltip only; and an SVG
drawn with `preserveAspectRatio="none"` stretched P12's 4 bars to a fifth of the card each. Now: bars in a data colour
that holds its contrast in both themes, a 0 to 1 scale, the divergence's bar marked itself, every step's token and
probability listed on the page, and each bar at most `BAR_MAX_PX` wide, left-aligned. Tested with 4 steps and with 400.
"""

from __future__ import annotations

import json
import math
import os
import re
import subprocess

import pytest

from tests.test_button_styles import contrast

BROWSER_PYTHON = os.environ.get("ONETRACE_BROWSER_PYTHON", "")
#: A bar's widest, in CSS pixels, as the report states it.
BAR_MAX_PX = 24


def _doc(n: int) -> dict:
    """A hosted capture's steps file of `n` decode steps, each token's probability falling from 0.99."""
    return {
        "steps": [
            {"chosen": {"text": f"tok{i}", "logprob": math.log(max(0.01, 0.99 - (i % 50) / 60))}} for i in range(n)
        ]
    }


def _text(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


@pytest.mark.parametrize("n", [4, 400])
def test_every_step_s_token_and_probability_is_on_the_page_not_only_in_a_tooltip(n, examined):
    from onetrace_console.model_call_pages import timeline

    drawn = timeline(_doc(n), None)
    listed = re.findall(
        r'<tr data-timeline-step="(\d+)"[^>]*><td[^>]*>\d+</td><td[^>]*>(.*?)</td><td[^>]*>([0-9.]+)</td></tr>', drawn
    )
    examined(len(listed), f"steps listed of {n}")
    assert [int(i) for i, _t, _p in listed] == list(range(n))
    assert all(_text(t) == f"tok{i}" for i, t, _p in listed)
    assert 'data-timeline-bar data-p="' in drawn and drawn.count("data-timeline-bar") == n


def test_a_long_timeline_s_list_is_folded_and_a_short_one_open():
    from onetrace_console.model_call_pages import timeline

    short, long = timeline(_doc(4), None), timeline(_doc(400), None)
    assert "<details data-timeline-list" not in short and 'data-timeline-step="3"' in short
    assert re.search(r"<details data-timeline-list><summary>[^<]*400", long), long[-600:]


def test_the_divergence_s_own_bar_is_marked_and_the_scale_runs_0_to_1():
    from onetrace_console.model_call_pages import timeline

    drawn = timeline(_doc(4), 2, "run-b")
    bars = re.findall(r"<span data-timeline-bar[^>]*>", drawn)
    assert ["data-divergence-bar" in b for b in bars] == [False, False, True, False], bars
    assert 'data-divergence="2"' in drawn
    axis = re.search(r'<div class="timeline-axis"[^>]*>(.*?)</div>', drawn, re.S)
    assert axis and [_text(s) for s in re.findall(r"<span>(.*?)</span>", axis.group(1))] == ["1", "0.5", "0"]


def test_the_bars_are_drawn_in_a_data_colour_that_holds_its_contrast_in_both_themes():
    from onetrace_console.model_call_pages import MODEL_CALL_PAGES_CSS
    from onetrace_console.viewer.tokens import dark_palette, palette

    rule = re.search(r"\[data-timeline-bar\]\{[^}]*background:var\(--([a-z-]+)\)", MODEL_CALL_PAGES_CSS)
    assert rule, "no fill for the timeline's bars"
    role = rule.group(1)
    assert role != "ink-soft"
    light, dark = palette(), dark_palette()
    for theme, bar, ground in (
        ("light", light["--" + role], light["--surface-sunk"]),
        ("dark", dark[role], dark["surface-sunk"]),
    ):
        assert contrast(bar, ground) >= 3.0, (theme, role, bar, ground, contrast(bar, ground))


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
          const bars = [...document.querySelectorAll("[data-timeline-bar]")].map(e => e.getBoundingClientRect());
          const box = document.querySelector("[data-section=call-timeline] .scroll-x");
          const card = document.querySelector("[data-section=call-timeline]").getBoundingClientRect();
          return {n: bars.length, widest: Math.max(...bars.map(r => r.width)), first_left: bars[0].left,
                  card_left: card.left, box_scroll: box.scrollWidth, box_client: box.clientWidth,
                  doc: document.documentElement.scrollWidth, win: document.documentElement.clientWidth} }''')])
        page.close()
    b.close()
print(json.dumps(out))
"""


@pytest.mark.browser
@pytest.mark.skipif(
    not BROWSER_PYTHON, reason="ONETRACE_BROWSER_PYTHON names no Python with Playwright's Chromium (the gate sets it)"
)
def test_the_bars_keep_their_width_left_aligned_and_400_steps_are_drawn_whole(tmp_path, examined):
    from onetrace_console import frame
    from onetrace_console.model_call_pages import timeline

    css = frame.stylesheet().decode("utf-8")
    cases = []
    for n in (4, 400):
        page = tmp_path / f"{n}.html"
        page.write_text(
            f"<!doctype html><html><head><style>{css}</style></head><body><main><div class='cp call-page'>"
            f"{timeline(_doc(n), None)}</div></main></body></html>",
            encoding="utf-8",
        )
        cases += [(str(n), str(page), w) for w in (375, 1024, 1440)]
    script = tmp_path / "bars.py"
    script.write_text(SCRIPT, encoding="utf-8")
    done = subprocess.run([BROWSER_PYTHON, str(script), json.dumps(cases)], capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stderr[-3000:]
    got = json.loads(done.stdout)
    examined(len(got), "timelines at each width")
    for name, width, r in got:
        assert r["doc"] <= r["win"], (name, width, r)
        assert r["widest"] <= BAR_MAX_PX + 0.5, (name, width, r)
        if name == "4":
            assert r["first_left"] - r["card_left"] < 80, (name, width, r)
            assert r["widest"] >= BAR_MAX_PX - 0.5, (name, width, r)
        if name == "400" and width >= 1024:
            assert r["box_scroll"] <= r["box_client"] + 1, (name, width, r)
