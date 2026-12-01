"""A run's Proof page opens on four questions (`proof_questions`), each answered from what the run's own answers say,
then, for a run stopped at a step by its own rule, how it was stopped (`stopped`).

1. Integrity: the record's state in its integrity line's words. Who signed: "Demo key" where the run is signed with the
   demo key and this console checked it, the signature rung's words otherwise. When: the anchoring rung's words.
   Outcome: "Refused at <step>" and the reason its receipt records, for a stopped run; otherwise its last step and the
   outcome class that step's receipt records.
2. Under the view's tabs, before the check's answers; each card links to the part of the page that answers it.
3. "How it was stopped" follows the cards on a stopped run's Proof, and nowhere on a run that wasn't stopped.
"""

from __future__ import annotations

import html
import re

import pytest

MISREAD, P9_48, P7_41 = (
    "pzz-67-invoice-agent-misread",
    "p9-48-torque-one-bolt-low",
    "p7-41-cold-chain-decision-tampered",
)


@pytest.fixture(scope="module")
def demo(shared_demo):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    return folder / "store" / "pages", store, {r.run_id: r for r in store.runs()}


def _text(part: str) -> str:
    return re.sub(r" ([:,.])", r"\1", re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", part))).strip())


def _proof(demo, run_id: str) -> str:
    pages, _store, runs = demo
    return (pages / "runs" / runs[run_id].key / "proof.html").read_text(encoding="utf-8")


def _cards(page: str) -> dict[str, tuple[str, str, str]]:
    section = re.search(r'<section class="questions" data-section="questions">.*?</section>', page, re.S)
    assert section, "no questions"
    return {
        kind: (_text(label), _text(value), _text(line))
        for kind, label, value, line in re.findall(
            r'<a class="question" data-question="([a-z]+)" href="[^"]*"><p class="q-label">(.*?)</p>'
            r'<p class="q-value">(.*?)</p>(?:<p class="q-line">(.*?)</p>)?</a>',
            section.group(0),
            re.S,
        )
    }


def test_pzz_67_s_four_questions(demo, examined):
    from onetrace_console import proof_questions as pq

    cards = _cards(_proof(demo, MISREAD))
    examined(len(cards), "cards")
    assert list(cards) == ["integrity", "signed", "when", "outcome"]
    assert [c[0] for c in cards.values()] == [pq.LABELS[k] for k in cards]
    assert cards["integrity"][1] == "Records agree"
    assert cards["signed"][1] == pq.DEMO_KEY
    assert cards["when"][1] == "Not anchored"
    assert cards["outcome"][1] == "Refused at pay"
    assert cards["outcome"][2] == "a payment of 4,000.00 EUR is over the approver's limit of 1,000.00 EUR"


def test_a_run_that_was_not_stopped_says_its_last_step_and_its_outcome(demo, examined):
    from onetrace_console.stage_pages import _stage_name, _steps

    _pages, store, runs = demo
    run = runs[P9_48]
    cards = _cards(_proof(demo, P9_48))
    last = _steps(run, store)[-1]["receipt"]
    examined(1, "a run that ran to its end")
    assert cards["outcome"][1] == f"{_stage_name(last)}: {last['outcome']['class']}"
    assert 'data-section="stopped"' not in _proof(demo, P9_48)


def test_the_cards_sit_under_the_tabs_and_how_it_was_stopped_follows(demo, examined):
    pages, _store, runs = demo
    page = _proof(demo, MISREAD)
    at = page.index('data-section="questions"')
    assert page.index('data-section="views"') < at
    assert at < page.index('data-section="stopped"') < page.index('data-section="checked"')
    #: Each card links where the run's pages answer it: its integrity line and steps, its receipt's seals.
    links = re.findall(r'<a class="question" data-question="[a-z]+" href="([a-z]+\.html)#([a-z-]+)"', page)
    examined(len(links), "card links")
    assert len(links) == 4
    for target, anchor in links:
        assert f'id="{anchor}"' in (pages / "runs" / runs[MISREAD].key / target).read_text(encoding="utf-8"), anchor


def test_a_contradicting_run_says_so_first(demo, examined):
    cards = _cards(_proof(demo, P7_41))
    examined(1, "p7-41's Proof")
    assert cards["integrity"][1] == "Contradicts its record"
