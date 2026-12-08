"""A step's page opens as the step detail's design draws it: an eyebrow naming the run and the step's place, a line
saying what the page holds, the parts as tabs, and the step's facts as one table.

1. The eyebrow: the run as every page names it (its id, then its short key), then "step N of M"; the sub line names
   the parts.
2. The tabs, in their order: Inputs and outputs · Store data · Spans · Steps inside · In other runs, each only where
   the page holds that part, each a link to it on the page.
3. The first part's table, one row each: Instrument · Configuration fingerprint · Kind of step · Agent · Against the
   baseline, the last a chip from the chip glossary's table (Same or Differs) with the run compared beside it, never
   inside it.
"""

from __future__ import annotations

import re

import pytest

from onetrace_console import chips, stage_pages
from onetrace_console.words import escape

RUN = "pzz-67-invoice-agent-misread"


@pytest.fixture(scope="module")
def page(shared_demo):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    key = next(r.key for r in store.runs() if r.run_id == RUN)
    return (folder / "store" / "pages" / "runs" / key / "stage-2.html").read_text(encoding="utf-8")


def _text(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


def tab_problems(page: str) -> list[str]:
    nav = re.search(r'<nav class="step-tabs" data-section="step-tabs"[^>]*>(.*?)</nav>', page, re.S)
    if not nav:
        return ["no tabs"]
    links = re.findall(r'<a href="#([^"]+)"[^>]*>([^<]+)</a>', nav.group(1))
    out = []
    order = [label for _, label in stage_pages.STEP_TABS]
    labels = [label for _, label in links]
    if labels != [x for x in order if x in labels]:
        out.append(f"the tabs are not in their order: {labels}")
    for target, label in links:
        if f'id="{target}"' not in page:
            out.append(f"{label}: no part on the page")
    return out


def facts_problems(page: str) -> list[str]:
    table = re.search(r'<table data-section="step-facts">(.*?)</table>', page, re.S)
    if not table:
        return ["no table of the step's facts"]
    rows = re.findall(r"<tr[^>]*><th[^>]*>([^<]+)</th><td>(.*?)</td></tr>", table.group(1), re.S)
    out = []
    if [r[0] for r in rows] != list(stage_pages.FACTS):
        out.append(f"the rows are not the table's: {[r[0] for r in rows]}")
    glossary = {chips.chip(c) for c in chips.CHIPS}
    for label, cell in rows:
        for drawn in re.findall(r'<span class="chip".*?</span>', cell, re.S):
            if drawn not in glossary:
                out.append(f"{label}: a chip that is no row of the glossary")
    return out


def test_the_eyebrow_names_the_run_and_the_step_s_place_and_the_sub_line_the_parts(page, examined):
    examined(1, "step page")
    eyebrow = re.search(r'<p class="eyebrow" data-section="step-eyebrow">(.*?)</p>', page, re.S)
    assert eyebrow and re.fullmatch(rf"{RUN} · [0-9a-f]{{12}} · step 2 of \d+", _text(eyebrow.group(1))), eyebrow
    assert f'<p class="sub" data-section="step-sub">{escape(stage_pages.STEP_SUB)}</p>' in page


def test_the_tabs_are_the_parts_the_page_holds_in_their_order(page, examined):
    examined(1, "step page")
    assert tab_problems(page) == []
    labels = re.findall(
        r'<a href="#[^"]+"[^>]*>([^<]+)</a>', page.split('data-section="step-tabs"')[1].split("</nav>")[0]
    )
    assert labels == ["Inputs and outputs", "Store data", "Spans", "In other runs"], labels


def test_the_step_s_facts_are_one_table_its_baseline_a_glossary_chip(page, examined):
    examined(1, "step page")
    assert facts_problems(page) == []
    row = re.search(r"<tr[^>]*><th[^>]*>Against the baseline</th><td>(.*?)</td></tr>", page, re.S).group(1)
    same = next(c for c in chips.CHIPS if c.slug == "same")
    assert row.startswith(chips.chip(same)), row
    assert "pzz-66-invoice-agent-good" in _text(row)


def test_sabotage_a_tab_to_a_part_not_on_the_page_is_named(page):
    broken = page.replace('id="step-store"', 'id="step-gone"', 1)
    assert "Store data: no part on the page" in tab_problems(broken)


def test_sabotage_a_chip_of_the_page_s_own_in_the_table_is_named(page):
    own = '<span class="chip" data-colour="held">Same here</span>'
    broken = re.sub(r"(<th[^>]*>Against the baseline</th><td>)", r"\1" + own, page, count=1)
    assert "Against the baseline: a chip that is no row of the glossary" in facts_problems(broken)
