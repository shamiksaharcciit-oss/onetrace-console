"""A withheld comparison's Proof page carries onetrace's own state lines (`views.with_state_lines`).

1. P15's memory pair is withheld (each run's records can't be checked); its Proof page has one sentence saying why, then
   onetrace's `state:` lines in a box labelled as onetrace's words, byte for byte as the `diff.txt` stored with the
   comparison holds them.
2. A pair that isn't withheld has no such section.
3. A local path in a line is masked, as the packs mask one; nothing else in the line changes.
"""

from __future__ import annotations

import html
import re
from types import SimpleNamespace

import pytest

A, B = "pzz-73-langgraph-claim-good", "pzz-74-langgraph-claim-memory-changed"


@pytest.fixture(scope="module")
def demo(shared_demo):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    return folder / "store" / "pages", Store(folder / "store" / "store")


def _pair(store, a: str, b: str):
    ids = {r.run_id: r.key for r in store.runs()}
    [c] = [c for c in store.comparisons() if (c.run_a, c.run_b) == (ids[a], ids[b])]
    return c


def test_the_withheld_pair_s_proof_carries_onetrace_s_lines_byte_for_byte(demo, examined):
    from onetrace_console import views
    from onetrace_console.compare import DIFF

    pages, store = demo
    c = _pair(store, A, B)
    stored = store.get(dict(c.verb(DIFF).reports)["diff.txt"]).decode("utf-8")
    #: onetrace's own line starts (`onetrace.state_compare`).
    want = [line for line in stored.splitlines() if line.startswith(("state:", "state at open:", "source age:"))]
    proof = (pages / "diff" / views.proof_name(f"{c.key}.html")).read_text(encoding="utf-8")
    section = re.search(r'<section data-section="sdk-state-lines">(.*?)</section>', proof, re.S)
    examined(len(want), "onetrace's state lines")
    assert want and section, "no state lines on the withheld pair's Proof"
    assert views.STATE_LINE_STARTS == ("state:", "state at open:", "source age:")
    assert views.STATE_LINES_WHY["couldnt-check"] in html.unescape(section.group(1))
    assert views.STATE_LINES_LABEL in html.unescape(section.group(1))
    shown = html.unescape(re.search(r"<pre[^>]*>(.*?)</pre>", section.group(1), re.S).group(1))
    assert shown.split("\n") == want
    assert "written by run A at step langgraph.node#remember.1" in shown


def test_a_pair_that_is_not_withheld_has_no_state_lines_section(demo, examined):
    from onetrace_console import views

    pages, store = demo
    c = _pair(store, "pzz-66-invoice-agent-good", "pzz-67-invoice-agent-misread")
    proof = (pages / "diff" / views.proof_name(f"{c.key}.html")).read_text(encoding="utf-8")
    examined(1, "a pair's Proof")
    assert 'data-section="sdk-state-lines"' not in proof


def test_a_local_path_in_a_line_is_masked_and_nothing_else_changes(examined):
    from onetrace_console import views

    text = (
        "baseline   a  run-a  (run)\n"
        "state: step s#1 read /home/someone/.cache/store.db (key sha256:ab) at version 7: written outside the recorded runs\n"
        "state at open: C:\\Users\\someone\\store.db against kv\n"
        "source age: run A: the retrieved documents were last modified between 2026-01-01 and 2026-01-02\n"
    )
    store = SimpleNamespace(get=lambda key: text.encode("utf-8"))
    comparison = SimpleNamespace(verb=lambda name: SimpleNamespace(reports=[("diff.txt", "k")]))
    lines = views.state_lines(comparison, store)
    examined(len(lines), "planted lines")
    assert lines == [
        "state: step s#1 read <local path> (key sha256:ab) at version 7: written outside the recorded runs",
        "state at open: <local path> against kv",
        "source age: run A: the retrieved documents were last modified between 2026-01-01 and 2026-01-02",
    ]
    for line in lines:
        assert "someone" not in line and "/home" not in line
