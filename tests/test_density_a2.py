"""The density pass, its second part: the sidebar's rows, the content's width, links' underlines, monospace for
identifiers only, and P15's two defects. Each set in the stylesheet, after the pinned token blocks.

1. The sidebar's rows: one setting, `viewer.tokens.DENSITY["nav-row"]`, 32 px (was 34). The links and the count beside
   a link take their height from it, so a row and its count stay in line at any setting.
2. The content's width: one setting, `DENSITY["content-cap"]`, 1,120 px, on a served page's content (`.cp`) and on a
   sealed page's main column, which holds its sections directly. It shows only on wide screens: at 1280 px the
   column is narrower than the cap, so nothing moves.
3. Monospace for identifiers only: a value, a time, "1 min ago", "step 1 of 1" and the breadcrumb are set in the sans
   face, figures tabular so they still line up; run ids, keys, hashes, stage names, code and the brand keep monospace.
"""

from __future__ import annotations

import re


def test_the_sidebar_rows_are_one_setting_32_px():
    from onetrace_console.viewer import tokens

    assert tokens.scale()["nav-row"] == "32px"
    assert "--nav-row:32px" in tokens.scale_css()


def test_the_sidebar_links_and_counts_take_their_height_from_the_setting():
    from onetrace_console.frame import SIDEBAR_CSS

    link = re.search(r":is\(nav\.frame>a,nav\.frame \[data-frame-fold=menu\]>a\)\{([^}]*)\}", SIDEBAR_CSS).group(1)
    assert "min-height:var(--nav-row)" in link and "padding:0 12px" in link
    count = re.search(r"nav\.frame \.nav-count\{([^}]*)\}", SIDEBAR_CSS).group(1)
    assert "height:var(--nav-row)" in count and "line-height:var(--nav-row)" in count
    assert "34px" not in SIDEBAR_CSS and "-27px" not in SIDEBAR_CSS


def test_the_content_width_is_one_setting_1120_px_on_served_and_sealed_pages():
    from onetrace_console.frame import PAGE_CSS, SEALED_DENSITY_CSS, stylesheet
    from onetrace_console.viewer import tokens

    assert tokens.scale()["content-cap"] == "1120px"
    assert ".cp{max-width:var(--content-cap)}" in PAGE_CSS
    assert ".shell>main.page{max-width:var(--content-cap)}" in SEALED_DENSITY_CSS
    assert SEALED_DENSITY_CSS in stylesheet().decode("utf-8")


def test_values_times_and_the_breadcrumb_are_in_the_sans_face_identifiers_stay_monospace():
    from onetrace_console.frame import PAGE_CSS, SEALED_DENSITY_CSS, TOP_BAR_CSS

    faces = (
        " :is(td.value,span.value,div.value,time,span.rel,div.step){font-family:var(--font-sans);"
        "\n  font-variant-numeric:tabular-nums}"
    )
    assert ".cp" + faces in PAGE_CSS
    assert ".shell>main.page" + faces in SEALED_DENSITY_CSS
    assert "max-width:calc(100% - 380px);font-family:var(--font-mono)" not in TOP_BAR_CSS
    assert TOP_BAR_CSS.count("max-width:calc(100% - 380px);font-family:var(--font-sans)") == 3
