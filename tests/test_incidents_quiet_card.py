"""The Incidents page (screen 26): the rules that raised nothing in one card, and each incident's Open as a link.

1. One card, "Rules that raised nothing": a row per rule that raised nothing, its id linked to the rule's own list, a
   short phrase (the rule's words), and a chip "0 of N", N the stored count the rule reads. No rule that raised nothing
   keeps a card of its own; each rule that raised something keeps its own.
2. Each incident's "Open" is a link, as drawn, not a filled button; still named for a screen reader by its run.
"""

from __future__ import annotations

import html
import re


def _text(part: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", part)).split())


def test_the_rules_that_raised_nothing_share_one_card(shared_demo, examined):
    from onetrace_console import incident_pages
    from onetrace_console.incidents import SHOWN_RULES, by_rule, derive
    from onetrace_console.store import Store

    store = Store(shared_demo["folder"] / "store" / "store")
    page = (shared_demo["folder"] / "store" / "pages" / "incidents.html").read_text(encoding="utf-8")
    grouped = by_rule(derive(store))
    quiet = [r for r in SHOWN_RULES if not grouped[r.id]]
    loud = [r for r in SHOWN_RULES if grouped[r.id]]
    cards = re.findall(r'<section class="quiet-rules" data-section="quiet-rules">.*?</section>', page, re.S)
    examined(len(quiet), "rules that raised nothing")
    assert quiet and len(cards) == 1, len(cards)
    card = cards[0]
    assert _text(re.search(r"<h2>(.*?)</h2>", card, re.S).group(1)) == incident_pages.QUIET_HEAD
    rows = re.findall(r'<li data-group="([^"]+)">(.*?)</li>', card, re.S)
    assert [k for k, _ in rows] == [r.id for r in quiet]
    total = len(store.runs())
    for rule, (_k, row) in zip(quiet, rows, strict=True):
        assert f'href="{incident_pages.rule_href(rule.id)}"' in row and f"<code>{rule.id}</code>" in row, row
        #: A count, not a verdict: a plain label.
        assert re.search(rf'<span class="plain-label" data-quiet="quiet">0 of {total}</span>', row), row
    for rule in quiet:
        assert f'<section data-group="{rule.id}">' not in page, rule.id
    for rule in loud:
        assert f'<section data-group="{rule.id}">' in page, rule.id
    assert 'data-section="none"' not in page


def test_each_incident_s_open_is_a_link(shared_demo, examined):
    page = (shared_demo["folder"] / "store" / "pages" / "incidents.html").read_text(encoding="utf-8")
    opens = re.findall(r"<a ([^>]*)>Open</a>", page)
    examined(len(opens), "Open links")
    assert opens
    for attrs in opens:
        assert 'class="open-link"' in attrs and "btn-" not in attrs and 'aria-label="Open ' in attrs, attrs
