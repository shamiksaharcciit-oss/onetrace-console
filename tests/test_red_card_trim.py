"""Screen 29 trimmed, as the mockup draws it: a record that does not hold up shows its red card and its evidence, and
nothing else open.

1. The seal line once: "As at sealing" above the card alone. Every other section of the view is under the run's full
   record, closed, and says nothing of its own time.
2. One paragraph in the card: its line with the link to Proof. The plain-words sentence that said the same goes.
3. "What the evidence establishes" once: its heading, with no label repeating it over the table.
4. The blocks below the card, the incident it raised and "What changed?", are folded away under the run's full record,
   whole: their words and links kept.
5. A run whose record holds keeps its page as it was: a seal line before each section, nothing more folded.
"""

from __future__ import annotations

import html
import re

from tests.test_red_card_one import HOLDS, TAMPERED, _page, demo  # noqa: F401  (the built demo, shared)


def _text(part: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", part))).strip()


def _open(page: str) -> str:
    """The view's body outside the run's full record (its fold) and outside the page's head."""
    main = page[page.index("<main") : page.index("</main>")]
    fold = re.search(r'<section class="full-record" data-section="full-record">', main)
    return main[: fold.start()] if fold else main


def test_the_seal_line_is_said_once_above_the_card(demo, examined):  # noqa: F811
    page = _page(demo, TAMPERED)
    labels = re.findall(r'<p class="as-at" data-as-at="([a-z-]+)">', page)
    examined(len(labels), "seal lines")
    assert labels == ["red-finding"], labels
    assert page.index('data-as-at="red-finding"') < page.index('data-section="red-finding"')


def test_the_card_holds_one_paragraph_and_the_evidence_once(demo, examined):  # noqa: F811
    from onetrace_console.views import RUN_PLAIN

    page = _page(demo, TAMPERED)
    card = re.search(r'<section class="finding-card red".*?<section data-section="red-evidence"', page, re.S).group(0)
    said = [_text(p) for p in re.findall(r"<p\b(?![^>]*class=\"(?:card-tag|headline)\")[^>]*>.*?</p>", card, re.S)]
    examined(len(said), "paragraphs in the card")
    assert len(said) == 1 and "Proof says why" in said[0], said
    #: The sentence stays where the run's head keeps it, in its closed fold "About this run's record"; not in the card.
    assert _text(RUN_PLAIN["no"]) not in _text(card)
    #: Said once: the heading; the table's scroll label, which names its region (`test_narrow_layout`), not shown.
    from onetrace_console import red_card

    shown = re.sub(
        r'<p class="scroll-label" data-scroll-label="red-evidence"[^>]*>.*?</p>', "", _open(page), flags=re.S
    )
    assert _text(shown).count("What the evidence establishes") == 1
    assert "section.finding-card.red p[data-scroll-label=red-evidence]{display:none}" in red_card.CSS


def test_the_blocks_below_are_folded_whole_under_the_full_record(demo, examined):  # noqa: F811
    page = _page(demo, TAMPERED)
    opened, whole = _open(page), page
    examined(2, "blocks")
    for name in ("incidents-raised", "what-changed"):
        assert f'data-section="{name}"' not in opened, name
        part = re.search(rf'<details class="record-part" data-part="{name}">.*?</details>', whole, re.S)
        assert part and f'data-section="{name}"' in part.group(0), name
    #: Kept whole: the offer's refusal and its link to the record's check, the incident's quoted row.
    assert "No comparison is offered: this run's record contradicts itself." in _text(whole)
    assert "I-CONTRADICTS" in _text(re.search(r'data-part="incidents-raised".*?</details>', whole, re.S).group(0))


def test_a_record_that_holds_keeps_its_page_as_it_was(demo, examined):  # noqa: F811
    from onetrace_console.sealed import _found

    page = _page(demo, HOLDS)
    labels = re.findall(r'<p class="as-at" data-as-at="([a-z-]+)">', page)
    examined(len(labels), "seal lines")
    assert labels == [name for name, _s, _e in _found(page)] and len(labels) > 1, labels
    assert 'data-part="what-changed"' not in page and 'data-section="what-changed"' in _open(page)
