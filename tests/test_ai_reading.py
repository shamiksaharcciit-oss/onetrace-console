"""The AI reading on a run's page (screen 13): the comparison page's own explanation, kept apart from the record.

Where the comparison a run's page names has an explanation, the page's AI reading card shows it: its model, the AI
line, its claims, and a foot that it is never used in the finding or a decision, with the kinds of item it read, from
the packet the command printed when it prepared what it sent. The explanation here is planted in the store as the
command writes one, with the two presses the console keeps (a prepare, then the send that recorded it), so no command
runs.

1. The card shows the reading, and lists the kinds the prepared packet held, no more.
2. Apart: everything on the page outside the card is byte for byte the same with and without the explanation.
3. Never on a sealed page: no sentence of it, and no card, on any page the run's sealing draws.
4. Drawing the page starts no process.
5. A public console shows only what its build kept: an explanation not in the kept record is not drawn.
6. A static export shows none: its card says Explain is not set up there, and no exported file holds any of it.
Sabotage: a foot that types its kinds, rather than reading them from the packet, is named; so is an export that draws
the reading.
"""

from __future__ import annotations

import html
import json
import re
import subprocess

import pytest

GENERATED_AT = "2026-10-04T12:00:00+00:00"
RECORD = "explain-run-planted"
CLAIM = "The score stage reads a setting the two runs recorded with different values."
RULED_OUT = "The inputs are the same in both runs."
KINDS = ["verdict", "node", "constant"]


def _text(part: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", part)).split())


@pytest.fixture
def pair(tmp_path):
    from onetrace_console.checks import run_and_record
    from onetrace_console.compare import compare
    from onetrace_console.store import Store
    from tests.test_compare import _deliver
    from tests.test_explain_panel import RAN_AT, _make

    store = Store(tmp_path / "store")
    a, b = (run_and_record(_deliver(f, store, outputs=True), store, ran_at=RAN_AT) for f in _make(tmp_path / "made"))
    return store, compare(a, b, store), b


def _plant(store, comparison, *, kinds=KINDS) -> None:
    """An explanation as onetrace-explain writes one, and the two presses the console keeps for it."""
    from onetrace_console import explain

    folder = explain.folder_of(store, comparison.key)
    d = folder / explain.REPORT / "explain"
    d.mkdir(parents=True, exist_ok=True)
    claims = [
        {"kind": "ruled out", "text": RULED_OUT, "cites": []},
        {"kind": "lead", "text": CLAIM, "cites": []},
    ]
    (d / f"{RECORD}.explanation.json").write_text(
        json.dumps({"record": RECORD, "model": "fake:planted", "claims": claims}), encoding="utf-8"
    )
    tried = folder / "attempts"
    tried.mkdir(parents=True, exist_ok=True)
    presses = [
        {"n": 1, "kind": "prepare", "exit": "0", "stdout": json.dumps({"kinds": kinds}) + "\nprepared\n"},
        {"n": 2, "kind": "send", "exit": "0", "stdout": f"sent\nrecorded: explain/runs/{RECORD}\n"},
    ]
    for p in presses:
        (tried / f"{p['n']:04d}.json").write_text(json.dumps(p), encoding="utf-8")


def _page(store, run) -> str:
    from onetrace_console.pages import _compared_page

    return _compared_page(store.get_run(run.key), store, GENERATED_AT)


def _card(page: str) -> str:
    found = re.findall(r'<section class="ai-card" data-section="ai-card">.*?</section>', page, re.S)
    assert len(found) == 1, len(found)
    return found[0]


def reading_problems(card: str, kinds: list[str]) -> list[str]:
    from onetrace_console import ai_card
    from onetrace_console.explain import AI_LINE

    out = []
    text = _text(card)
    for want in (ai_card.TAG, ai_card.MODEL.format(model="fake:planted"), AI_LINE, CLAIM, RULED_OUT, ai_card.FOOT):
        if want not in text:
            out.append(f"the card does not say {want!r}")
    if text.find(CLAIM) > text.find(RULED_OUT):
        out.append("the claims are not in their kinds' order (the lead first)")
    fields = re.search(r"Fields it read: ([^.]*)\.", text)
    if fields is None or fields.group(1).split(" · ") != kinds:
        out.append(f"the fields it read are {fields.group(1) if fields else None!r}, the packet held {kinds}")
    return out


def test_the_card_shows_the_reading_and_the_kinds_its_packet_held(pair, examined):
    store, comparison, run = pair
    _plant(store, comparison)
    card = _card(_page(store, run))
    examined(1, "run page with a planted explanation")
    assert reading_problems(card, KINDS) == []
    assert f'diff/{comparison.key}.html#explain"' in card


def test_a_packet_that_held_one_kind_lists_only_that_kind(pair, examined):
    store, comparison, run = pair
    _plant(store, comparison, kinds=["verdict"])
    card = _card(_page(store, run))
    examined(1, "run page")
    assert reading_problems(card, ["verdict"]) == []


def test_sabotage_a_foot_that_types_its_kinds_is_named(pair, monkeypatch, examined):
    from onetrace_console import ai_card

    store, comparison, run = pair
    _plant(store, comparison, kinds=["verdict"])
    monkeypatch.setattr(ai_card, "_kinds_read", lambda *a: list(KINDS))
    card = _card(_page(store, run))
    examined(1, "run page with the kinds typed")
    assert any("fields it read" in p for p in reading_problems(card, ["verdict"]))


def test_everything_outside_the_card_is_the_same_with_and_without_the_reading(pair, examined):
    store, comparison, run = pair
    before = _page(store, run)
    _plant(store, comparison)
    after = _page(store, run)
    examined(2, "run pages, without and with the explanation")
    assert _card(before) != _card(after)
    assert before.replace(_card(before), "") == after.replace(_card(after), "")


def test_no_sealed_page_holds_the_reading(pair, examined):
    from onetrace_console.pages import render_execution
    from onetrace_console.sealed import COMPARED

    store, comparison, run = pair
    _plant(store, comparison)
    pages = render_execution(store.get_run(run.key), store, generated_at=GENERATED_AT).pages
    sealed = {name: page for name, page in pages.items() if name != COMPARED}
    examined(len(sealed), "pages the run's sealing draws")
    assert sealed
    for name, page in sealed.items():
        for said in (CLAIM, RULED_OUT, "AI reading", "Explain: fake:planted"):
            assert said not in html.unescape(page), (name, said)


def test_drawing_the_page_starts_no_process(pair, monkeypatch, examined):
    store, comparison, run = pair
    _plant(store, comparison)
    started = []
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: started.append(a) or pytest.fail("a process was started"))
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: started.append(a) or pytest.fail("a process was started"))
    _page(store, run)
    examined(1, "run page drawn")
    assert started == []


def test_a_public_console_shows_only_a_kept_reading(pair, examined):
    from onetrace_console import ai_card, explain

    store, comparison, run = pair
    _plant(store, comparison)
    examined(2, "public cards, not kept and kept")
    assert ai_card.reading(store, comparison, public=True) is None
    assert explain.kept_record(store) is None
    path = explain.Path(store.root) / explain.FOLDER / explain.KEPT_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"format": explain.KEPT_FORMAT, "kept": [{"comparison": comparison.key, "record": RECORD}]}),
        encoding="utf-8",
    )
    got = ai_card.reading(store, comparison, public=True)
    assert got is not None and got[0]["record"] == RECORD


def _exported(store, comparison, tmp_path, name: str) -> dict[str, str]:
    """Every file a static export of the comparison's two runs writes, as text."""
    from onetrace_console.export_static import export

    out = tmp_path / name
    export(tmp_path, [comparison.run_a, comparison.run_b], out)
    return {p.relative_to(out).as_posix(): p.read_text("utf-8", "replace") for p in out.rglob("*") if p.is_file()}


def _readings_in(files: dict[str, str]) -> list[str]:
    """Each exported file that holds any part of the planted reading: its claims, model, record or foot, or its list."""
    from onetrace_console import ai_card

    marks = (CLAIM, RULED_OUT, "fake:planted", RECORD, ai_card.FOOT, 'data-ai="claims"', 'data-ai="model"')
    return sorted(f for f, text in files.items() if any(m in text or html.escape(m) in text for m in marks))


def test_a_static_export_shows_no_reading_where_the_console_shows_one(pair, tmp_path, examined):
    """The run's page in the export keeps the card, saying Explain is not set up there, and no exported file holds any
    part of the explanation the same store's own console shows."""
    from onetrace_console import ai_card
    from onetrace_console.explain import NOT_SET_UP_DEMO

    store, comparison, b = pair
    _plant(store, comparison)
    assert reading_problems(_card(_page(store, b)), KINDS) == [], "the console shows the reading"
    files = _exported(store, comparison, tmp_path, "out")
    examined(len(files), "exported files read")
    assert _readings_in(files) == []
    cards = {f: _text(_card(text)) for f, text in files.items() if 'data-section="ai-card"' in text}
    examined(len(cards), "exported cards read")
    assert any(b.key in f for f in cards), sorted(cards)
    for f, said in cards.items():
        assert said == " ".join((ai_card.TAG, ai_card.NOT_SET_UP, NOT_SET_UP_DEMO)), (f, said)


def test_a_page_drawn_for_an_export_shows_no_reading_even_where_its_store_holds_one(pair, examined):
    """The export draws from a copy of the store that holds no explanation; the card does not rely on that."""
    from onetrace_console import ai_card, explain

    store, comparison, b = pair
    _plant(store, comparison)
    with explain.no_presses():
        assert explain.explanations(store, comparison.key), "the store drawn from holds the explanation"
        card = _card(_page(store, b))
    examined(1, "page drawn for an export")
    assert _readings_in({"card": card}) == []
    assert _text(card) == " ".join((ai_card.TAG, ai_card.NOT_SET_UP, explain.NOT_SET_UP_DEMO))


def test_sabotage_an_export_that_draws_the_reading_is_named(pair, tmp_path, monkeypatch, examined):
    from onetrace_console import ai_card, explain

    store, comparison, b = pair
    _plant(store, comparison)
    planted = ai_card.reading(store, comparison, public=False)
    assert planted is not None
    monkeypatch.setattr(ai_card, "reading", lambda store, comparison, *, public: planted if comparison else None)
    files = _exported(store, comparison, tmp_path, "out")
    found = _readings_in(files)
    examined(len(found), "exported files holding the planted reading")
    assert any(b.key in f for f in found), found
    assert explain._NO_PRESSES.get() is False, "the export's own setting ends with it"
