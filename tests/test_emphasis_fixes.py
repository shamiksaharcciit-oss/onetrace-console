"""What a screen sets apart from its page stands apart in both themes (`tools/layout_check.py`'s emphasis rule): by
at least 3:1 against the surface around it, by its background or by a border.

1. The Investigate page's lead card (the finding card and how the run was stopped), and a finding card on its own:
   a border in `--ink-faint`.
2. The finding card's "Noise set aside" row, amber: its border in the amber ink.
3. A "Differs" row of the step's changes, amber: its first cell's left edge in the amber ink.
4. The Next bar, the sidebar's navy, which in dark is the page's own colour: a border in the sidebar's faint ink.
Each token pair holds at least 3:1 against the surface it sits on, in light and in dark.
"""

from __future__ import annotations

import pytest


def _sheet() -> str:
    from onetrace_console.frame import stylesheet

    return stylesheet().decode("utf-8")


def test_each_emphasis_has_its_edge(examined):
    sheet = _sheet()
    rules = (
        "border:1px solid var(--ink-faint);border-radius:var(--r-card);margin:10px 0 16px;overflow:hidden}",
        ".cp section.finding-card{background:var(--surface);border:1px solid var(--ink-faint);",
        ".cp section.finding-card .finding-row.noise{background:var(--cc-bg);color:var(--cc-ink);"
        "border-color:var(--cc-ink)}",
        ".cp table.step-changes tr:has(.pill.cc) td:first-child{border-left:3px solid var(--cc-ink)}",
        "background:var(--nav-bg);color:var(--nav-on-ink);border:1px solid var(--nav-ink-faint);",
    )
    examined(len(rules), "rules")
    assert [r for r in rules if r not in sheet] == []


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_each_edge_stands_apart_from_its_surface(theme, examined):
    from tests.test_shared_style import _tokens, ratio

    tokens = _tokens(theme)
    pairs = [("ink-faint", "page"), ("ink-faint", "surface"), ("cc-ink", "surface"), ("cc-ink", "cc-bg")]
    #: The Next bar: on a light page its navy stands apart by itself; in dark, by its border.
    pairs.append(("nav-ink-faint", "page") if theme == "dark" else ("nav-bg", "page"))
    examined(len(pairs), f"edge pairs, {theme}")
    assert [(a, b, round(ratio(a, b, tokens), 2)) for a, b in pairs if ratio(a, b, tokens) < 3] == []
