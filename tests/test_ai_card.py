"""The Investigate page's AI reading card (`ai_card`), as screen 03 draws it.

1. On the public demo's Investigate page: one card, after the step's panels and before the Next bar, tagged as not
   part of the record; its chip "Explain: not set up" and the line the comparison page says on a public console;
   no button, no link, no form.
2. On a local console: the chip is Explain's state as the Settings page and the gear say it, and the card links to
   Explain's page in the Settings page's own words; before a model is picked, it says nothing is sent without a click.
"""

from __future__ import annotations

import html
import re

import pytest


def _text(part: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", part)).split())


@pytest.fixture(scope="module")
def compared(shared_demo):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    run = next(r for r in store.runs() if r.run_id == "pzz-67-invoice-agent-misread")
    return (folder / "store" / "pages" / "runs" / run.key / "compared.html").read_text(encoding="utf-8")


def test_the_public_card_says_explain_is_not_set_up_and_offers_nothing(compared, examined):
    from onetrace_console import ai_card
    from onetrace_console.explain import NOT_SET_UP_DEMO

    cards = re.findall(r'<section class="ai-card" data-section="ai-card">.*?</section>', compared, re.S)
    examined(len(cards), "AI reading cards")
    assert len(cards) == 1
    card = cards[0]
    assert _text(card) == f"{ai_card.TAG} {ai_card.NOT_SET_UP} {NOT_SET_UP_DEMO}"
    assert not re.search(r"<(a|button|form|input)\b", card)
    assert compared.rindex('class="step-panel') < compared.index('data-section="ai-card"')
    assert compared.index('data-section="ai-card"') < compared.index('data-section="next-bar"')


def test_a_local_card_says_the_settings_state_and_links_to_explain(store, examined):
    from onetrace_console import ai_card
    from onetrace_console.settings_menu import explain_row
    from onetrace_console.settings_page import CARDS

    row = explain_row(store)
    card = ai_card.html(store, public=False)
    examined(1, "local card")
    assert f'data-ai="state">{html.escape(row.words, quote=False)}</span>' in card
    link = re.search(r'<a class="btn-secondary" href="([^"]+)">([^<]+)</a>', card)
    assert link and html.unescape(link.group(1)) == row.href
    words = CARDS["explain"][2][0 if row.state == "off" else 1]
    assert html.unescape(link.group(2)) == words
    if row.state == "off":
        assert ai_card.OFF_LINE in html.unescape(card)
