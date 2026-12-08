"""15b: the trail on every page of a run, and the finding card, on the built demo (`trail`, `finding_card`).

1. Every page of a run sealed by this console carries the trail: four steps in order, the page's own marked current.
2. Step 1 on a page that isn't sealed names the comparison What changed? picks, its headline and "1 comparison"; on a
   sealed page it links the run step by step and its comparisons.
3. A withheld pair (P15's memory pair): step 1 and the card say its record state and no headline, never "No recorded
   change".
4. The card heads each comparison page and each stored comparison on the run's unsealed page: the tag covering the
   card, the noise line where noise fields are set aside (P12's misread pair), each side's record state, and the
   demo key's signature with what it shows. Every link the card makes on its own page lands on an id there.
5. The state-lines box: wrapped at spaces, its masked spans marked, said verbatim except those; the explanation panel
   says its words are a model's.
"""

from __future__ import annotations

import html
import inspect
import re
from types import SimpleNamespace

import pytest

GOOD, MISREAD = "pzz-66-invoice-agent-good", "pzz-67-invoice-agent-misread"
A, B = "pzz-73-langgraph-claim-good", "pzz-74-langgraph-claim-memory-changed"


@pytest.fixture(scope="module")
def demo(shared_demo):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    return folder / "store" / "pages", store, {r.run_id: r for r in store.runs()}


def _text(part: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", part))).strip()


def _trail(page: str) -> list[tuple[str, bool, str]]:
    nav = re.search(r'<nav class="trail" data-section="trail"[^>]*>(.*?)</nav>', page, re.S)
    assert nav, "no trail"
    return [
        (n, bool(cur), _text(body))
        for n, cur, body in re.findall(
            r'<li data-trail-step="(\d)"( aria-current=step)?>(.*?)</li>', nav.group(1), re.S
        )
    ]


def test_every_page_of_a_run_carries_the_trail_with_its_own_step_current(demo, examined):
    pages, _store, runs = demo
    folder = pages / "runs" / runs[MISREAD].key
    want = {"case.html": "1", "proof.html": "3", "answer.html": "3", "receipt.html": "3", "authorization.html": "3"}
    want |= {p.name: "1" for p in folder.glob("stage-*.html")} | {p.name: "2" for p in folder.glob("call-*.html")}
    want["compared.html"] = "1"
    examined(len(want), "pages of one run")
    for name, step in want.items():
        steps = _trail((folder / name).read_text(encoding="utf-8"))
        assert [n for n, _c, _t in steps] == ["1", "2", "3", "4"], name
        assert [n for n, cur, _t in steps if cur] == [step], name
        assert steps[2][2].endswith("Records agree"), (name, steps[2])


def test_step_1_names_the_picked_comparison_where_the_page_is_not_sealed(demo, examined):
    pages, _store, runs = demo
    folder = pages / "runs" / runs[MISREAD].key
    unsealed = _trail((folder / "stage-1.html").read_text(encoding="utf-8"))[0][2]
    sealed = _trail((folder / "case.html").read_text(encoding="utf-8"))[0][2]
    examined(2, "step 1 lines")
    assert unsealed.startswith(
        f"1 Locate the change Where runs first differ Compared with {GOOD}: The runs first differ at"
    ), unsealed
    assert unsealed.endswith("1 comparison"), unsealed
    assert sealed == "1 Locate the change Where runs first differ The run step by step · Comparisons of this run", (
        sealed
    )


def test_a_withheld_pair_says_its_record_state_and_no_headline(demo, examined):
    pages, _store, runs = demo
    folder = pages / "runs" / runs[B].key
    step_1 = _trail((folder / "stage-1.html").read_text(encoding="utf-8"))[0][2]
    card = re.search(
        r'<section class="finding-card".*?</section>', (folder / "compared.html").read_text(encoding="utf-8"), re.S
    )
    examined(2, "a withheld pair's step 1 and card")
    assert (
        step_1
        == f"1 Locate the change Where runs first differ Compared with {A}: Couldn't check; no verdict is shown · 1 comparison"
    ), step_1
    assert card and 'data-finding="headline"' not in card.group(0)
    said = _text(card.group(0))
    assert "No verdict is shown" in said and "No recorded change" not in said and "first differ" not in said


def test_the_card_heads_each_comparison_and_its_links_land(demo, examined):
    from onetrace_console import compare_view, finding_card, noise

    pages, store, runs = demo
    [c] = [c for c in store.comparisons() if (c.run_a, c.run_b) == (runs[GOOD].key, runs[MISREAD].key)]
    page = (pages / "diff" / f"{c.key}.html").read_text(encoding="utf-8")
    card = re.search(r'<section class="finding-card".*?</section>', page, re.S)
    #: Under the header naming the two runs, just before the first difference.
    after = page[page.index(card.group(0)) + len(card.group(0)) :] if card else ""
    assert re.match(
        r'(?:<a id="compare-first" data-anchor=""></a>)?<div class="compare-first" data-section="compare-first"', after
    )
    said = _text(card.group(0))
    examined(1, "a comparison page's card")
    assert said.startswith(f"{finding_card.TAG} {finding_card.TAG_COVERS} Compared with {GOOD}")
    assert f"{finding_card.FIRST_DIFFERS_RECORD} read_invoice" in said
    assert f"{compare_view.NOISE_POINTS_TO} propose_payment" in said and noise.NOT_THE_RECORD in said
    assert f"{MISREAD} : Records agree" in said
    assert f"{finding_card.SIGNED_DEMO} ({finding_card.CHECKED_HERE}). {finding_card.DEMO_KEY_LINE}" in said
    for target in re.findall(r'href="#([a-z-]+)"', card.group(0)):
        assert f'id="{target}"' in page, target
    listed = (pages / "runs" / runs[MISREAD].key / "compared.html").read_text(encoding="utf-8")
    assert listed.count('<section class="finding-card"') == 1 and f'href="../../diff/{c.key}.html#' in listed


def test_the_state_lines_box_wraps_marks_its_masks_and_says_so(examined):
    from onetrace_console import explain, frame, views

    lines = "state: step s#1 read /home/someone/x.db at version 7\n"
    comparison = SimpleNamespace(verb=lambda name: SimpleNamespace(reports=[("diff.txt", "k")]))
    store = SimpleNamespace(get=lambda key: lines.encode("utf-8"))
    page = views.with_state_lines("<main></main>", comparison, store, "couldnt-check")
    examined(1, "planted box")
    assert '<mark data-masked="">&lt;local path&gt;</mark>' in page
    assert "verbatim except the marked spans" in views.STATE_LINES_LABEL and views.STATE_LINES_LABEL in html.unescape(
        page
    )
    sheet = frame.stylesheet().decode("utf-8")
    assert re.search(r"section\[data-section=sdk-state-lines\] pre\{white-space:pre-wrap", sheet)
    #: Each explanation the panel shows is labelled as a model's on its own line (B10).
    assert explain.AI_LINE == "AI-generated, may be wrong"
    assert 'data-explain="ai"><span class="ai">{escape(AI_LINE)}' in inspect.getsource(explain._one)


def test_the_trail_sits_right_under_the_run_head_or_the_crumbs(demo, examined):
    from onetrace_console.sealed import _element

    pages, _store, runs = demo
    folder = pages / "runs" / runs[MISREAD].key
    checked = 0
    for path in sorted(folder.glob("*.html")):
        page = path.read_text(encoding="utf-8")
        head = re.search(r'<section data-section="run-head"', page) or re.search(
            r'<p class="crumbs" data-section="crumbs"', page
        )
        assert head, path.name
        end = _element(page, head.start(), "section" if head.group(0).startswith("<section") else "p")
        #: A compact run head: the trail straight under its title block, before its "About this run's record".
        about = page.find('<details class="about-record"', head.start(), end)
        if about >= 0:
            trail = page.rfind('<nav class="trail" data-section="trail"', head.start(), about)
            assert trail >= 0 and page[trail:about].endswith("</ol></nav>"), (path.name, page[about - 80 : about])
            assert page[trail:about].count("<nav") == 1, path.name
        else:
            assert page[end:].startswith('<nav class="trail" data-section="trail"'), (path.name, page[end : end + 80])
        checked += 1
    examined(checked, "pages of one run")


def test_the_trail_is_a_bar_of_four_numbered_steps(demo, examined):
    """1.0.1: the trail as a step bar. Each step its number in a circle, then its name and its status line, unchanged;
    1.1 adds the fourth, Decide; four across, and at phone width two columns."""
    from onetrace_console import trail
    from onetrace_console.frame import stylesheet

    pages, _store, runs = demo
    folder = pages / "runs" / runs[MISREAD].key
    checked = 0
    for path in sorted(folder.glob("*.html")):
        nav = re.search(r'<nav class="trail" data-section="trail"[^>]*>(.*?)</nav>', path.read_text("utf-8"), re.S)
        assert nav, path.name
        steps = re.findall(
            r'<li data-trail-step="(\d)"(?: aria-current=step)?><span class="trail-num">(\d)</span> '
            r'<span class="trail-txt"><span class="trail-name">([^<]*)</span> <span class="trail-line">[^<]*</span> '
            r'<span class="trail-status">',
            nav.group(1),
        )
        assert [(n, m, name) for n, m, name in steps] == [
            (str(i), str(i), html.escape(step)) for i, step in enumerate(trail.STEPS, start=1)
        ], (path.name, nav.group(1)[:300])
        assert nav.group(1).count("<li ") == 4, path.name
        checked += 1
    sheet = stylesheet().decode("utf-8")
    #: Unscoped: on a sealed page the trail sits outside the content block (`.cp`), so a rule under `.cp` misses it.
    assert (
        "\nnav.trail ol{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(4,minmax(0,1fr))"
        in sheet
    )
    #: At phone width two columns (the phone screen's trail).
    assert "@media (max-width:600px){nav.trail ol{grid-template-columns:repeat(2,minmax(0,1fr))}}" in sheet
    assert ".cp nav.trail" not in sheet
    #: Out of `.cp`'s rules, and reaching the trail alone: no other page part moves with it.
    from onetrace_console.frame import PAGE_CSS, TRAIL_CSS

    assert "nav.trail" not in PAGE_CSS and TRAIL_CSS in sheet
    for selectors in re.findall(r"([^{}]+)\{[^{}]*\}", re.sub(r"@media[^{]*\{", "", TRAIL_CSS)):
        for selector in selectors.split(","):
            assert selector.strip().startswith("nav.trail"), selector
    examined(checked, "pages of one run")


def test_each_step_s_number_is_drawn_once(demo, examined):
    """The list draws no number of its own (`list-style:none`, in a rule every page's trail meets, not under `.cp`),
    and each step's text holds its number once, in its circle: never "1. 1. Locate the change"."""
    from onetrace_console.frame import stylesheet

    pages, _store, runs = demo
    folder = pages / "runs" / runs[MISREAD].key
    assert re.search(r"(?m)^nav\.trail ol\{list-style:none", stylesheet().decode("utf-8")), "the list numbers itself"
    checked = 0
    for path in sorted(folder.glob("*.html")):
        for n, _cur, text in _trail(path.read_text(encoding="utf-8")):
            words = text.split()
            assert words[0] == n and words[1] not in (n, f"{n}."), (path.name, text[:40])
            checked += 1
    examined(checked, "steps on the pages of one run")


def test_each_step_carries_the_mockup_s_short_line_and_keeps_its_own_status(demo, examined):
    """1.1 (map 03 #7, #8; phone-run #5): under each step's name, its short fixed line in the mockup's words, on every
    page of a run, sealed or not; the step's own status line, read from the record, stays under it."""
    from onetrace_console import trail

    pages, _store, runs = demo
    folder = pages / "runs" / runs[MISREAD].key
    want = ["Where runs first differ", "What the call recorded", "What it can prove", "A signed decision"]
    checked = 0
    for path in sorted(folder.glob("*.html")):
        nav = re.search(r'<nav class="trail" data-section="trail"[^>]*>(.*?)</nav>', path.read_text("utf-8"), re.S)
        assert nav, path.name
        got = re.findall(
            r'<span class="trail-line">([^<]*)</span> <span class="trail-status">(.*?)</span></span></li>', nav.group(1)
        )
        assert [g[0] for g in got] == want, (path.name, nav.group(1)[:400])
        assert all(re.sub(r"<[^>]+>", "", g[1]).strip() for g in got), path.name
        checked += 1
    assert list(trail.LINES) == want
    examined(checked, "pages of one run")
