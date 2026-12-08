"""Memory lineage across runs, and its flags, read from the run index alone (`memory_lineage`, `run_index`).

1. The index keeps each step's store reads, as it keeps its writes, and each input's trust class with whether its
   stage marks it undeclared (format `onetrace-console-run-index/0.4`).
2. On the demo: P15's memory-changed run reads, by equal digest, what the good run wrote, one hop upstream; the good
   run's write is read one hop downstream by the memory-changed run; the setting-changed run's equal write, recorded
   after that read, is not its upstream.
3. Hops are bounded, 1 to 4, 2 by default: a planted chain of six runs shows the hop asked for, and no more.
4. The flags, from the record alone: a run that didn't hold up flags its writes, and every later read of an equal value
   through two hops; a write after a declared externally-sourced input is flagged as written after untrusted input,
   with "not proof the text was copied"; a write after an input of unknown trust (no class, or marked undeclared) gets
   the weaker flag; a store read is never counted as an input.
5. Coverage counts inputs with a recorded, declared class, and store reads apart.
"""

from __future__ import annotations

import pytest

A, B, LATER = (
    "pzz-73-langgraph-claim-good",
    "pzz-74-langgraph-claim-memory-changed",
    "pzz-75-langgraph-claim-setting-changed",
)


@pytest.fixture(scope="module")
def index(shared_demo):
    from onetrace_console import run_index
    from onetrace_console.store import Store

    store = Store(shared_demo["folder"] / "store" / "store")
    return run_index.build(store), store


def _run(index: dict, run_id: str) -> dict:
    [run] = [r for r in index["runs"] if r["run_id"] == run_id]
    return run


def test_the_index_keeps_each_step_s_reads_and_its_inputs_trust(index, examined):
    idx, _store = index
    recall = next(s for s in _run(idx, B)["steps"] if s.get("agent") == "recall")
    examined(1, "the memory run's recall step")
    assert idx["format"] == "onetrace-console-run-index/0.4"
    assert [r["store"] for r in recall.get("state_reads", [])] == ["langgraph:InMemoryStore"], recall
    assert recall.get("input_trust") and all(len(t) == 3 for t in recall["input_trust"]), recall


def test_the_memory_run_reads_what_the_good_run_wrote_one_hop_each_way(index, examined):
    from onetrace_console import memory_lineage as ml

    idx, _store = index
    good, memory = _run(idx, A)["key"], _run(idx, B)["key"]
    up, down = ml.upstream(idx, memory), ml.downstream(idx, good)
    examined(2, "directions")
    assert {(w["run_id"], how) for _r, _rd, w, _w, how in up[0]} == {(A, "digest")}, up
    assert len(up) == 1, "the good run read nothing a recorded run wrote: no second hop"
    assert (B, "digest") in {(r["run_id"], how) for _w, _wr, r, _rd, how in down[0]}, down


def _chain(n: int, *, trust=(("in", "operator-authored", False),)) -> dict:
    """A planted index: run r0 writes v0; run ri reads v(i-1) and writes vi, each recorded a minute after the last."""
    runs = []
    for i in range(n):
        at = f"2026-01-01T00:{i:02d}:00Z"
        step = {"index": "1", "name": "s", "input_trust": [list(t) for t in trust]}
        step["state_writes"] = [{"store": "kv", "key_digest": f"k{i}", "digest": f"v{i}", "recorded": at}]
        if i:
            step["state_reads"] = [{"store": "kv", "key_digest": f"k{i - 1}", "digest": f"v{i - 1}", "recorded": at}]
        runs.append({"key": f"r{i}", "run_id": f"run-{i}", "steps": [step]})
    return {"runs": runs}


@pytest.mark.parametrize("hops", [1, 2, 3, 4])
def test_hops_are_bounded_to_the_setting(hops, examined):
    from onetrace_console import memory_lineage as ml

    idx = _chain(6)
    up, down = ml.upstream(idx, "r5", hops), ml.downstream(idx, "r0", hops)
    examined(2, "directions")
    assert len(up) == hops and len(down) == hops
    assert [lvl[0][2]["key"] for lvl in up] == [f"r{5 - n}" for n in range(1, hops + 1)]


def test_a_hop_setting_out_of_range_is_the_default(examined):
    from onetrace_console import memory_lineage as ml

    examined(1, "setting")
    assert ml.DEFAULT_HOPS == 2 and ml.HOPS == (1, 2, 3, 4)
    assert len(ml.upstream(_chain(6), "r5", 9)) == 2


def test_a_run_that_didn_t_hold_up_flags_its_write_and_later_reads_two_hops_on(examined):
    from onetrace_console import memory_lineage as ml

    found = ml.flags(_chain(4), unheld={"r0"})
    examined(len(found), "flagged entries")
    assert ml.WRITTEN_BY_UNHELD in found[("r0", "1", "write", "kv k0")]
    assert ml.READ_FROM_UNHELD in found[("r1", "1", "read", "kv k0")]
    #: Two hops on, through r1, whose own record holds: an inherited flag, never "didn't hold up" (`INHERITED`).
    assert found[("r2", "1", "read", "kv k1")] == {ml.READ_FROM_INHERITED}
    assert found[("r1", "1", "write", "kv k1")] == {ml.INHERITED}
    assert "poison" not in " ".join(f for v in found.values() for f in v)


def test_untrusted_and_unknown_input_flag_the_writes_after_them(examined):
    from onetrace_console import memory_lineage as ml

    untrusted = ml.flags(_chain(1, trust=(("page", "externally-sourced", False),)), unheld=set())
    undeclared = ml.flags(_chain(1, trust=(("page", "externally-sourced", True),)), unheld=set())
    unclassed = ml.flags(_chain(1, trust=(("page", "", False),)), unheld=set())
    trusted = ml.flags(_chain(1), unheld=set())
    examined(4, "planted runs")
    assert untrusted[("r0", "1", "write", "kv k0")] == {ml.AFTER_UNTRUSTED}
    assert "not proof the text was copied" in ml.AFTER_UNTRUSTED
    #: Marked undeclared is unknown trust, whatever class it carries (rule (b)); no class is unknown too.
    assert undeclared[("r0", "1", "write", "kv k0")] == {ml.AFTER_UNKNOWN}
    assert unclassed[("r0", "1", "write", "kv k0")] == {ml.AFTER_UNKNOWN}
    assert trusted == {}


def test_a_store_read_is_never_an_input_and_is_counted_apart(examined):
    from onetrace_console import memory_lineage as ml

    idx = _chain(3, trust=(("in", "operator-authored", False), ("x", "", False)))
    found = ml.coverage(idx, ["r0", "r1", "r2"])
    examined(1, "coverage")
    assert found == {"inputs": 6, "classified": 3, "unknown": 3, "store_reads": 2}


def test_the_demo_s_flags_and_coverage(index, examined):
    from onetrace_console import memory_lineage as ml

    idx, store = index
    unheld = ml.didnt_hold_up(store)
    found = ml.flags(idx, unheld)
    ids = {r["key"]: r["run_id"] for r in idx["runs"]}
    examined(len(found), "flagged entries")
    #: P12's run broken on purpose wrote the vendor's note that every later P12 run read.
    assert "pzz-65-invoice-agent-permit-other-amount" in {ids[k] for k in unheld}
    readers = {ids[k] for (k, _s, side, _e), f in found.items() if side == "read" and ml.READ_FROM_UNHELD in f}
    assert {"pzz-66-invoice-agent-good", "pzz-68-invoice-agent-fingerprint-changed"} <= readers, readers
    #: P15's inputs are recorded by onetrace-auto with their trust undeclared: its writes carry the weaker flag.
    p15 = [k for k, v in ids.items() if v in (A, B, LATER)]
    assert ml.coverage(idx, p15)["classified"] == 0 and ml.coverage(idx, p15)["store_reads"] >= 3
    assert all(ml.AFTER_UNKNOWN in f for (k, _s, side, _e), f in found.items() if k in p15 and side == "write")
