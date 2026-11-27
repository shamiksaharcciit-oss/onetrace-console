"""P15's memory-changed pair, explained by lineage: the good run's `remember` node writes the policy back, and the
memory-changed run reads it (`examples/langgraph-demo/app.py`), so its different answer has a recorded cause.

Held on the demo built once a session (`shared_demo`), for `pzz-73-langgraph-claim-good` (A) against
`pzz-74-langgraph-claim-memory-changed` (B):

1. The step whose store read differs: `recall` in each run reads the same store, by the same key, and B's read has
   another value digest than A's.
2. B's read is A's write: the same store, key and value digest as a `state_writes` entry of A's `remember` step.
3. onetrace's own comparison of the pair, as the console stored it, names that write: B's `recall` read "written by
   run A at step" A's `remember` node.
4. B's `recall` step page names A first among the runs that wrote what it read, with an equal digest, linked to A's
   `remember` step page; the setting-changed run, which wrote the same value after B's read, is marked as later.

The comparison's own pages withhold their step-by-step verdicts (each run's records can't be checked: onetrace-auto
keeps a LangGraph store's values by digest only, `tests/test_short_answer.WITHHELD`), so the explanation is read from
the report the console stored and from the step page.
"""

from __future__ import annotations

import re

import pytest

A, B, LATER = (
    "pzz-73-langgraph-claim-good",
    "pzz-74-langgraph-claim-memory-changed",
    "pzz-75-langgraph-claim-setting-changed",
)


@pytest.fixture(scope="module")
def demo(shared_demo):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    runs = {r.run_id: r for r in store.runs()}
    return folder / "store" / "pages", store, runs


def _step(run, store, instance: str) -> dict:
    """The step of `run` whose receipt is the LangGraph node `instance` (`recall.1`, `remember.1`)."""
    from onetrace_console.stage_pages import _steps

    [step] = [s for s in _steps(run, store) if s["receipt"]["stage"].get("instance") == instance]
    return step


def test_the_recall_read_differs_and_is_the_good_run_s_remember_write(demo, examined):
    _pages, store, runs = demo
    [read_a] = _step(runs[A], store, "recall.1")["receipt"]["state_reads"]
    [read_b] = _step(runs[B], store, "recall.1")["receipt"]["state_reads"]
    writes = _step(runs[A], store, "remember.1")["receipt"]["state_writes"]
    examined(2 + len(writes), "reads and writes")
    assert (read_a["store"], read_a["key_digest"]) == (read_b["store"], read_b["key_digest"])
    assert read_a["digest"] != read_b["digest"]
    same = [
        w
        for w in writes
        if (w["store"], w["key_digest"], w["digest"]) == (read_b["store"], read_b["key_digest"], read_b["digest"])
    ]
    assert len(same) == 1, (read_b, writes)


def test_onetrace_s_comparison_names_the_good_run_s_remember_step_as_the_writer(demo, examined):
    from onetrace_console.compare import DIFF

    _pages, store, runs = demo
    [comparison] = [c for c in store.comparisons() if (c.run_a, c.run_b) == (runs[A].key, runs[B].key)]
    reports = dict(comparison.verb(DIFF).reports)
    text = store.get(reports["diff.txt"]).decode("utf-8")
    examined(1, "the pair's stored report")
    lines = [line for line in text.splitlines() if line.startswith("state: step langgraph.node#recall.1 read")]
    assert lines and all(line.endswith("written by run A at step langgraph.node#remember.1") for line in lines), lines


def writer_problems(page: str, first: str, later: str, href: str) -> list[str]:
    """What a recall page's lineage gets wrong: `first` not the first writer, with an equal digest, linked by `href`;
    `later` not marked as written after the read."""
    block = re.search(r'<div data-section="lineage">(.*?)</div>', page, re.S)
    if not block:
        return ["no lineage on the page"]
    items = re.findall(
        r'<li data-lineage-run="([0-9a-f]{64})"( data-lineage-later="")?>(.*?)</li>', block.group(1), re.S
    )
    out = []
    if [k for k, _later, _ in items][:1] != [first]:
        out.append(f"the first writer is {[k for k, _l, _ in items][:1]}, not {first}")
    else:
        _k, marked, said = items[0]
        if marked or "equal digest" not in said or href not in said:
            out.append("the first writer is not an equal digest, earlier, linked to its step")
    if [m for k, m, _ in items if k == later] != [' data-lineage-later=""']:
        out.append("the later writer is not marked as later")
    return out


def _recall_page(demo) -> tuple[str, str, str, str]:
    from onetrace_console.stage_pages import stage_page

    pages, store, runs = demo
    recall = _step(runs[B], store, "recall.1")
    remember = _step(runs[A], store, "remember.1")
    page = (pages / "runs" / runs[B].key / stage_page(str(recall["receipt"]["stage"]["index"]))).read_text(
        encoding="utf-8"
    )
    href = f'href="../{runs[A].key}/{stage_page(str(remember["receipt"]["stage"]["index"]))}"'
    return page, runs[A].key, runs[LATER].key, href


def test_the_memory_run_s_recall_page_names_the_good_run_first_as_the_writer(demo, examined):
    page, first, later, href = _recall_page(demo)
    examined(1, "the memory run's recall page")
    assert writer_problems(page, first, later, href) == []


def test_sabotage_the_good_run_dropped_or_the_later_mark_lost_is_named(demo, examined):
    page, first, later, href = _recall_page(demo)
    dropped = re.sub(rf'<li data-lineage-run="{first}"[^>]*>.*?</li>', "", page, count=1, flags=re.S)
    unmarked = page.replace(' data-lineage-later=""', "")
    examined(2, "planted pages")
    assert dropped != page and writer_problems(dropped, first, later, href)
    assert unmarked != page and "the later writer is not marked as later" in writer_problems(
        unmarked, first, later, href
    )
