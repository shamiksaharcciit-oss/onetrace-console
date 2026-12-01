"""Screen 29, a record that does not hold up: one red card.

1. The red banner that stood above the card ("Contradicts its record: … Proof says why") is drawn inside the card,
   under its headline, its words and its link to Proof kept; nothing red is left above the card.
2. Inside the card it reads as the card's own line, not as a second banner.
3. A run whose record holds keeps its line above the page, as before.
4. The sealed page's "As at sealing" lines stay before each section drawn from more than the run's own record: they are
   what says which parts were the state at sealing and which are the run's fixed record. The banner, now in the card,
   is labelled with it once, not on a line of its own.
"""

from __future__ import annotations

import html
import re

import pytest

TAMPERED = "p7-41-cold-chain-decision-tampered"
HOLDS = "p9-48-torque-one-bolt-low"


@pytest.fixture(scope="module")
def demo(shared_demo):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    return folder / "store" / "pages", {r.run_id: r for r in store.runs()}


def _page(demo, run_id: str, name: str = "case.html") -> str:
    pages, runs = demo
    return (pages / "runs" / runs[run_id].key / name).read_text(encoding="utf-8")


def _card(page: str) -> tuple[int, int, str]:
    from onetrace_console.sealed import _element

    m = re.search(r'<section class="finding-card red" data-section="red-finding">', page)
    assert m, "no red card"
    end = _element(page, m.start(), "section")
    return m.start(), end, page[m.start() : end]


def _text(fragment: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", fragment)).split())


def test_the_banner_is_inside_the_card_under_its_headline(demo, examined):
    page = _page(demo, TAMPERED)
    start, end, card = _card(page)
    examined(1, "p7-41's What changed")
    banners = [m.start() for m in re.finditer(r'<p data-section="integrity"', page)]
    assert len(banners) == 1, banners
    assert start < banners[0] < end, "the banner is not in the card"
    line = re.search(r'<p data-section="integrity" data-tone="bad">(.*?)</p>', card, re.S)
    assert line, card[:400]
    assert card.index('<p class="headline">') < card.index(line.group(0)) < card.index('<div class="finding-quote"')
    said = _text(line.group(1))
    assert said.startswith("Contradicts its record:") and said.endswith("Proof says why"), said
    assert '<a href="proof.html">' in line.group(1)


def test_inside_the_card_it_is_the_card_s_line_not_a_banner(examined):
    from onetrace_console.frame import stylesheet
    from onetrace_console.red_card import CSS

    examined(1, "stylesheet")
    assert CSS in stylesheet().decode("utf-8")
    assert re.search(
        r":is\(\.cp,\.shell \.page\) section\.finding-card\.red \[data-section=integrity\]\{[^}]*"
        r"padding:0;[^}]*border:0;[^}]*background:none;[^}]*color:var\(--ink\)",
        CSS,
    )


def test_a_record_that_holds_keeps_its_line_above(demo, examined):
    page = _page(demo, HOLDS)
    examined(1, "p9-48's What changed")
    assert 'data-section="red-finding"' not in page
    assert re.search(r'<p data-section="integrity" data-tone="ok">', page)
    assert '<p class="as-at" data-as-at="integrity">' in page


def test_the_seal_lines_stay_and_the_banner_is_labelled_with_its_card(demo, examined):
    from onetrace_console.sealed import _found

    page = _page(demo, TAMPERED)
    found = _found(page)
    examined(len(found), "sections drawn from more than the run's record")
    assert '<p class="as-at" data-as-at="integrity">' not in page
    assert '<p class="as-at" data-as-at="red-finding">' in page
    labels = re.findall(r'<p class="as-at" data-as-at="([a-z-]+)">', page)
    assert labels == [name for name, _s, _e in found], labels
