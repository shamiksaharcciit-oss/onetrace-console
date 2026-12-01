"""A pipeline's page, what screen 22 doesn't draw folded under one heading (`full_record`), as its Memory tab folds its
cards: the row of links to the pipeline's other pages, and "Compare two runs" (a public console's form, or a local
console's), each in its own closed fold, its heading the summary, after the runs and before the page's closing line.
Nothing is removed: every link still on the page.
"""

from __future__ import annotations

import html
import re


def _text(part: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", part)).split())


def test_the_pipeline_page_folds_its_links_and_its_compare_form(shared_demo, examined):
    from onetrace_console import full_record, pipeline_pages
    from onetrace_console.sealed import _element

    page = (shared_demo["folder"] / "store" / "pages" / "pipeline-p12.html").read_text(encoding="utf-8")
    m = re.search(r'<section class="full-record" data-section="full-record">', page)
    assert m, "no full record on P12's page"
    record = page[m.start() : _element(page, m.start(), "section")]
    assert _text(re.search(r"<h2>(.*?)</h2>", record, re.S).group(1)) == full_record.PIPELINE_HEAD
    parts = re.findall(r'<details class="record-part" data-part="([a-z-]+)"><summary>(.*?)</summary>', record, re.S)
    examined(len(parts), "folded parts")
    assert [(k, _text(s)) for k, s in parts] == [
        ("compare", pipeline_pages.LINKS_HEAD),
        ("visitor-compare", "Compare two of its runs"),
    ]
    rest = page.replace(record, "")
    assert 'data-section="compare"' not in rest and 'data-section="visitor-compare"' not in rest
    for link in ("compare", "drift", "bisect", "noise", "fields"):
        assert f'data-link="{link}"' in record, link
    assert page.index('data-section="runs"') < m.start() < page.index('data-section="truth"')
    assert set(pipeline_pages.FOLDED) == {"compare", "visitor-compare", "local-compare"}
