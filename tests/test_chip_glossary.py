"""The chip glossary: one word, icon and colour per verdict, in one table (`chips.py`), and the page that shows it.

The page "What each chip means" (`glossary.html`, a sidebar item after Settings) draws one row per chip of the
table, in its order, with the chip's word, icon and colour and its meaning, and under them the six colours, each
named once. The rows are read from the table: a chip the table holds and the page leaves out is named, and so is a
row of the page's own.
"""

from __future__ import annotations

import html
import re

import pytest

#: The thirteen verdicts and the six colours, as the glossary screen reads them.
WORDS = (
    "Records agree", "Contradicts its record", "Rule broken", "Not checked", "Partly checked", "Couldn't check", "Same",
    "Differs", "Stopped by policy", "Not recorded", "Not observed", "Did not run", "Not time-anchored", "Demo key", "Didn't hold up",
    "After untrusted input",
)  # fmt: skip
COLOURS = ("held", "differs", "bad", "policy", "untrusted", "none")
ROW = re.compile(
    r'<tr data-chip="([a-z-]+)"><td><span class="chip" data-chip="[a-z-]+" data-colour="([a-z]+)"(?: data-icon="([a-z-]+)")?>'
    r"(?:<svg[^>]*>.*?</svg>|<b[^>]*>[^<]*</b>)?([^<]+)</span></td><td>([^<]+)</td></tr>",
    re.S,
)


def _rows(page: str, section: str = "glossary") -> list[tuple[str, str, str | None, str, str]]:
    """The rows of one of the page's tables: the verdicts' (`glossary`), or a word section's (`glossary-<key>`)."""
    m = re.search(rf'<section data-section="{section}">(.*?)</section>', page, re.S)
    page = m.group(1) if m else ""
    return [
        (c, colour, icon or None, html.unescape(word.strip()), html.unescape(meaning.strip()))
        for c, colour, icon, word, meaning in ROW.findall(page)
    ]


def _table() -> list[tuple[str, str, str | None, str, str]]:
    """The table's chips the page should draw: all of them, but for a state held in this build (`held.RULE_BROKEN`). Read
    from the table itself, never from the page's own choice, so a page that leaves one out is caught."""
    from onetrace_console import chips, held

    return [
        (c.slug, c.colour, c.icon, c.word, c.meaning)
        for c in chips.CHIPS
        if c.slug != "rule-broken" or held.RULE_BROKEN
    ]


def test_the_table_holds_sixteen_chips_in_the_screen_s_order_and_six_colours(examined):
    from onetrace_console import chips

    examined(len(chips.CHIPS), "chips in the table")
    assert tuple(c.word for c in chips.CHIPS) == WORDS
    assert tuple(chips.COLOURS) == COLOURS
    assert {c.colour for c in chips.CHIPS} == set(COLOURS)
    assert len({c.slug for c in chips.CHIPS}) == len(chips.CHIPS)
    assert all(c.meaning.endswith(".") for c in chips.CHIPS)


def test_each_colour_is_a_token_pair_light_and_dark_and_each_reads(examined):
    from onetrace_console import chips

    for theme in ("light", "dark"):
        pal = chips.palette(theme)
        for colour in COLOURS:
            ink, ground = pal[f"chip-{colour}-ink"], pal[f"chip-{colour}-bg"]
            assert chips.contrast(ink, ground) >= 4.5, (theme, colour)
    examined(2 * len(COLOURS), "token pairs")
    css = chips.css()
    assert ":root{" in css and ":root:not([data-theme=light])" in css


def test_every_kind_of_tone_has_a_glossary_colour():
    from onetrace_console import chips, tones

    assert set(chips.KIND_COLOUR) == set(tones.TONE)
    assert set(chips.KIND_COLOUR.values()) <= set(COLOURS)


def test_the_page_draws_each_chip_of_the_table_once_in_its_order(examined):
    from onetrace_console import glossary_page

    page = glossary_page.render()
    rows = _rows(page)
    examined(len(rows), "rows on the glossary page")
    assert rows == _table()
    assert "<h1>What each chip means</h1>" in page
    assert glossary_page.LEAD in page and "Every verdict on every page uses one of these" in page
    legend = re.findall(r'<li><span class="swatch" data-colour="([a-z]+)">([^<]+)</span></li>', page)
    assert [c for c, _ in legend] == list(COLOURS)
    own = re.findall(r'<li data-legend="([a-z-]+)">(.*?)</li>', page, re.S)
    from onetrace_console import held

    #: The one chip with an entry of its own is a state held in this build (`held.RULE_BROKEN`): none, where it is off.
    assert [slug for slug, _ in own] == (["rule-broken"] if held.RULE_BROKEN else [])
    if own:
        assert 'data-icon="flag"' in own[0][1] and "Rule broken" in own[0][1] and "its record is intact" in own[0][1]
    assert dict(legend)["differs"] == "Differs"
    assert "Buttons and links are dark ink, never a verdict colour." in page
    assert 'data-section="truth"' in page


@pytest.mark.parametrize("planted", ["left out", "of its own"])
def test_sabotage_a_chip_left_out_or_a_row_of_the_page_s_own_is_named(planted, monkeypatch, examined):
    from onetrace_console import chips, glossary_page

    drawn = glossary_page._shown()
    if planted == "left out":
        monkeypatch.setattr(glossary_page, "_shown", lambda: drawn[:-1])
    else:
        extra = chips.Chip("planted", "Planted", None, "none", "A row the table does not hold.")
        monkeypatch.setattr(glossary_page, "_shown", lambda: (*drawn, extra))
    rows = _rows(glossary_page.render())
    examined(1, "a planted page")
    assert rows != _table()
    missing = [r[3] for r in _table() if r not in rows] + [r[3] for r in rows if r not in _table()]
    assert missing == (["After untrusted input"] if planted == "left out" else ["Planted"])


@pytest.mark.parametrize("section", ["marks", "ladder", "verifier"])
def test_the_page_lists_each_word_a_chip_may_also_carry(section, examined):
    """A comparison's marks, the answers on the evidence ladder and the verifier's row words: each word of the table
    in its section, with its colour, icon and what it says."""
    from onetrace_console import chips, glossary_page

    rows = _rows(glossary_page.render(), f"glossary-{section}")
    want = {
        "marks": [chips.BY_SLUG[s] for s in chips.MARK_ORDER],
        "ladder": list(chips.LADDER),
        "verifier": list(chips.VERIFIER),
    }[section]
    examined(len(rows), f"rows in the {section} section")
    assert rows == [(c.slug, c.colour, c.icon, c.word, c.meaning) for c in want]
