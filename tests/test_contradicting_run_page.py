"""A run whose record contradicts itself (`records.state` no): its pages offer no comparison and no benchmark mark, and
its trail starts at step 3, "Start here" (the hard-case screen's rule, for every such run).

1. "What changed?" offers no comparison and says why, sending the reader to the record's check.
2. No "Mark as benchmark" is offered.
3. On the run's pages that count as step 1, the trail marks step 3 current, its line ending "Start here".
Checked on a planted run (the reference demo's second day with a stored output changed after its receipt, the first
day stored before it as its earlier run) and on the demo's p7-41.
"""

from __future__ import annotations

import html
import re
import shutil

import pytest

from tests.test_stage_pages import DEMO, _pages, _require_installed, _stored

P7_41 = "p7-41-cold-chain-decision-tampered"


@pytest.fixture
def planted(tmp_path, store):
    """Day 1 as it is, then day 2 with its first stored output changed after its receipt was written."""
    _require_installed()
    _stored(DEMO / "day-1", store)
    folder = tmp_path / "day-2"
    shutil.copytree(DEMO / "day-2", folder)
    out = sorted((folder / "artifacts").rglob("*.json"))[0]
    out.write_bytes(out.read_bytes().replace(b"{", b'{"tampered": "1", ', 1))
    return _stored(folder, store), store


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


def _check(page: str, name: str) -> None:
    from onetrace_console import trail, what_changed

    section = re.search(r'<section data-section="what-changed".*?</section>', page, re.S)
    assert section, name
    assert 'data-what-changed="contradicts"' in section.group(0), name
    assert 'data-what-changed="rule"' not in section.group(0) and "data-compare-post" not in section.group(0), name
    assert _text(what_changed.CONTRADICTS_HTML) in _text(section.group(0)), name
    assert "data-benchmark-post" not in page and 'data-section="benchmark"' not in page, name
    steps = _trail(page)
    assert [n for n, cur, _t in steps if cur] == ["3"], (name, steps)
    assert steps[2][2].endswith(trail.START_HERE), (name, steps[2])


def test_a_planted_contradicting_run_offers_no_comparison_and_starts_at_step_3(planted, examined):
    from onetrace_console import records

    run, store = planted
    assert records.state(run, store) == records.NO
    pages = _pages(run, store)
    examined(1, "the planted run's page")
    _check(pages["case.html"], "planted case.html")


def test_p7_41_offers_no_comparison_and_starts_at_step_3(shared_demo, examined):
    from onetrace_console import records
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    run = next(r for r in store.runs() if r.run_id == P7_41)
    assert records.state(run, store) == records.NO
    pages = folder / "store" / "pages" / "runs" / run.key
    examined(1, "p7-41's page")
    _check((pages / "case.html").read_text(encoding="utf-8"), "p7-41 case.html")


def test_a_run_whose_record_agrees_keeps_its_offer_and_step_1(shared_demo, examined):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    run = next(r for r in store.runs() if r.run_id == "pzz-67-invoice-agent-misread")
    page = (folder / "store" / "pages" / "runs" / run.key / "case.html").read_text(encoding="utf-8")
    examined(1, "pzz-67's page")
    assert 'data-what-changed="contradicts"' not in page
    assert [n for n, cur, _t in _trail(page) if cur] == ["1"]
