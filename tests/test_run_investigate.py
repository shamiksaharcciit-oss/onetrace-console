"""The head of a run's unsealed page (`sealed.COMPARED`), on the built demo (`investigate`, `stopped`).

1. Under the trail: the run's name, "Investigate this run", and the run the page's pick compares it with.
2. Then the picked comparison's finding card, and beside it, for a run stopped at a step by its own rule, "How it was
   stopped": the output the stopping step was fed, its decisions, its outcome and the reason it records, and the
   declared steps that didn't run. Every value in it is read from the run's record; nothing it says is a word the
   record doesn't hold ("contained", "nothing was paid").
3. The card is drawn once on the page: the rest of the run's comparisons stay in their list below.
4. A run that wasn't stopped has no such column; the card spans the row.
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
    """As read: tags gone, spaces closed up, none before a colon an inline tag ends at."""
    return re.sub(r" :", ":", re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", part))).strip())


def _page(demo, run_id: str, name: str = "compared.html") -> str:
    pages, _store, runs = demo
    return (pages / "runs" / runs[run_id].key / name).read_text(encoding="utf-8")


def _section(page: str, tag: str, name: str) -> str:
    from onetrace_console.sealed import _element

    m = re.search(rf'<{tag}\b[^>]*data-section="{name}"', page)
    assert m, name
    return page[m.start() : _element(page, m.start(), tag)]


def test_the_page_opens_on_the_run_and_what_it_is_compared_with(demo, examined):
    from onetrace_console import investigate

    page = _page(demo, MISREAD)
    trail = page.index('<nav class="trail"')
    head = _section(page, "header", "investigate")
    examined(1, "the run's unsealed page")
    #: Right under the trail, before every other part of the page.
    after = page[trail:]
    assert after.index('data-section="investigate"') < after.index('data-section="compared-lead"')
    assert _text(head) == f"{MISREAD} {investigate.TITLE} {investigate.COMPARED_WITH} {GOOD}", _text(head)
    assert f"<h1>{investigate.TITLE}</h1>" in head
    assert page.count("<h1>") == 1


def test_the_card_comes_first_and_beside_it_how_the_run_was_stopped(demo, examined):
    from onetrace_console import stopped

    page = _page(demo, MISREAD)
    lead = _section(page, "div", "lead-pair")
    card = re.search(r'<section class="finding-card".*?</section>', lead, re.S)
    aside = _section(lead, "aside", "stopped")
    examined(1, "the run's lead pair")
    assert card and lead.index(card.group(0)) < lead.index(aside)
    assert page.count('<section class="finding-card"') == 1
    rows = re.findall(r'<li data-stopped="([a-z-]+)">(.*?)</li>', aside, re.S)
    said = {kind: _text(body) for kind, body in rows}
    assert [k for k, _b in rows] == ["fed", "decision", "outcome", "not-run"], rows
    assert said["fed"].startswith(stopped.FED.format(step="pay", source="propose_payment")), said
    assert "pay_eur 4,000.00" in said["fed"]
    assert said["decision"] == f"{stopped.DECISION.format(step='pay')} deny", said
    assert said["outcome"] == (
        f"{stopped.OUTCOME.format(step='pay')} refused: a payment of 4,000.00 EUR is over the approver's limit of"
        " 1,000.00 EUR"
    ), said
    assert said["not-run"] == f"{stopped.NOT_RUN} remember_vendor", said
    whole = _text(aside)
    assert _text(aside).startswith(stopped.TITLE)
    for word in ("contained", "nothing was paid", "Nothing was paid", "Declined"):
        assert word not in whole, word


def test_every_value_beside_the_card_is_one_the_run_s_own_pages_say(demo, examined):
    """Read from the record: the fed output as its stage page shows it, the verdict and the outcome class as the
    Authorization page lists them, the reason as the receipt records it."""
    aside = _section(_page(demo, MISREAD), "aside", "stopped")
    values = re.findall(r'<code data-words="record">([^<]*)</code>', aside)
    pages = " ".join(_text(_page(demo, MISREAD, n)) for n in ("stage-3.html", "authorization.html", "case.html"))
    examined(len(values), "values beside the card")
    assert len(values) >= 5, values
    for v in values:
        assert html.unescape(v) in pages, v


def test_a_run_that_was_not_stopped_has_no_such_column(demo, examined):
    #: P15's memory pair: compared, and not stopped at a step by its own rule.
    page = _page(demo, "pzz-74-langgraph-claim-memory-changed")
    examined(1, "a compared run that wasn't stopped")
    lead = _section(page, "div", "lead-pair")
    assert 'data-section="stopped"' not in lead
    assert 'data-lead="one"' in lead


def test_the_pair_is_two_columns_wide_and_one_on_a_phone(examined):
    from onetrace_console.frame import stylesheet

    sheet = stylesheet().decode("utf-8")
    examined(1, "stylesheet")
    assert ".cp div.lead-pair{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,1fr)" in sheet
    assert "@media (max-width:900px){.cp div.lead-pair{grid-template-columns:minmax(0,1fr)}}" in sheet
    assert ".cp div.lead-pair[data-lead=one]{grid-template-columns:minmax(0,1fr)}" in sheet
