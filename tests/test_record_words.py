"""Four wordings on matched screens, in the record's own words (screens 03 and 28), on the built demo.

1. A setting neither record states is "not recorded in either run", never "not recorded in neither run".
2. "Action authorized, effect confirmed" quotes each of onetrace-verify's decision rows whole, its result and its name
   in one quotation: never the result alone, then the name.
3. A step a run stopped at by a decision it cites is "Stopped by policy", with "at <step>" beside the chip, and its
   reason "refused — <reason>", the outcome class its receipt records, never "Declined".
4. The Authorization page's result cell says "Couldn't check", capitalised as the console's other states are.
"""

from __future__ import annotations

import html
import re

import pytest

MISREAD = "pzz-67-invoice-agent-misread"


@pytest.fixture(scope="module")
def demo(shared_demo):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    return folder / "store" / "pages", store, {r.run_id: r for r in store.runs()}


def _all(pages) -> dict[str, str]:
    return {p.relative_to(pages).as_posix(): p.read_text(encoding="utf-8") for p in pages.rglob("*.html")}


def test_a_setting_neither_record_states_is_not_recorded_in_either_run(demo, examined):
    pages, _store, runs = demo
    every = _all(pages)
    examined(len(every), "pages")
    assert not [rel for rel, page in every.items() if "in neither run" in page]
    page = (pages / "runs" / runs[MISREAD].key / "compared.html").read_text(encoding="utf-8")
    assert "not recorded in either run" in page


def test_each_decision_row_is_quoted_whole(demo, examined):
    pages, _store, runs = demo
    every = _all(pages)
    quotes = [q for page in every.values() for q in re.findall(r'<q data-words="check">([^<]*)</q>', page)]
    examined(len(quotes), "quoted check rows")
    assert not [q for q in quotes if q.strip() in ("PASS", "FAIL", "NOT-RUN")], "a result quoted alone"
    case = (pages / "runs" / runs[MISREAD].key / "case.html").read_text(encoding="utf-8")
    assert '<q data-words="check">NOT-RUN decisions: a step that acted cites a permitting decision</q>' in case


def test_a_step_a_run_stopped_at_is_refused_as_its_receipt_says(demo, examined):
    pages, _store, runs = demo
    every = _all(pages)
    examined(len(every), "pages")
    said = {rel: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page))) for rel, page in every.items()}
    assert not [rel for rel, text in said.items() if "Declined at " in text or "declined — " in text]
    case = said[f"runs/{runs[MISREAD].key}/case.html"]
    assert "Stopped by policy at pay" in case
    assert "refused — a payment of 4,000.00 EUR is over the approver's limit of 1,000.00 EUR" in case


def test_the_authorization_page_says_couldn_t_check_capitalised(demo, examined):
    from onetrace_console import authorization_list

    pages, _store, runs = demo
    page = (pages / "authorization.html").read_text(encoding="utf-8")
    cells = re.findall(
        r"<td [^>]*data-result=\"([^\"]*)\">(?:<span class=\"pill [a-z]+\"[^>]*>)?([^<]*)(?:</span>)?</td>", page
    )
    examined(len(cells), "result cells")
    assert authorization_list.COULDNT == "Couldn't check"
    assert ("Couldn&#x27;t check", "Couldn&#x27;t check") in cells
    assert not [c for c in cells if c[1] == "couldn&#x27;t check"]
