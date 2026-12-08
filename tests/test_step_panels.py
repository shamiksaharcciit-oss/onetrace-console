"""Every step's panel on a run's unsealed page (`step_panel`), and a memory read's lineage in it (the step memory screen).

1. One panel a step the run holds, each under its own id; the step where the first difference that matters is shows
   by default, any other when its step in the run's steps is picked (its link is the panel's id). No script.
2. Each panel links to its step's own page.
3. A step that read a store: a row each for the store and the value's digest, the baseline's then this run's, and
   "Other runs that wrote what this step read" (the step page's words: equality, never "came from"): this step's read, then each earlier write of an equal value, hop by hop, each with
   its flags as short chips (their whole words kept as the chip's title), and the note that a flag is a reason to
   look. pzz-67's step 2: pzz-66's and pzz-65's writes, both one hop away (the record links them by equal digest
   alone), each flagged as the rule flags it.
"""

from __future__ import annotations

import html
import re

import pytest

MISREAD = "pzz-67-invoice-agent-misread"


@pytest.fixture(scope="module")
def page(shared_demo):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    run = next(r for r in store.runs() if r.run_id == MISREAD)
    return (folder / "store" / "pages" / "runs" / run.key / "compared.html").read_text(encoding="utf-8")


def _text(part: str) -> str:
    return re.sub(r" ([:,.?])", r"\1", re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", part))).strip())


def _panel(page: str, n: str) -> str:
    from onetrace_console.sealed import _element

    m = re.search(rf'<section class="step-panel" data-section="step-panel" id="step-panel-{n}"', page)
    assert m, f"no panel {n}"
    return page[m.start() : _element(page, m.start(), "section")]


def test_a_panel_a_step_the_first_that_matters_shown_by_default(page, examined):
    ids = re.findall(r'<section class="step-panel" data-section="step-panel" id="step-panel-(\d+)"([^>]*)>', page)
    examined(len(ids), "panels")
    assert [n for n, _a in ids] == ["1", "2", "3", "4"]
    assert [n for n, attrs in ids if "data-default" in attrs] == ["3"]
    strip = re.search(r'<ol class="run-steps">.*?</ol>', page, re.S).group(0)
    assert re.findall(r'<a href="(#step-panel-\d+)">', strip) == [f"#step-panel-{n}" for n in "1234"]
    for n in "1234":
        assert f'<a href="stage-{n}.html" data-step-panel="open">' in _panel(page, n), n


def test_no_script_shows_the_picked_panel(examined):
    from onetrace_console.step_panel import CSS

    examined(1, "rules")
    assert ".cp .step-panels>section.step-panel:not([data-default]):not(:target){display:none}" in CSS
    assert (
        ".cp .step-panels:has(>section.step-panel:target)>section.step-panel[data-default]:not(:target){display:none}"
        in CSS
    )


def test_step_2_s_memory_read_and_where_its_value_came_from(page, examined):
    from onetrace_console import memory_lineage as ml
    from onetrace_console import step_panel as sp

    panel = _panel(page, "2")
    rows = {
        _text(cells[0]): [_text(c) for c in cells[1:]]
        for cells in (
            re.findall(r"<td[^>]*>(.*?)</td>", r, re.S) for r in re.findall(r"<tr data-row=.*?</tr>", panel, re.S)
        )
    }
    assert rows[sp.STORE] == ["agent-memory.vendor-notes", "agent-memory.vendor-notes", "Same"]
    assert rows[sp.VALUE_DIGEST][2] == "Same" and rows[sp.VALUE_DIGEST][0] == rows[sp.VALUE_DIGEST][1]
    box = re.search(r'<div class="came-from" data-section="came-from">.*?</div></div>', panel, re.S)
    assert box, panel[-800:]
    items = re.findall(r'<li data-hop="(\d)"[^>]*>(.*?)</li>', box.group(0), re.S)
    examined(len(items), "lineage rows")
    said = [(hop, _text(body)) for hop, body in items]
    assert said[0][0] == "0" and said[0][1].startswith(f"{MISREAD} · recall_vendor") and sp.THIS_STEP in said[0][1]
    writers = [(hop, body) for hop, body in said[1:]]
    #: Both at one hop: the record links a read to a write by equal digest alone, so which write it followed isn't
    #: recorded; listed as the index lists them.
    assert sorted(b.split(" · ")[0] for _h, b in writers) == [
        "pzz-65-invoice-agent-permit-other-amount",
        "pzz-66-invoice-agent-good",
    ]
    assert {h for h, _b in writers} == {"1"}
    chips = re.findall(
        r'<span class="pill [a-z]+" data-flag="[a-z-]+" title="([^"]*)"[^>]*>([^<]*)</span>', box.group(0)
    )
    words = {html.unescape(t): html.unescape(w) for t, w in chips}
    assert words[ml.AFTER_UNTRUSTED] == sp.FLAG_CHIPS[ml.AFTER_UNTRUSTED]
    assert words[ml.WRITTEN_BY_UNHELD] == sp.FLAG_CHIPS[ml.WRITTEN_BY_UNHELD]
    assert sp.CAME_FROM_NOTE in _text(box.group(0))
