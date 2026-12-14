"""The "What changed?" card: one run and one reason; why a benchmark was suggested, folded under
"Why this run?"; another run one press away on every card ("Choose another run", and on the demo "Compare two runs of
<pipeline>"); no page of a console that compares says it doesn't; and no run whose records don't agree suggested, nor
named: their number is said. Read from the public demo as this console builds it, and from its store.
"""

from __future__ import annotations

import re
from html import unescape

import pytest

from onetrace_console import what_changed
from tests.conftest import demo_copy


@pytest.fixture(scope="module")
def demo(shared_demo, tmp_path_factory):
    from onetrace_console.store import Store

    folder = demo_copy(shared_demo, tmp_path_factory.mktemp("card43") / "demo")
    return folder / "store" / "pages", Store(folder / "store" / "store")


def _card(page: str) -> str:
    found = re.search(r'<section data-section="what-changed".*?</section>', page, re.S)
    return found.group(0) if found else ""


def _run(store, prefix: str):
    return next(r for r in store.runs() if r.run_id.startswith(prefix))


def test_the_card_names_one_run_and_one_reason_and_folds_why_a_benchmark(demo, examined):
    pages, store = demo
    run = _run(store, "p1-17")
    card = _card((pages / "runs" / run.key / "case.html").read_text(encoding="utf-8"))
    examined(1, "card")
    rule = re.search(r'<p data-what-changed="rule"[^>]*>(.*?)</p>', card, re.S)
    assert rule, card
    said = unescape(re.sub(r"<[^>]+>", "", rule.group(1)))
    assert said.count("Suggested:") + said.count("Compared with") == 1, said
    assert "taken over" not in said and "which the rules take" not in said, said
    assert f"<summary>{what_changed.WHY}</summary>" in card


def test_no_page_of_the_demo_says_it_compares_nothing(demo, examined):
    pages, _ = demo
    files = sorted(pages.rglob("*.html"))
    examined(len(files), "demo pages")
    wrong = [
        p.relative_to(pages).as_posix()
        for p in files
        if re.search(r"compares nothing|makes no comparison", p.read_text(encoding="utf-8"))
    ]
    assert wrong == [], wrong[:5]


def test_from_every_card_another_run_is_one_press_away(demo, examined):
    pages, store = demo
    cards = [(r, _card((pages / "runs" / r.key / "case.html").read_text(encoding="utf-8"))) for r in store.runs()]
    cards = [(r, c) for r, c in cards if c and 'data-what-changed="rule"' in c]
    examined(len(cards), "cards naming a run")
    for run, card in cards:
        assert f'href="{what_changed.CHOOSE_HREF}"' in card, run.run_id
        compared = (pages / "runs" / run.key / "compared.html").read_text(encoding="utf-8")
        assert 'id="choose-baseline"' in compared, run.run_id
    #: On the demo, where the card's run isn't compared yet: the pipeline's form, which compares two runs on request.
    not_held = [c for _, c in cards if 'data-what-changed="as-now"' in c]
    assert not_held, "no card on the demo names a run not compared"
    for card in not_held:
        link = re.search(r'<a href="([^"]+)" data-what-changed="compare-two">', card)
        assert link and link.group(1).endswith("#visitor-compare"), card
        target = pages / "runs" / "x" / ".." / ".." / link.group(1).split("#")[0].replace("../../", "")
        assert 'id="visitor-compare"' in target.resolve().read_text(encoding="utf-8"), link.group(1)


def test_no_run_whose_records_do_not_agree_is_suggested_and_their_number_is_said(demo, examined):
    from onetrace_console import records

    _, store = demo
    runs = list(store.runs())
    examined(len(runs), "runs")
    suggested_any_left_out = False
    for run in runs:
        got = what_changed.choose(run, store, public=False)
        if got is not None:
            assert records.state(got[0], store) == records.YES, (run.run_id, got[0].run_id)
        n = what_changed.left_out(run, store)
        if n and records.state(run, store) != records.NO:
            suggested_any_left_out = True
            card = what_changed.section(run, store, public=False)
            assert f"{n} earlier" in unescape(card) and 'data-what-changed="left-out"' in card, run.run_id
    assert suggested_any_left_out, "the demo holds no run with an earlier one left out"
