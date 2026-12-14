"""The record page's layout (`record_layout`): its sections moved whole, none lost, none said twice.

1. On every run of the demo whose record holds up: each section the page draws is drawn once, with what the check says on the
   left of the lead, the evidence on its right, and what can be done with the run side by side under the steps.
2. Each declared stage the record holds no step for is drawn once, "No step recorded", never as missing or not run.
3. A record that does not hold up keeps its own order: no lead, its red card first.
"""

from __future__ import annotations

import re

import pytest

from onetrace_console import record_layout


@pytest.fixture(scope="module")
def cases(shared_demo):
    from onetrace_console.store import Store
    from tests.test_checks import _require_installed

    _require_installed()
    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    pages = folder / "store" / "pages" / "runs"
    return [(r, (pages / r.key / "case.html").read_text(encoding="utf-8")) for r in store.runs()], store


def test_the_lead_the_steps_and_the_actions(cases, examined):
    held = [(r, p) for r, p in cases[0] if 'class="record-lead"' in p]
    examined(len(held), "record pages laid out")
    assert len(held) > 40
    for run, page in held:
        names = re.findall(r'<(?:section|div|p) [^>]*data-section="([a-z-]+)"', page)
        for name in (*record_layout.SAID, *record_layout.EVIDENCE, *record_layout.ACTIONS, "graph", "timeline"):
            assert names.count(name) <= 1, (run.run_id, name)
        assert page.count('class="strip') <= 1, run.run_id
        lead, steps = page.index('class="record-lead"'), page.index('<section data-section="timeline"')
        assert lead < page.index('data-section="ladder"') < steps, run.run_id
        #: A public console draws no action; where one is drawn, it is under the steps.
        assert steps < page.index('class="full-record"'), run.run_id
        if 'class="record-actions"' in page:
            assert steps < page.index('class="record-actions"') < page.index('class="full-record"'), run.run_id


def test_a_stage_with_no_step_is_said_once_and_only_where_the_record_holds_none(cases, examined):
    seen = 0
    for run, page in cases[0]:
        said = re.findall(r'<ul class="plain no-step"[^>]*>(.*?)</ul>', page, re.S)
        if 'class="record-lead"' not in page:
            assert not said, run.run_id
            continue
        named = re.findall(
            r'<li><span class="mono" data-words="record">([^<]+)</span><span>([^<]+)</span></li>', "".join(said)
        )
        assert len(named) == run.stage_count - run.delivered_stages, (run.run_id, named)
        assert {w for _n, w in named} <= {record_layout.NO_STEP}
        seen += len(named)
    examined(seen, "stages with no step")
    assert seen


def test_a_record_that_does_not_hold_up_keeps_its_own_order(cases, examined):
    red = [(r, p) for r, p in cases[0] if 'data-section="red-finding"' in p]
    examined(len(red), "red record pages")
    assert red and all('class="record-lead"' not in p and 'class="record-actions"' not in p for _r, p in red)


def test_a_page_with_no_evidence_is_left_as_it_is(examined):
    examined(1, "page")
    page = '<main><p data-section="integrity">x</p></main>'
    assert record_layout.arrange(page, ("a",)) == page


def test_what_can_be_done_with_the_run_stands_side_by_side_under_the_steps(examined):
    examined(1, "page")
    part = '<section data-section="{0}">{0}</section>'.format
    names = ("integrity", "what-changed", "ladder", "graph", "timeline", "expectations-after", "benchmark")
    page = record_layout.arrange("<main>" + "".join(map(part, names)) + '<p data-section="limit">l</p></main>')
    boxes = re.search(r'<div class="record-actions">(.*?)<p data-section="limit">', page, re.S).group(1)
    assert re.findall(r'data-section="([a-z-]+)"', boxes) == ["expectations-after", "benchmark"]
    assert page.index(part("timeline")) < page.index('class="record-actions"')
    assert all(page.count(part(n)) == 1 for n in names)
