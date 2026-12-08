"""A run whose record does not hold up, on its "What changed" view, as screen 29 draws it (`red_card`): a red finding
card, then "What the evidence establishes" as its table.

1. The card: red, tagged `TAG`; its headline that the record does not hold up; the plain line the run's head says of
   such a record; and each failing row the run's incidents quote, in the report's own words, with its rule.
2. Under it, the evidence table: each rung said of the record itself (whether its records agree, whether it is
   signed, whether it is anchored) as Proof states it; every rung read from the record's contents says it is not
   shown, as the rest of this view withholds them.
3. A run whose record holds up has neither, and "Proof" keeps its own table as it was.
"""

from __future__ import annotations

import html
import re

import pytest

P7_41 = "p7-41-cold-chain-decision-tampered"
PZZ_67 = "pzz-67-invoice-agent-misread"


def _text(part: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", part)).split())


@pytest.fixture(scope="module")
def pages(shared_demo):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    out = {}
    for run_id in (P7_41, PZZ_67):
        run = next(r for r in store.runs() if r.run_id == run_id)
        for view in ("case.html", "proof.html"):
            out[(run_id, view)] = (folder / "store" / "pages" / "runs" / run.key / view).read_text(encoding="utf-8")
    return out


def _rungs(ladder: str, attr: str = "data-rung") -> dict[str, tuple[str, str]]:
    return {
        k: (s, _text(body))
        for k, s, body in re.findall(rf'<tr {attr}="([^"]+)" data-state="([^"]+)">(.*?)</tr>', ladder, re.S)
    }


def _section(page: str, name: str) -> str:
    from onetrace_console.sealed import _element

    m = re.search(rf'<section [^>]*data-section="{name}"', page)
    assert m, name
    return page[m.start() : _element(page, m.start(), "section")]


def test_the_red_card_quotes_the_failing_row(pages, examined):
    from onetrace_console import red_card
    from onetrace_console.views import RUN_PLAIN

    page = pages[(P7_41, "case.html")]
    examined(page.count('data-section="red-finding"'), "red cards")
    assert page.count('data-section="red-finding"') == 1
    card = _section(page, "red-finding")
    said = _text(card)
    #: The tag, the headline, then the integrity line that stood above the card as a banner, then the card's own words.
    assert said.startswith(f"{red_card.TAG} {red_card.HEADLINE} Contradicts its record:"), said[:200]
    #: One paragraph (screen 29, trimmed): the line and its link to Proof; the plain-words sentence that said the
    #: same stays in the run's head, in its closed fold (`test_red_card_trim`).
    assert "Proof says why" in said and RUN_PLAIN["no"] not in said, said[:600]
    quoted = re.findall(r'<div class="finding-quote" data-rule="([^"]+)">(.*?)</div>', card, re.S)
    assert quoted and quoted[0][0] == "I-CONTRADICTS"
    assert "[FAIL" in html.unescape(quoted[0][1]) and "decision.json" in html.unescape(quoted[0][1])


def test_the_evidence_table_follows_with_what_is_said_of_the_record(pages, examined):
    from onetrace_console import red_card

    page = pages[(P7_41, "case.html")]
    card = _section(page, "red-finding")
    assert 'data-section="ladder"' not in page, "Proof's ladder stays on Proof"
    here = _rungs(_section(card, "red-evidence"), "data-evidence")
    proof = _rungs(_section(pages[(P7_41, "proof.html")], "ladder"))
    examined(len(here), "rungs")
    assert list(here) == list(proof)
    for key, (state, words) in here.items():
        if key in red_card.SAID_OF_RECORD:
            assert (state, words) == proof[key], key
        else:
            assert state == "not-shown" and words.endswith(red_card.NOT_SHOWN), (key, words)


def test_a_record_that_holds_up_has_neither(pages, examined):
    examined(2, "views of pzz-67")
    page = pages[(PZZ_67, "case.html")]
    assert 'data-section="red-finding"' not in page
    assert 'data-state="not-shown"' not in pages[(P7_41, "proof.html")]
