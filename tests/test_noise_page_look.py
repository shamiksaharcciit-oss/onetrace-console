"""A pipeline's noise fields as the Noise fields screen draws them (`noise_pages`).

1. The breadcrumb and the pipeline's head, as on its other pages: "Pipeline" over the pipeline as the title, and the
   short grey line of its runs.
2. The marked fields in a card, "Fields marked as noise", with the screen's line: "Set aside in comparisons. The raw
   first difference is still shown beside the finding."; the table's columns "Step", "Field", "Matches" (no reason a
   field varies is kept, so none is shown).
3. On a local console, marking a field is a card of its own, its field labelled "Field"; what a path may name stays
   with it.
4. The line that says the record shows what was verified at the time ends the page.
"""

from __future__ import annotations

import html
import re

import pytest


@pytest.fixture(scope="module")
def drawn(shared_demo):
    from onetrace_console import noise_pages
    from onetrace_console.store import Store

    store = Store(shared_demo["folder"] / "store" / "store")
    p = noise_pages.pipeline_by_label(store, "P12")
    return noise_pages.page(store, p, public=False), noise_pages.page(store, p, public=True)


def test_the_head_and_the_marked_fields_card(drawn, examined):
    from onetrace_console import noise_pages as np
    from onetrace_console import pipeline_pages as pp

    local, _public = drawn
    examined(1, "P12's page")
    crumbs = re.search(r'<p class="crumbs" data-section="crumbs">(.*?)</p>', local, re.S)
    assert crumbs and html.unescape(re.sub(r"<[^>]+>", "", crumbs.group(1))) == "Pipelines / P12 / Noise fields"
    assert re.search(r'<p class="eyebrow" data-eyebrow="pipelines">' + re.escape(pp.EYEBROW) + r"</p><h1>P12", local)
    sub = re.search(r'<p class="sub" data-section="what">([^<]*)</p>', local)
    assert sub and html.unescape(sub.group(1)) == pp.SUBTITLE.format(n=4, s="s")
    card = re.search(r'<section class="noise-card" data-section="noise-card">(.*?)</section>', local, re.S)
    assert card
    assert f"<h2>{np.CARD_HEAD}</h2>" in card.group(1) and np.CARD_LEAD in html.unescape(card.group(1))
    heads = re.findall(r"<th>([^<]*)</th>", card.group(1))
    assert heads == list(np.COLUMNS)
    assert 'data-noise-field="read_invoice read_at"' in card.group(1)


def test_marking_is_a_card_of_its_own_on_a_local_console_only(drawn, examined):
    from onetrace_console import noise_pages as np
    from onetrace_console.page_head import TRUTH

    local, public = drawn
    examined(2, "pages")
    mark = re.search(r'<section class="noise-card noise-mark" data-section="noise-mark">(.*?)</section>', local, re.S)
    assert mark and f'<label class="field">{np.FIELD_LABEL} <input type="text" name="path"' in mark.group(1)
    assert np.LIMITS in html.unescape(mark.group(1))
    assert 'data-section="noise-mark"' not in public and np.PUBLIC in public
    for page in (local, public):
        truth = re.search(r'<p class="note" data-section="truth">([^<]*)</p>', page)
        assert truth and html.unescape(truth.group(1)) == TRUTH
