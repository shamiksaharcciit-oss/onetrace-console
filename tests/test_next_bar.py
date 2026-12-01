"""The Next bar and the limit line on a run's unsealed page (`next_bar`).

1. Where a model call at the step where the first difference that matters is diverges: "Next: see what the model
   recorded", the decode step and each run's token there as recorded, and a link to the call's compare page.
2. Where the step has no model call that diverges: "Next: see what the step recorded", and a link to its page.
3. Under the step panel, before the page's unsealed parts; none where the page holds no pick.
4. The page ends with the record's own limit, the viewer's sentence (`case.limit`), above the generated line.
"""

from __future__ import annotations

import html
import re

import pytest

GOOD, MISREAD = "pzz-66-invoice-agent-good", "pzz-67-invoice-agent-misread"


@pytest.fixture(scope="module")
def demo(shared_demo):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    return folder / "store" / "pages", store, {r.run_id: r for r in store.runs()}


def _text(part: str) -> str:
    return re.sub(r" ([:,.?])", r"\1", re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", part))).strip())


def _page(demo, run) -> str:
    pages, _store, _runs = demo
    return (pages / "runs" / run.key / "compared.html").read_text(encoding="utf-8")


def _bar(page: str) -> str:
    m = re.search(r'<section class="next-bar" data-section="next-bar">.*?</section>', page, re.S)
    return m.group(0) if m else ""


def test_pzz_67_s_bar_says_the_decode_step_and_links_the_call(demo, examined):
    from onetrace_console import next_bar

    _pages, _store, runs = demo
    bar = _bar(_page(demo, runs[MISREAD]))
    examined(1, "pzz-67's bar")
    assert bar
    assert _text(re.search(r"<h2>.*?</h2>", bar, re.S).group(0)) == next_bar.MODEL_TITLE
    assert _text(re.search(r'<p class="next-line">.*?</p>', bar, re.S).group(0)) == next_bar.MODEL_LINE.format(
        n=1, a="40", b="4"
    )
    link = re.search(r'<a class="next-go" href="([^"]+)">([^<]*)</a>', bar)
    assert link and (link.group(1), html.unescape(link.group(2))) == ("call-3-compare.html", next_bar.MODEL_GO)


def test_a_step_with_no_diverging_call_links_its_own_page(demo, examined):
    from onetrace_console import next_bar

    _pages, store, runs = demo
    checked = 0
    for run in runs.values():
        bar = _bar(_page(demo, run)) if (_pages / "runs" / run.key / "compared.html").is_file() else ""
        link = re.search(r'<a class="next-go" href="([^"]+)">([^<]*)</a>', bar)
        if not link or not link.group(1).startswith("stage-"):
            continue
        assert _text(re.search(r"<h2>.*?</h2>", bar, re.S).group(0)) == next_bar.STEP_TITLE
        assert html.unescape(link.group(2)) == next_bar.STEP_GO and re.fullmatch(r"stage-\d+\.html", link.group(1))
        checked += 1
    examined(checked, "bars linking a step's page")
    assert checked >= 1


def test_the_bar_follows_the_panel_and_none_without_a_pick(demo, examined):
    _pages, _store, runs = demo
    page = _page(demo, runs[MISREAD])
    examined(2, "pages")
    assert page.index('data-section="step-panel"') < page.index('data-section="next-bar"')
    assert page.index('data-section="next-bar"') < page.index('data-section="compared-lead"')
    assert _bar(_page(demo, runs[GOOD])) == ""


def test_the_page_ends_with_the_record_s_limit(demo, examined):
    from onetrace_console.viewer.sentences import template

    _pages, _store, runs = demo
    page = _page(demo, runs[MISREAD])
    examined(1, "page")
    limit = re.search(r'<p class="limit" data-section="limit">(.*?)</p>', page, re.S)
    assert limit and _text(limit.group(1)) == template("case.limit")
    assert page.index('data-section="limit"') < page.index("Generated ")
