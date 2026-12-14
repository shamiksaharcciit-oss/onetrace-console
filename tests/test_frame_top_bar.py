"""The top bar on a served page (`frame.TOP_BAR_CSS`): a bar across the content, under the top-right controls, with a
rule below it; the page's breadcrumb in it, at the left, in the small monospace face, wrapping before it reaches the
controls, from 1100 px. Drawn only where the frame has those controls (a served page); a sealed page, which has none, is as it was.
The breadcrumb stays where it is in the page (the trail right after it): only its place on the screen moves."""

from __future__ import annotations

import re


def test_the_bar_is_drawn_under_the_controls_on_a_served_page_only(examined):
    from onetrace_console.frame import TOP_BAR_CSS, stylesheet

    sheet = stylesheet().decode("utf-8")
    examined(1, "stylesheet")
    assert TOP_BAR_CSS in sheet
    rules = "".join(re.findall(r"@media \(min-width:(?:761|1100)px\)\{(.*?)\n\}", TOP_BAR_CSS, re.S))
    assert "@media (min-width:761px){" in TOP_BAR_CSS, "only where the controls are fixed at the top"
    assert not re.sub(r"@media \(min-width:(?:761|1100)px\)\{.*?\n\}", "", TOP_BAR_CSS, flags=re.S).strip()
    #: Every rule keyed to a frame that has the controls: never a sealed page's.
    for selectors in re.findall(r"([^{}]+)\{[^{}]*\}", rules):
        for selector in selectors.split(","):
            assert selector.strip().startswith(".shell:has(nav.frame [data-frame=top])>main"), selector
    assert re.search(
        r">main::before\{[^}]*height:54px[^}]*background:var\(--surface\)[^}]*border-bottom:1px solid var\(--line\)",
        rules,
    )


def test_the_breadcrumb_sits_in_the_bar_and_wraps_short_of_the_controls(examined):
    from onetrace_console.frame import TOP_BAR_CSS

    examined(1, "rules")
    #: From 1100 px only: narrower, the room beside the controls is too little, and it keeps its place under the bar.
    wide = re.search(r"@media \(min-width:1100px\)\{(.*?)\n\}", TOP_BAR_CSS, re.S)
    assert wide
    crumbs = re.search(r">main>\.cp>p\.crumbs\[data-section=crumbs\]\{([^}]*)\}", wide.group(1))
    assert crumbs, "the console page's breadcrumb"
    body = crumbs.group(1)
    #: The small sans face: the breadcrumb names places, not identifiers (density A, monospace for identifiers only).
    assert "font-family:var(--font-sans)" in body and "font-size:var(--fs-small)" in body
    assert "max-width:calc(100% - 380px)" in body and "position:relative" in body and "z-index:1" in body


def test_the_folded_sidebar_starts_at_the_top_beside_the_page(examined):
    """From 761 to 1023 px the folded sidebar is still a column beside the page, as tall as it: its one row of brand
    and menu button starts at its top, not halfway down a long page."""
    from onetrace_console.frame import FOLD_CSS

    examined(1, "rules")
    folded = re.search(r"@media \(max-width:1023px\)\{nav\.frame\{([^}]*)\}", FOLD_CSS)
    assert folded and "flex-wrap:wrap" in folded.group(1) and "align-content:flex-start" in folded.group(1)
