"""The first run to leave the reference, headed as its screen draws it (`bisect_page`).

1. The pipeline's head, as on its Runs tab: "Pipeline" in small capitals, the pipeline as the title, and the short
   grey line "N runs declaring these steps, oldest first as this console received them."
2. Over the answer, the finding's tag "From the record · no AI summary" (the finding card's own words).
3. "What this page does not say" right under the answer, as a card, once.
4. The line that says the record shows what was verified at the time, before the line that says when the page was
   made.
"""

from __future__ import annotations

import html
import re

import pytest


@pytest.fixture(scope="module")
def page(shared_demo):
    return (shared_demo["folder"] / "store" / "pages" / "bisect-p12.html").read_text(encoding="utf-8")


def test_the_pipeline_s_head(page, examined):
    from onetrace_console import pipeline_pages as pp

    examined(1, "P12's page")
    head = re.search(r'<p class="eyebrow" data-eyebrow="pipelines">([^<]*)</p>\s*<h1>(.*?)</h1>', page, re.S)
    assert head and head.group(1) == pp.EYEBROW
    assert html.unescape(re.sub(r"<[^>]+>", "", head.group(2))).startswith("P12")
    sub = re.search(r'<p class="sub" data-section="what-runs">([^<]*)</p>', page)
    assert sub and html.unescape(sub.group(1)) == pp.SUBTITLE.format(n=4, s="s")


def test_the_finding_s_tag_then_its_answer_then_what_it_does_not_say(page, examined):
    from onetrace_console.finding_card import TAG
    from onetrace_console.page_head import TRUTH

    examined(1, "P12's page")
    tag = re.search(r'<p class="finding-tag" data-section="finding-tag">([^<]*)</p>', page)
    assert tag and html.unescape(tag.group(1)) == TAG
    assert page.count('data-section="bisect-non-claims"') == 1
    order = [
        page.index(x)
        for x in ('data-section="finding-tag"', 'data-section="bisect-non-claims"', 'data-section="bisect-steps"')
    ]
    assert order == sorted(order)
    truth = re.search(r'<p class="note" data-section="truth">([^<]*)</p>', page)
    assert truth and html.unescape(truth.group(1)) == TRUTH
    assert page.index('data-section="truth"') < page.index("Generated ")
