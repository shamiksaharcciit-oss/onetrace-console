"""The finding card's look (`finding_card.CSS`), on the built demo.

1. Where the pair's pipeline marks noise fields, where it first differs is two boxed rows, each with its label: "Raw
   record" (the record's first difference) and "Noise set aside" (the first that matters), the second in amber.
   Where no field is marked, the one row carries no label.
2. The tag line in small amber capitals, its note in small grey; the headline in large type; the records' and
   signatures' lines in small muted type.
"""

from __future__ import annotations

import re

import pytest

GOOD, MISREAD = "pzz-66-invoice-agent-good", "pzz-67-invoice-agent-misread"


@pytest.fixture(scope="module")
def demo(shared_demo):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    return folder / "store" / "pages", store, {r.run_id: r for r in store.runs()}


def _card(page: str) -> str:
    m = re.search(r'<section class="finding-card".*?</section>', page, re.S)
    assert m, "no card"
    return m.group(0)


def test_with_noise_marked_the_two_rows_carry_their_labels(demo, examined):
    from onetrace_console import finding_card

    pages, _store, runs = demo
    card = _card((pages / "runs" / runs[MISREAD].key / "compared.html").read_text(encoding="utf-8"))
    examined(1, "pzz-67's card")
    first = re.search(r'<p class="finding-row" data-finding="first">(.*?)</p>', card, re.S)
    noise = re.search(r'<p class="finding-row noise" data-finding="noise">(.*?)</p>', card, re.S)
    assert first and noise, card[:800]
    assert first.group(1).startswith(f'<span class="finding-label">{finding_card.RAW_RECORD}</span> ')
    assert noise.group(1).startswith(f'<span class="finding-label">{finding_card.NOISE_ASIDE}</span> ')
    assert (finding_card.RAW_RECORD, finding_card.NOISE_ASIDE) == ("Raw record", "Noise set aside")


def test_with_no_field_marked_the_one_row_has_no_label(demo, examined):
    from onetrace_console import compare_view, finding_card
    from onetrace_console.render import read_diff

    _pages, store, _runs = demo
    checked = 0
    for c in store.comparisons():
        got = read_diff(c, store)
        if got is None or got[0] is None:
            continue
        f = compare_view.facts(got[0], got[1], c, store)
        if f.first is None or compare_view._noise_first(f, c, store) is not None:
            continue
        card = finding_card.render(c, store, on_page=False, up="../../")
        assert "finding-label" not in card, c.key
        if 'data-finding="first"' in card:
            assert '<p class="finding-row" data-finding="first">' in card, c.key
            checked += 1
    examined(checked, "cards of pairs with no noise field marked")
    assert checked >= 1


def test_the_card_s_look(examined):
    from onetrace_console.finding_card import CSS
    from onetrace_console.frame import stylesheet

    sheet = stylesheet().decode("utf-8")
    examined(1, "stylesheet")
    assert CSS in sheet
    rules = dict(re.findall(r"([^{}]+)\{([^{}]*)\}", CSS))
    rules = {k.strip(): v for k, v in rules.items()}
    tag = rules[".cp section.finding-card .card-tag>a"]
    assert "text-transform:uppercase" in tag and "color:var(--cc-ink)" in tag and "font-size:var(--fs-small)" in tag
    assert "font-size:20px" in rules[".cp section.finding-card .headline"]
    row = rules[".cp section.finding-card .finding-row"]
    assert "border:1px solid var(--line)" in row and "border-radius:var(--r-ctl)" in row
    assert "background:var(--cc-bg)" in rules[".cp section.finding-card .finding-row.noise"]
    for quiet in ('[data-finding="records"]', '[data-finding="signed"]'):
        body = rules[f".cp section.finding-card {quiet}"]
        assert "font-size:var(--fs-small)" in body and "color:var(--ink-muted)" in body, quiet
