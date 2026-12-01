"""A pipeline's page heads and ends as the Pipeline screen draws it (`pipeline_pages`, `page_head`).

1. "Pipeline" in small capitals with the sidebar's Pipelines icon over the title.
2. Under the title, one short grey line: "N runs declaring these steps, oldest first as this console received them."
   (steps: the console's word for a declared stage).
3. Its tabs name the fourth "First to leave the reference".
4. Under the page, before the line that says when it was made, the line that says the record shows what was verified
   at the time, not what was ultimately true. The Authorization page ends the same way.
"""

from __future__ import annotations

import html
import re

import pytest


@pytest.fixture(scope="module")
def pages(shared_demo):
    return shared_demo["folder"] / "store" / "pages"


def test_an_eyebrow_and_a_short_grey_subtitle(pages, examined):
    from onetrace_console import pipeline_pages as pp

    page = (pages / "pipeline-p12.html").read_text(encoding="utf-8")
    examined(1, "P12's page")
    eyebrow = re.search(r'<p class="eyebrow" data-eyebrow="pipelines">([^<]*)</p>\s*<h1>', page)
    assert eyebrow and eyebrow.group(1) == pp.EYEBROW
    sub = re.search(r'<p class="sub" data-section="what">([^<]*)</p>', page)
    assert (
        sub
        and html.unescape(sub.group(1)) == "4 runs declaring these steps, oldest first as this console received them."
    )


def test_the_fourth_tab_is_first_to_leave_the_reference(pages, examined):
    page = (pages / "pipeline-p12.html").read_text(encoding="utf-8")
    tabs = re.findall(r'data-pipeline-tab="([^"]+)"', page)
    examined(len(tabs), "tabs")
    assert "First to leave the reference" in tabs and "First run to leave the reference" not in tabs


def test_the_truth_line_ends_the_pipeline_and_authorization_pages(pages, examined):
    from onetrace_console.page_head import TRUTH

    seen = 0
    for name in ("pipeline-p12.html", "authorization.html"):
        page = (pages / name).read_text(encoding="utf-8")
        line = re.search(r'<p class="note" data-section="truth">([^<]*)</p>', page)
        assert line and html.unescape(line.group(1)) == TRUTH, name
        assert page.index('data-section="truth"') < page.index("Generated "), name
        seen += 1
    examined(seen, "pages")


def test_each_icon_eyebrow_is_drawn_by_the_stylesheet(examined):
    from onetrace_console.frame import ICONS, stylesheet

    sheet = stylesheet().decode("utf-8")
    examined(len(ICONS), "icons")
    for name in ICONS.values():
        assert f".cp p.eyebrow[data-eyebrow={name}]::before{{-webkit-mask:url(/static/icons/{name}.svg)" in sheet
