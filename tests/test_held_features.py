"""Two features of 1.2 are held in this build (`held`): switched off, and unreachable.

1. Both switches are off.
2. A run whose every failed row is about what it did, as onetrace-verify's next release marks such rows, reads as it did
   in 1.1: its check "contradicts", its state the record's "no", and no page of it says "Rule broken" or that the run
   broke a rule.
3. A child agent's run, linked in one process to the run and step that started it, names no parent, and the parent's
   pages list no child: no "Started by", no "Runs this step started", no turn tree.
4. No page of the demo names either, and neither's list page is drawn, so no address answers for it.
"""

from __future__ import annotations

import pytest

from onetrace_console import held
from tests import rule_rows
from tests.test_child_agents import HERE as CHILD_RUNS_FOLDER
from tests.test_child_agents import RUNS as CHILD_RUNS
from tests.test_rule_broken import _pages, _stored
from tests.test_service_link import _drawn, _store

#: What either feature would put on a page, in its own words.
RULE_BROKEN_WORDS = ("Rule broken", "broke a rule", "I-RULE-BROKEN", "The record is intact. The run broke")
CHILD_WORDS = (
    "Started by",
    "Runs this step started",
    "The turn and the runs it started",
    'data-section="started-by"',
    'data-section="child-runs"',
)


@pytest.fixture(autouse=True)
def _installed():
    from tests.test_checks import _require_installed

    _require_installed()


def test_both_are_off_in_this_build(examined):
    examined(2, "switches")
    assert held.RULE_BROKEN is False and held.CHILD_LINKS is False


def test_a_run_that_broke_a_rule_reads_as_it_did_in_1_1(monkeypatch, tmp_path, examined):
    from onetrace_console import checks, records
    from onetrace_console.store import Store

    rule_rows.mark(monkeypatch)
    store = Store(tmp_path / "store")
    run = _stored(rule_rows.BROKE_A_RULE, store)
    pages = _pages(run, store)
    examined(len(pages), "pages of a run that broke a rule")
    assert run.check_verdict == checks.CONTRADICTS
    assert records.state(run, store) == records.NO and records.RULE_BROKEN not in records.STATES
    for name, page in pages.items():
        assert not [w for w in RULE_BROKEN_WORDS if w in page], name


def test_a_child_run_names_no_parent_and_its_parent_lists_no_child(tmp_path, examined):
    from onetrace_console.service_link import keep_linked_checks

    store, keys = _store(tmp_path, {n: CHILD_RUNS_FOLDER / n for n in CHILD_RUNS})
    keep_linked_checks(store)
    pages = {(n, p): html for n in CHILD_RUNS for p, html in _drawn(store, keys[n]).items()}
    examined(len(pages), "pages of a turn and the runs it started")
    for where, page in pages.items():
        assert not [w for w in CHILD_WORDS if w in page], where


def test_no_page_of_the_demo_names_either_and_no_address_answers_for_them(shared_demo, examined):
    pages = shared_demo["folder"] / "store" / "pages"
    every = sorted(pages.rglob("*.html"))
    examined(len(every), "pages of the demo")
    assert not (pages / "executions-rule-broken.html").exists()
    assert not list(pages.glob("incidents-i-rule-broken*.html"))
    for path in every:
        text = path.read_text(encoding="utf-8")
        found = [w for w in RULE_BROKEN_WORDS + CHILD_WORDS if w in text]
        assert not found, (path.relative_to(pages).as_posix(), found)
