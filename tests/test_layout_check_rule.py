"""The layout check's own judgement, on its planted pages (`tools/layout_check.py --self-test`), in a browser.

Below 1280 px a wide table may scroll inside its own named scroll box (`.scroll-x[data-scroll]`), as it does at 768 px
and below; the page itself never scrolls sideways, and a box with no name never scrolls at any width. Each planted page
is judged at the width it names. Read in a browser (Playwright's Chromium, named by ONETRACE_BROWSER_PYTHON; skipped
elsewhere).
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
BROWSER_PYTHON = os.environ.get("ONETRACE_BROWSER_PYTHON", "")


def test_the_planted_pages_name_each_band_s_rule():
    sys.path.insert(0, str(REPO / "tools"))
    try:
        from layout_check import SELF_TEST
    finally:
        sys.path.pop(0)
    named = {c[0]: (c[2], c[3] if len(c) > 3 else 1280) for c in SELF_TEST}
    assert named["a named scroll box scrolling at 1024, allowed"] == (False, 1024)
    assert named["a named scroll box scrolling at 1280"] == (True, 1280)
    assert named["a scroll box with no name scrolling at 1024"] == (True, 1024)
    assert named["the page wider than the window at 1024"] == (True, 1024)


@pytest.mark.skipif(
    not BROWSER_PYTHON, reason="ONETRACE_BROWSER_PYTHON names no Python with Playwright's Chromium (the gate sets it)"
)
def test_the_layout_check_judges_each_planted_page_as_it_says():
    done = subprocess.run(
        [
            sys.executable,
            "-B",
            str(REPO / "tools" / "layout_check.py"),
            "--self-test",
            "--console-python",
            sys.executable,
            "--browser-python",
            BROWSER_PYTHON,
        ],
        capture_output=True,
        text=True,
        timeout=600,
    )
    assert done.returncode == 0, done.stdout + done.stderr


def test_the_check_visits_memory_across_runs_on_the_demo(shared_demo, examined):
    """A pipeline's Memory tab, a run's memory graph, a step's, an incident's later runs and a withheld comparison's
    state lines: each a kind of its own, found on the built demo."""
    sys.path.insert(0, str(REPO / "tools"))
    try:
        from layout_check import _pick
    finally:
        sys.path.pop(0)
    chosen = _pick(shared_demo["folder"] / "store" / "pages")
    kinds = ("pipeline-memory", "memory-graph", "stage-memory-graph", "incident-affected", "comparison-state-lines")
    examined(len([k for k in kinds if k in chosen]), "kinds found")
    assert {k: k in chosen for k in kinds} == dict.fromkeys(kinds, True), chosen


def test_the_check_visits_round_15_s_pages(shared_demo, examined):
    """A run's unsealed page and Settings, which a console draws as asked: each a kind the check visits."""
    sys.path.insert(0, str(REPO / "tools"))
    try:
        import layout_check
    finally:
        sys.path.pop(0)
    chosen = layout_check._pick(shared_demo["folder"] / "store" / "pages")
    examined(1, "the run-compared kind")
    assert "run-compared" in chosen, sorted(chosen)
    import inspect

    assert '"settings": "settings.html"' in inspect.getsource(layout_check._served)
