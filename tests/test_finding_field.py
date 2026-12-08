"""The finding card's values line (`finding_card.first_field`), on the built demo: the card's large line, above the
record's own headline, the first JSON output field that differs where the first difference that matters is (noise
fields set aside where the pair's pipeline marks them), this run's value in the bad tone, then the baseline's in the
good tone, each as recorded. No total or ratio is said: only the two recorded values.

1. pzz-67 against pzz-66: `pay_eur`, "4,000.00" in this run, "40.00" in the baseline, as their stored outputs hold
   them, at `propose_payment`.
2. The line sits right above the record's headline, on the run's page and on the comparison's own page; the
   headline, under it, is in body type.
3. Where the step's outputs aren't JSON objects (a text output, planted on pzz-67's pair), the card has no such
   line: never a filler.
4. Every value the line shows is one the two runs' stage pages show as stored.
"""

from __future__ import annotations

import html
import re

import pytest

GOOD, MISREAD = "pzz-66-invoice-agent-good", "pzz-67-invoice-agent-misread"


@pytest.fixture(scope="module")
def demo(shared_demo):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    return folder / "store" / "pages", store, {r.run_id: r for r in store.runs()}


def _text(part: str) -> str:
    return re.sub(r" ([:,])", r"\1", re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", part))).strip())


def _card(page: str) -> str:
    m = re.search(r'<section class="finding-card".*?</section>', page, re.S)
    assert m, "no card"
    return m.group(0)


def _pair(store, runs):
    [c] = [c for c in store.comparisons() if (c.run_a, c.run_b) == (runs[GOOD].key, runs[MISREAD].key)]
    return c


def test_pzz_67_s_card_names_the_amount_field_and_its_two_values(demo, examined):
    from onetrace_console import finding_card

    pages, store, runs = demo
    got = finding_card.first_field(_pair(store, runs), store)
    examined(1, "pzz-67's pair")
    assert got == ("propose_payment", "pay_eur", "40.00", "4,000.00"), got
    card = _card((pages / "runs" / runs[MISREAD].key / "compared.html").read_text(encoding="utf-8"))
    line = re.search(r'<p class="finding-values" data-finding="values">.*?</p>', card, re.S)
    assert line, card[:600]
    assert _text(line.group(0)) == "pay_eur: 4,000.00 in this run, 40.00 in the baseline"
    assert finding_card.VALUES_LINE == "{path}: {b} in this run, {a} in the baseline"
    #: Each value in its own tone: this run's in the bad tone, the baseline's in the good one.
    assert re.search(r'<b class="value-run"[^>]*>4,000.00</b>', line.group(0)), line.group(0)
    assert re.search(r'<b class="value-base"[^>]*>40.00</b>', line.group(0)), line.group(0)
    assert "invoice" not in _text(line.group(0)) and "×" not in line.group(0)


def test_the_line_sits_right_above_the_headline_on_both_pages(demo, examined):
    pages, store, runs = demo
    c = _pair(store, runs)
    for page in (
        (pages / "runs" / runs[MISREAD].key / "compared.html").read_text(encoding="utf-8"),
        (pages / "diff" / f"{c.key}.html").read_text(encoding="utf-8"),
    ):
        card = _card(page)
        head = re.search(r'<p class="headline" data-finding="headline">.*?</p>', card, re.S)
        assert head, card[:400]
        values = re.search(r'<p class="finding-values" data-finding="values">.*?</p>', card, re.S)
        assert values and values.end() == head.start(), card[:600]
    examined(2, "cards")


def test_a_pair_whose_step_outputs_are_text_has_no_field_line(demo, monkeypatch, examined):
    """The demo's pairs all keep JSON objects where they first differ, so a text pair is planted: pzz-67's own pair,
    its kept outputs read as the text they are. No field line, and the card says nothing in its place."""
    from onetrace_console import compare_view, finding_card

    _pages, store, runs = demo
    c = _pair(store, runs)
    assert finding_card.first_field(c, store) is not None
    monkeypatch.setattr(compare_view, "_json", lambda b: None if b is None else b.decode("utf-8", "replace"))
    examined(1, "a planted text pair")
    assert finding_card.first_field(c, store) is None
    card = finding_card.render(c, store, on_page=False, up="../../")
    assert 'data-finding="values"' not in card and 'data-finding="headline"' in card


def test_every_value_on_the_line_is_one_the_stage_pages_show_as_stored(demo, examined):
    from onetrace_console import finding_card

    pages, store, runs = demo
    checked = 0
    for c in store.comparisons():
        got = finding_card.first_field(c, store)
        if got is None:
            continue
        step, path, a, b = got
        for key, value in ((c.run_a, a), (c.run_b, b)):
            if value == finding_card.NOT_IN_OUTPUT:
                continue
            said = " ".join(
                html.unescape(p.read_text(encoding="utf-8")) for p in (pages / "runs" / key).glob("stage-*.html")
            )
            assert value in said, (c.key, step, path, value)
            checked += 1
    examined(checked, "values on field lines")
    assert checked >= 2


def test_the_values_are_in_large_type_and_the_headline_under_them_in_body_type(examined):
    from onetrace_console import finding_card

    css = finding_card.CSS
    examined(4, "rules")
    assert (
        ".cp section.finding-card .finding-values{" in css
        and "font-size:20px" in css.split(".finding-values{", 1)[1][:80]
    )
    assert ".cp section.finding-card .value-run{color:var(--bad-ink)" in css
    assert ".cp section.finding-card .value-base{color:var(--ok-ink)" in css
    assert ".cp section.finding-card .finding-values+.headline{font-size:var(--fs-body)" in css
