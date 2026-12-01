"""The Incidents page as its screen draws it (`incident_pages`).

1. "Incidents" in small capitals with the sidebar's icon over the title; the count of incidents, small and grey,
   right under it.
2. What an incident is, and that none is called open, together in a card.
3. Each rule's heading in mono; its words start with a capital.
4. Each incident's run named as the record's word (its id and short key), not a link; the row's way to the run a
   green "Open" button, named for a screen reader by its run.
"""

from __future__ import annotations

import html
import re

import pytest


@pytest.fixture(scope="module")
def page(shared_demo):
    return (shared_demo["folder"] / "store" / "pages" / "incidents.html").read_text(encoding="utf-8")


def test_an_eyebrow_a_grey_count_and_the_intro_in_a_card(page, examined):
    from onetrace_console.incident_pages import NO_OPEN_STATE

    examined(1, "page")
    assert re.search(r'<p class="eyebrow" data-eyebrow="incidents">Incidents</p>\s*<h1>Incidents</h1>', page)
    assert re.search(r'<p class="sub" data-section="total">\d+ incidents? raised from \d+ of \d+ runs?\.</p>', page)
    card = re.search(r'<section class="intro-card" data-section="intro">(.*?)</section>', page, re.S)
    assert card and "There is no severity, no score and nothing to acknowledge." in card.group(1)
    assert html.escape(NO_OPEN_STATE, quote=True) in card.group(1)


def test_each_rule_s_heading_and_words(page, examined):
    #: A rule that raised something keeps its own card; one that raised nothing is a row of the shared card.
    loud = re.findall(r'<section data-group="[^"]+"><h2 class="rule-head">[^<]*</h2><p data-section="words">(.)', page)
    quiet = re.findall(r'<li data-group="[^"]+"><a href="[^"]+"><code>[^<]+</code></a> · (.)', page)
    examined(len(loud) + len(quiet), "rules")
    assert len(loud) + len(quiet) >= 5
    assert all(c.isupper() for c in loud + quiet), (loud, quiet)


def test_each_row_names_its_run_and_opens_it_with_a_link(page, examined):
    from onetrace_console.incident_pages import OPEN, OPEN_NAMED

    rows = re.findall(r'<tr data-incident="[0-9a-f]+">(.*?)</tr>', page, re.S)
    examined(len(rows), "incidents")
    assert rows
    for r in rows:
        cells = re.findall(r"<td[^>]*>(.*?)</td>", r, re.S)
        assert "<a " not in cells[1], cells[1]
        #: A link, as drawn, not a filled button (screen 26).
        button = re.fullmatch(
            r'<a class="open-link" href="runs/[0-9a-f]{64}/[^"]+" aria-label="([^"]*)">([^<]*)</a>', cells[-1]
        )
        assert button and button.group(2) == OPEN, cells[-1]
        run_id = html.unescape(re.sub(r"<[^>]+>", "", cells[1])).split(" · ")[0]
        assert html.unescape(button.group(1)) == OPEN_NAMED.format(run=run_id)
