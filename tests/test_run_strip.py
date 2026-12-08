"""The run's steps in order on its unsealed page (`run_strip`), under the finding card: "Follow the execution".

1. Each declared step, in order: its number, its name and its state against the run the page's pick compares it
   with, each linked to its panel below where both runs hold the step.
2. A step's state is read from the comparison and the run's own record: "Noise only" where it differs only in fields
   its pipeline marks noise; "First difference" where the first difference that matters is; "Differs" after it;
   "Same"; "Stopped by policy" where the step's own receipt records it refused; "Did not run" for a declared step
   the run holds no receipt for.
3. A legend says what each look means. Where the page holds no pick, there is no strip.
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


def _page(demo, run_id: str) -> str:
    pages, _store, runs = demo
    return (pages / "runs" / runs[run_id].key / "compared.html").read_text(encoding="utf-8")


def _strip(page: str) -> str:
    from onetrace_console.sealed import _element

    m = re.search(r'<section class="run-strip" data-section="run-strip"', page)
    assert m, "no strip"
    return page[m.start() : _element(page, m.start(), "section")]


def test_pzz_67_s_steps_each_with_its_state(demo, examined):
    from onetrace_console import run_strip

    strip = _strip(_page(demo, MISREAD))
    steps = re.findall(
        r'<li data-step-state="([a-z-]+)">(?:<a href="([^"]+)">)?(?:<span class="first-tag">[^<]*</span>)?<span class="step-dot" data-icon="[a-z-]+"><svg [^>]*>.*?</svg></span>'
        r'<span class="step-n">([^<]*)</span> <code class="step-name">([^<]*)</code> '
        r'<span class="pill [a-z]+" data-chip="[^"]+"[^>]*>([^<]*)</span>',
        strip,
    )
    examined(len(steps), "steps of pzz-67")
    assert [(st, href, n, name, html.unescape(w)) for st, href, n, name, w in steps] == [
        ("noise-only", "#step-panel-1", "Step 1", "read_invoice", "Noise only"),
        ("same", "#step-panel-2", "Step 2", "recall_vendor", "Same"),
        ("first", "#step-panel-3", "Step 3", "propose_payment", "First difference"),
        ("refused", "#step-panel-4", "Step 4", "pay", "Stopped by policy"),
        ("not-run", "", "Step 5", "remember_vendor", "Did not run"),
    ]
    assert html.unescape(re.search(r"<h2>([^<]*)</h2>", strip).group(1)) == run_strip.TITLE == "Follow the execution"


def test_the_strip_follows_the_card_and_carries_its_legend(demo, examined):
    from onetrace_console import run_strip

    page = _page(demo, MISREAD)
    strip = _strip(page)
    examined(1, "the run's page")
    assert page.index('data-section="lead-pair"') < page.index('data-section="run-strip"')
    assert page.index('data-section="run-strip"') < page.index('data-section="compared-lead"')
    legend = re.findall(r'<li data-legend="([a-z]+)">([^<]*)</li>', strip)
    assert [k for k, _w in legend] == ["same", "differs", "stopped", "quiet"]
    assert [html.unescape(w) for _k, w in legend] == list(run_strip.LEGEND.values())


def test_no_strip_where_the_page_holds_no_pick(demo, examined):
    examined(1, "a baseline's page")
    assert 'data-section="run-strip"' not in _page(demo, GOOD)


def test_the_strip_is_a_row_and_wraps_on_a_phone(examined):
    from onetrace_console.frame import stylesheet
    from onetrace_console.run_strip import CSS

    sheet = stylesheet().decode("utf-8")
    examined(1, "stylesheet")
    assert CSS in sheet
    assert ".cp ol.run-steps{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(0,1fr)" in CSS
