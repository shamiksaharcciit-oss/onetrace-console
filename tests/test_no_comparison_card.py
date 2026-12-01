"""A run with no earlier run of its pipeline: "What changed?" is one short card (the hard-case screen with no baseline).

1. A small tag, "From the record · no comparison", then the line naming its pipeline: "No earlier run of <pipeline>,
   so there is nothing to compare this run with." The pipeline's label is the run index's.
2. Its "same inputs" search stays, where its first step records an input of its own.
3. The card is a short one: its look says it holds one line.
"""

from __future__ import annotations

import html
import re

import pytest

P9_46 = "p9-46-torque-baseline"


@pytest.fixture(scope="module")
def demo(shared_demo):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    return folder / "store" / "pages", store, {r.run_id: r for r in store.runs()}


def _text(part: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", part))).strip()


def test_p9_46_s_card_names_its_pipeline(demo, examined):
    from onetrace_console import what_changed
    from onetrace_console.verdicts import pipeline_of

    pages, store, runs = demo
    run = runs[P9_46]
    page = (pages / "runs" / run.key / "case.html").read_text(encoding="utf-8")
    section = re.search(r'<section data-section="what-changed" class="what-changed[^"]*".*?</section>', page, re.S)
    examined(1, "p9-46's card")
    assert section and 'class="what-changed none"' in section.group(0)
    tag = re.search(r'<p class="none-tag" data-what-changed="tag">(.*?)</p>', section.group(0))
    assert tag and _text(tag.group(1)) == what_changed.NONE_TAG == "From the record · no comparison"
    line = re.search(r'<p data-what-changed="none">(.*?)</p>', section.group(0))
    label = pipeline_of(run, store).label
    assert line and _text(line.group(1)) == what_changed.NO_EARLIER_IN.format(pipeline=label)
    assert _text(line.group(1)) == f"No earlier run of {label}, so there is nothing to compare this run with."


def test_every_run_with_no_earlier_run_says_so_in_one_card(demo, examined):
    from onetrace_console import what_changed

    pages, store, runs = demo
    checked = 0
    for run in runs.values():
        if what_changed.choose(run, store, public=True) is not None:
            continue
        page = (pages / "runs" / run.key / "case.html").read_text(encoding="utf-8")
        if 'data-what-changed="contradicts"' in page:
            continue
        assert 'data-what-changed="none"' in page and 'data-what-changed="tag"' in page, run.run_id
        checked += 1
    examined(checked, "runs with no earlier run")
    assert checked >= 3


def test_the_card_is_a_short_one(examined):
    from onetrace_console.frame import stylesheet

    sheet = stylesheet().decode("utf-8")
    examined(1, "stylesheet")
    assert re.search(r"\.shell \.page>section\.what-changed\.none\{[^}]*padding:10px 16px", sheet)
    assert re.search(r"\.none-tag\{[^}]*text-transform:uppercase", sheet)
