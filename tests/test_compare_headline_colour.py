"""The Compare tab's headline: "No output-token divergence" is a good result and is never drawn in the alarm colour;
a divergence keeps it (`model_call_pages._compare_one`). Measured in a browser, in both themes (Playwright's Chromium,
named by ONETRACE_BROWSER_PYTHON; skipped elsewhere)."""

from __future__ import annotations

import json
import os
import re
import subprocess
from types import SimpleNamespace

import pytest

BROWSER_PYTHON = os.environ.get("ONETRACE_BROWSER_PYTHON", "")

SCRIPT = r"""
import json, sys
from playwright.sync_api import sync_playwright
out = {}
with sync_playwright() as p:
    b = p.chromium.launch()
    for name, path, theme in json.loads(sys.argv[1]):
        page = b.new_page(viewport={"width": 1024, "height": 900}, color_scheme=theme)
        page.set_content(open(path, encoding="utf-8").read())
        page.evaluate("t => document.documentElement.setAttribute('data-theme', t)", theme)
        out[name + " " + theme] = page.evaluate(
            '''() => getComputedStyle(document.querySelector("[data-section=first-divergence] .call-step")).color''')
        page.close()
    b.close()
print(json.dumps(out))
"""


def _card(da: dict, db: dict) -> str:
    from onetrace_console.model_call_pages import Pair, _compare_one

    p = Pair(SimpleNamespace(key="k" * 64, verbs=()), ({}, da), ({}, db), ("run-a", "run-b"), True)
    return re.search(r'<section data-section="first-divergence".*?</section>', _compare_one(p, {}), re.S)[0]


def _rgb(hex_colour: str) -> str:
    h = hex_colour.lstrip("#")
    return "rgb({}, {}, {})".format(*(int(h[i : i + 2], 16) for i in (0, 2, 4)))


@pytest.mark.browser
@pytest.mark.skipif(
    not BROWSER_PYTHON, reason="ONETRACE_BROWSER_PYTHON names no Python with Playwright's Chromium (the gate sets it)"
)
def test_no_divergence_is_never_drawn_in_the_alarm_colour_and_a_divergence_is(tmp_path, examined):
    from onetrace_console import frame
    from onetrace_console.viewer.tokens import dark_palette, palette

    same = {"token_ids": ["11", "12", "13"]}
    other = {"token_ids": ["11", "40", "13"]}
    css = frame.stylesheet().decode("utf-8")
    cases = []
    for name, card in (("same", _card(same, dict(same))), ("diverged", _card(same, other))):
        path = tmp_path / f"{name}.html"
        path.write_text(
            f"<!doctype html><html><head><style>{css}</style></head><body><main><div class='cp call-page'>{card}"
            "</div></main></body></html>",
            encoding="utf-8",
        )
        cases += [(name, str(path), theme) for theme in ("light", "dark")]
    script = tmp_path / "colour.py"
    script.write_text(SCRIPT, encoding="utf-8")
    done = subprocess.run([BROWSER_PYTHON, str(script), json.dumps(cases)], capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stderr[-3000:]
    got = json.loads(done.stdout)
    examined(len(got), "headlines in each theme")
    alarm = {"light": _rgb(palette()["--bad-ink"]), "dark": _rgb(dark_palette()["bad-ink"])}
    for theme in ("light", "dark"):
        assert got[f"same {theme}"] != alarm[theme], (theme, got)
        assert got[f"diverged {theme}"] == alarm[theme], (theme, got)


def test_the_headline_says_whether_the_tokens_diverged():
    same = {"token_ids": ["11", "12", "13"]}
    assert 'class="call-step" data-diverged="no"' in _card(same, dict(same))
    assert 'class="call-step" data-diverged="yes"' in _card(same, {"token_ids": ["11", "40", "13"]})
