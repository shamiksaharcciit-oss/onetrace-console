"""The record's pills in the top bar of a run's served page (`record_pills`), before Copy link, as the mockups draw
them: what the run's record says, in the words its own pages say it, and nothing else.

1. The record's state, in the integrity line's words (`records.LABEL`), in its tone.
2. "Demo key" where the run is signed with the demo key and this console's own check checked it.
3. "Not anchored" where the run's record carries no anchor, as the runs list reads it (`pages.run_answers`).
4. Only on a run's own pages, as served: not on another page, and never on a sealed page, which has no top bar.
5. Shown from 1300 px, where the bar holds them beside the breadcrumb; narrower, the trail's step 3 says the record's
   state.
"""

from __future__ import annotations

import re

import pytest

MISREAD = "pzz-67-invoice-agent-misread"


@pytest.fixture(scope="module")
def demo(shared_demo):
    from onetrace_console.store import Store

    store = Store(shared_demo["folder"] / "store" / "store")
    return store, {r.run_id: r for r in store.runs()}


def _top(store, rel: str) -> str:
    from onetrace_console import frame
    from onetrace_console.viewer.page import FRAME_NAV

    page = frame.fill(FRAME_NAV.encode(), rel, onedoor=False, user=None, setup_link=True, store=store).decode()
    m = re.search(r'<div class="top" data-frame="top">(.*?)<div data-frame="keys">', page, re.S)
    assert m, "no top bar"
    return m.group(1)


def _pills(top: str) -> list[tuple[str, str]]:
    return re.findall(r'<span class="pill ([a-z]+)" data-pill="[a-z-]+"[^>]*>([^<]*)</span>', top)


def test_a_run_s_page_carries_its_record_s_pills_before_the_controls(demo, examined):
    from onetrace_console import record_pills, records, tones

    store, runs = demo
    run = runs[MISREAD]
    top = _top(store, f"runs/{run.key}/compared.html")
    examined(1, "a run's served page")
    state = records.state(run, store)
    assert top.startswith('<p class="record-pills" data-frame="pills">'), top[:120]
    assert _pills(top) == [
        (tones.tone(tones.RUNG, state), records.CHIP_WORD[state]),
        ("neu", record_pills.DEMO_KEY),
        ("neu", record_pills.NOT_ANCHORED),
    ]
    assert record_pills.DEMO_KEY == "Demo key" and record_pills.NOT_ANCHORED == "Not anchored"


def test_each_pill_is_what_the_run_s_record_says(demo, examined):
    from onetrace_console import finding_card, pages, record_pills, records

    store, runs = demo
    checked = 0
    for run in sorted(runs.values(), key=lambda r: r.run_id)[:24]:
        said = [w for _t, w in _pills(_top(store, f"runs/{run.key}/stage-1.html"))]
        assert said[0] == records.CHIP_WORD[records.state(run, store)], run.run_id
        assert (record_pills.DEMO_KEY in said) == (finding_card._signed_demo(run, store) == finding_card.CHECKED_HERE)
        anchored = pages.run_answers(run, store)["anchored"]
        assert (record_pills.NOT_ANCHORED in said) == (anchored == "not-anchored"), run.run_id
        checked += 1
    examined(checked, "runs' pills")


def test_no_pills_off_a_run_s_pages_or_on_a_sealed_one(demo, examined):
    from onetrace_console import frame
    from onetrace_console.render import _document

    store, runs = demo
    examined(3, "pages")
    assert "record-pills" not in _top(store, "home.html")
    assert "record-pills" not in _top(None, f"runs/{runs[MISREAD].key}/compared.html")
    page = _document("A sealed run page", '<div class="cp"><h1>A run</h1></div>')
    with frame.rendering(onedoor=False, sign_in=False):
        sealed = frame.fill_sealed(page, f"runs/{runs[MISREAD].key}/case.html", sealed_at="2026-11-01T00:00:00+00:00")
    assert "record-pills" not in sealed


def test_the_pills_show_where_the_bar_holds_them(examined):
    from onetrace_console.frame import stylesheet

    sheet = stylesheet().decode("utf-8")
    examined(1, "stylesheet")
    assert "@media (max-width:1299px){nav.frame [data-frame=pills]{display:none}}" in sheet
    #: Where they are drawn, the breadcrumb wraps short of them and the controls.
    assert re.search(
        r"@media \(min-width:1300px\)\{\.shell:has\(nav\.frame \[data-frame=pills\]\)>main>\.cp>p\.crumbs\[data-section=crumbs\]\{\s*max-width:calc\(100% - 700px\)\}\}",
        sheet,
    )
    assert re.search(r"nav\.frame \[data-frame=pills\] \.pill\{[^}]*border-radius:var\(--r-pill\)", sheet)
    for tone in ("ok", "bad", "cc", "neu"):
        assert re.search(
            rf"nav\.frame \[data-frame=pills\] \.pill\.{tone}\{{background:var\(--{tone}-bg\);color:var\(--{tone}-ink\)\}}",
            sheet,
        ), tone
