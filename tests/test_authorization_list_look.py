"""The console's Authorization page as the Authorization screen draws it (`authorization_list`).

1. An eyebrow, "Authorization", over the title, and one short grey lead in the screen's words.
2. The table in a card, its header "Decision rows" (not the tool's name), each run's name as the record's word and no
   link; the row's action a button, "Open", named for a screen reader by its run.
3. The decision rows' word a chip, in the one chip rule's tone: PASS held (green), FAIL failed (red), "Couldn't check"
   couldn't be done (amber).
4. Under the table, what a decision row is, and that the record shows what was verified at the time, not what was
   ultimately true.
"""

from __future__ import annotations

import html
import re

import pytest


@pytest.fixture(scope="module")
def page(shared_demo):
    return (shared_demo["folder"] / "store" / "pages" / "authorization.html").read_text(encoding="utf-8")


def test_an_eyebrow_and_a_short_lead(page, examined):
    from onetrace_console import authorization_list as al

    examined(1, "page")
    head = re.search(r'<p class="eyebrow" data-eyebrow="authorization">([^<]*)</p><h1>([^<]*)</h1>', page)
    assert head and head.groups() == (al.TITLE, al.TITLE)
    lead = re.search(r'<p data-section="what">([^<]*)</p>', page)
    assert lead and html.unescape(lead.group(1)) == al.LEAD


def test_a_card_its_header_its_runs_unlinked_and_an_open_button_each(page, examined):
    from onetrace_console import authorization_list as al

    card = re.search(r'<div class="list-card" data-section="authorization-card">.*?</table>', page, re.S)
    assert card, "no card"
    heads = [html.unescape(re.sub(r"<[^>]+>", "", h)) for h in re.findall(r"<th[^>]*>(.*?)</th>", card.group(0), re.S)]
    assert heads[:5] == list(al.COLUMNS) and heads[4] == "Decision rows"
    rows = re.findall(r'<tr data-run="[0-9a-f]{64}">(.*?)</tr>', card.group(0), re.S)
    examined(len(rows), "rows")
    assert len(rows) == 10
    for r in rows:
        cells = re.findall(r"<td[^>]*>(.*?)</td>", r, re.S)
        run_id = html.unescape(re.search(r'<span class="mono" data-words="record">([^<]+)</span>', cells[0]).group(1))
        assert "<a " not in cells[0]
        button = re.fullmatch(
            r'<a class="btn-primary" href="runs/[0-9a-f]{64}/authorization\.html" aria-label="([^"]*)">([^<]*)</a>',
            cells[5],
        )
        assert button, cells[5]
        assert html.unescape(button.group(1)) == al.OPEN_NAMED.format(run=run_id) and button.group(2) == al.OPEN


def test_the_decision_rows_word_is_a_chip_in_its_tone(page, examined):
    from onetrace_console import authorization_list as al

    chips = re.findall(
        r'<td [^>]*data-result="[^"]*"><span class="pill ([a-z]+)" data-chip="[^"]+" data-colour="([a-z]+)"[^>]*>'
        r"([^<]*)</span></td>",
        page,
    )
    examined(len(chips), "chips")
    tones = {html.unescape(w): (t, c) for t, c, w in chips}
    #: The verifier's words in sentence case, each in its colour.
    from onetrace_console.chips import VERIFIER_WORD

    said = {VERIFIER_WORD[al.PASS]: ("ok", "held"), VERIFIER_WORD[al.FAIL]: ("bad", "bad")}
    assert tones == {**said, VERIFIER_WORD[al.COULDNT]: ("cc", "none")}, tones
    assert set(said) == {"Pass", "Fail"} and VERIFIER_WORD[al.COULDNT] == "Couldn't check"


def test_under_the_table_the_footnote_and_the_truth_line(page, examined):
    from onetrace_console import authorization_list as al

    examined(1, "page")
    notes = [
        html.unescape(t) for t in re.findall(r'<p class="note" data-section="(?:footnote|truth)">([^<]*)</p>', page)
    ]
    from onetrace_console.page_head import TRUTH

    assert notes == [al.FOOTNOTE, TRUTH]
    assert page.index('data-section="authorization-card"') < page.index('data-section="footnote"')
