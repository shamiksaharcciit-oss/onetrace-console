"""A run page's compact head, as the run screens draw it (`run_head`, `trail`): its crumbs, the
trail as the step bar directly under them, an eyebrow and the page's title line; the rest of the old head in one closed "About this run's record".

1. "What changed": when it ran as the eyebrow, the run's id as the title, its declared stages under it. "Proof" and the
   answer page: the run's name as the eyebrow and the page's own title.
2. The trail comes straight after the crumbs, before anything else of the head.
3. The rest of the old head moves, whole, into one closed `<details>`: the sub lines, the four rungs, the run's tabs,
   and the row of the page's views. Nothing is removed: every tab's address is still on the page.
"""

from __future__ import annotations

import html
import re

import pytest

PZZ_67 = "pzz-67-invoice-agent-misread"
P9_46 = "p9-46-torque-baseline"
VIEWS = ("answer.html", "case.html", "proof.html")


def _text(part: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", part)).split())


def _about(page: str) -> str:
    from onetrace_console.sealed import _element

    m = re.search(r'<details class="about-record" data-section="about-record">', page)
    assert m, "no About this run's record"
    return page[m.start() : _element(page, m.start(), "details")]


@pytest.fixture(scope="module")
def pages(shared_demo):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    out = {}
    for run_id in (PZZ_67, P9_46):
        run = next(r for r in store.runs() if r.run_id == run_id)
        for view in VIEWS:
            out[(run_id, view)] = (folder / "store" / "pages" / "runs" / run.key / view).read_text(encoding="utf-8")
    return out


def test_the_eyebrow_and_title_line_of_each_view(pages, examined):
    from onetrace_console import run_head

    examined(len(pages), "run pages")
    for (run_id, view), page in pages.items():
        brow = _text(re.search(r'<p class="eyebrow" data-eyebrow="runs">(.*?)</p>', page, re.S).group(1))
        title = _text(re.search(r'<h1 class="run-title">(.*?)</h1>', page, re.S).group(1))
        own = {"proof.html": run_head.PROOF_TITLE, "answer.html": run_head.ANSWER_TITLE}.get(view)
        if own:
            assert (brow, title) == (run_id, own), (run_id, view)
        else:
            assert brow.startswith("Run · ran ") and title == run_id, (run_id, view)


def test_the_trail_comes_straight_after_the_crumbs(pages, examined):
    examined(len(pages), "run pages")
    for (run_id, view), page in pages.items():
        title = page.index('class="run-title"')
        trail = page.index('<nav class="trail" data-section="trail"')
        about = page.index('data-section="about-record"')
        assert trail < title < about, (run_id, view)
        assert page[:trail].endswith("</p>") and page.rindex('<p class="crumbs">', 0, trail) == page.rindex(
            "<p ", 0, trail
        )
        between = page[title:about]
        assert 'class="sub"' not in between and 'class="seals"' not in between and 'class="tabs"' not in between


def test_the_rest_of_the_head_is_in_one_closed_details(pages, examined):
    from onetrace_console import run_head

    examined(len(pages), "run pages")
    for (run_id, view), page in pages.items():
        assert page.count('data-section="about-record"') == 1, (run_id, view)
        about = _about(page)
        assert not re.match(r"<details[^>]* open", about)
        assert _text(re.search(r"<summary>(.*?)</summary>", about, re.S).group(1)) == run_head.ABOUT
        assert 'class="sub"' in about and '<nav class="tabs"' in about, (run_id, view)
        if view != "answer.html":
            assert 'class="seals"' in about and '<nav data-section="views"' in about, (run_id, view)
            assert '<nav data-section="views"' not in page.replace(about, ""), (run_id, view)


def test_every_tab_address_is_still_on_the_page(pages, examined):
    examined(len(pages), "run pages")
    for (run_id, view), page in pages.items():
        about = _about(page)
        for href in re.findall(r'<nav class="tabs"[^>]*>(.*?)</nav>', about, re.S):
            assert re.findall(r'href="([^"]+)"', href), (run_id, view)
        if view == "case.html":
            assert 'href="proof.html"' in about, (run_id, view)
