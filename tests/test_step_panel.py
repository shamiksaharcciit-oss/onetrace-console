"""The step panel on a run's unsealed page (`step_panel`), under the steps: what changed where the first difference
that matters is, every value read from the two runs' records.

1. Its head: "Step N · <step>" and "What changed at <step>?".
2. Its table, the baseline's value then this run's, each row with its state: the step's own output fields that
   differ (as the card's field line reads them), each model call's request digest and envelope, and the first decode
   step whose chosen token differs, with each run's token.
3. "Not recorded": the levels neither record states, by their names on the call's own compare page.
4. "Recorded and unchanged": what the step's record rests on up to it, each input from outside the run and each store
   read, the same in both runs or not by its recorded digest; each call's envelope; and the model output's first
   divergence. Its note: matching fields don't show that unrecorded ones matched.
5. Where the page holds no pick, or no difference matters, there is no panel.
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


def _panel(demo, run_id: str) -> str:
    from onetrace_console.sealed import _element

    pages, _store, runs = demo
    page = (pages / "runs" / runs[run_id].key / "compared.html").read_text(encoding="utf-8")
    #: The panel shown by default: the step where the first difference that matters is.
    m = re.search(r'<section class="step-panel" data-section="step-panel" id="step-panel-\d+" data-default', page)
    if m is None:
        return ""
    return page[m.start() : _element(page, m.start(), "section")]


def test_its_head_names_the_step_where_the_difference_that_matters_is(demo, examined):
    from onetrace_console import step_panel

    panel = _panel(demo, MISREAD)
    examined(1, "pzz-67's panel")
    assert panel, "no panel"
    assert _text(re.search(r'<p class="eyebrow"[^>]*>.*?</p>', panel, re.S).group(0)) == "Step 3 · propose_payment"
    assert _text(re.search(r"<h2>.*?</h2>", panel, re.S).group(0)) == step_panel.TITLE.format(step="propose_payment")


def test_the_table_holds_the_field_the_request_and_the_first_decode_step(demo, examined):
    from onetrace_console import step_panel

    panel = _panel(demo, MISREAD)
    head = [_text(h) for h in re.findall(r"<th[^>]*>(.*?)</th>", panel, re.S)]
    assert head == [
        step_panel.FIELD,
        f"{step_panel.BASELINE} · {GOOD}",
        f"{step_panel.THIS_RUN} · {MISREAD}",
        step_panel.SAME_OR_DIFFERS,
    ]
    rows = {
        _text(cells[0]): [_text(c) for c in cells[1:]]
        for cells in (
            re.findall(r"<td[^>]*>(.*?)</td>", r, re.S) for r in re.findall(r"<tr data-row=.*?</tr>", panel, re.S)
        )
    }
    examined(len(rows), "rows")
    assert rows["pay_eur"] == ["40.00", "4,000.00", "Differs"]
    assert rows[step_panel.DECODE_STEP.format(n=1)] == ["40", "4", "Differs"]
    assert rows["The request (input.request_digest)"][2] == "Same"
    assert rows["The request (input.request_digest)"][0] == rows["The request (input.request_digest)"][1]
    assert rows["Envelope: model, tokenizer, runtime, settings"][2].startswith("Same")


def test_what_isn_t_recorded_is_said_by_name(demo, examined):
    from onetrace_console import step_panel

    said = _text(re.search(r'<p class="not-recorded"[^>]*>.*?</p>', _panel(demo, MISREAD), re.S).group(0))
    examined(1, "line")
    assert said.startswith(step_panel.NOT_RECORDED)
    for name in ("Seed (sampling.seed)", "Input tokens (input.token_ids_digest)"):
        assert name in said, name


def test_recorded_and_unchanged_names_each_input_and_the_output(demo, examined):
    from onetrace_console import step_panel

    side = re.search(r'<aside class="unchanged" data-section="unchanged">.*?</aside>', _panel(demo, MISREAD), re.S)
    assert side
    items = [_text(li) for li in re.findall(r"<li[^>]*>(.*?)</li>", side.group(0), re.S)]
    examined(len(items), "inputs and output")
    assert _text(re.search(r"<h3>.*?</h3>", side.group(0), re.S).group(0)) == step_panel.UNCHANGED
    #: From outside the run, and from the store, up to this step: the invoice and the memory read, as recorded.
    assert f"invoice: {step_panel.SAME_IN_BOTH}" in items
    assert f"agent-memory.vendor-notes: {step_panel.SAME_IN_BOTH}" in items
    assert items[-1] == step_panel.OUTPUT_DIFFERS.format(n=1)
    assert step_panel.UNRECORDED_NOTE in _text(side.group(0))


def test_no_panel_without_a_pick(demo, examined):
    examined(1, "a baseline's page")
    assert _panel(demo, GOOD) == ""
