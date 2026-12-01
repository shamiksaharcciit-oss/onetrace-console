"""The fixes the contrast check asked for (`tools/layout_check.py`, both themes): each pill, chip and secondary button
stands apart from the surface around it by at least 3:1 by its edge, and the sealed sidebar's sealing note reads on
the sidebar.

1. Every pill and chip is drawn with a 1 px outline in its own ink (`frame.EDGE_CSS`), so its edge is its words'
   colour: each tone's ink against the page and the card surface reads at least 3:1, in light and in dark.
2. A secondary button's border, and a secondary link-button's, is `--ink-faint`, at least 3:1 on the card surface.
3. The sealing note in a sealed page's sidebar is the sidebar's faint ink on the sidebar.
4. On a pipeline's Memory tab, the readers card's count line is the card's own ink on its navy; and the lineage
   figure, wider than a phone, scrolls in a named region of its own (`.scroll-x[data-scroll]`), as the layout check
   allows below 1280 px.
"""

from __future__ import annotations

import pytest

TONES = ("ok", "cc", "bad", "neu")


def _sheet() -> str:
    from onetrace_console.frame import stylesheet

    return stylesheet().decode("utf-8")


def test_every_pill_and_chip_has_an_edge_in_its_own_ink(examined):
    from onetrace_console.frame import EDGE_CSS

    examined(1, "stylesheet")
    assert EDGE_CSS in _sheet()
    assert ":is(.pill,.chip,[data-pill],[data-chip]){outline:1px solid currentColor;outline-offset:-1px}" in EDGE_CSS


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_each_tone_s_ink_stands_apart_from_the_surfaces(theme, examined):
    from tests.test_shared_style import _tokens, ratio

    tokens = _tokens(theme)
    pairs = [(f"{t}-ink", ground) for t in TONES for ground in ("surface", "page")] + [
        ("ink-faint", "surface"),
        ("ink-faint", "page"),
    ]
    examined(len(pairs), f"edge pairs, {theme}")
    low = [(a, b, round(ratio(a, b, tokens), 2)) for a, b in pairs if ratio(a, b, tokens) < 3]
    assert low == []


def test_secondary_buttons_take_the_faint_ink_border(examined):
    sheet = _sheet()
    examined(1, "stylesheet")
    assert "button.btn-secondary{color:var(--ink);background:var(--surface);border:1px solid var(--ink-faint)}" in sheet
    assert (
        "a.btn-secondary[href]{color:var(--ink);background:var(--surface);border:1px solid var(--ink-faint)}" in sheet
    )


def test_the_sealing_note_reads_on_the_sidebar(examined):
    examined(1, "stylesheet")
    assert "nav.frame p[data-sealed-frame]{color:var(--nav-ink-faint);background:var(--nav-bg)}" in _sheet()


def test_the_memory_tab_s_readers_line_and_lineage_figure(shared_demo, examined):
    page = (shared_demo["folder"] / "store" / "pages" / "pipeline-p12-memory.html").read_text(encoding="utf-8")
    figures = page.count('<div class="lineage-scroll scroll-x" data-scroll="lineage" tabindex="0" role="region"')
    examined(figures, "lineage figures")
    assert figures and figures == page.count('class="lineage-scroll')
    assert ".cp section.memory-readers>p{color:var(--nav-ink);background:var(--nav-bg)}" in _sheet()
