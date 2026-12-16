"""The memory-flags file, `onetrace-console-memory-flags/1`: the console's memory-flags interface, which readers match on.

1. Each of the four flags by its rule, with its basis: a write of a run that didn't hold up; a write at or after the
   step where its run read a value equal to a flagged write, through any number of runs (and none before it); a write
   at or after a step that read externally-sourced input; and after input of unknown trust (no class, or undeclared).
2. The same flags on the same writes as the pages' own rule (`memory_lineage.flags`).
3. `covers`: the judged runs within N hops; a run whose own verification wasn't run is not in it and has no flag.
4. Flags sorted by run, step and write; hops outside 1 to 4 refused.
5. No stored value, plain key or verdict word in the file, and the file read back equal.
"""

from __future__ import annotations

import importlib
import importlib.util
import json

import pytest


def _mf():
    assert importlib.util.find_spec("onetrace_console.memory_flags") is not None, "the console has no memory_flags"
    return importlib.import_module("onetrace_console.memory_flags")


def _w(key: str, digest: str, **more) -> dict:
    return {"store": "notes", "key_digest": key, "digest": digest, **more}


def _r(key: str, digest: str, **more) -> dict:
    return {"store": "notes", "key_digest": key, "digest": digest, **more}


def _step(name: str, at: int, writes=(), reads=(), trust=()) -> dict:
    s: dict = {"name": name, "index": str(at)}
    if writes:
        s["state_writes"] = list(writes)
    if reads:
        s["state_reads"] = list(reads)
    if trust:
        s["input_trust"] = [list(t) for t in trust]
    return s


def _run(key: str, *steps) -> dict:
    return {"key": key, "run_id": f"run-{key}", "chain_head": f"head-{key}", "steps": list(steps)}


def _doc(index, run_key, hops=4, unheld=(), judged=None, verdicts=None):
    judged = {r["key"] for r in index["runs"]} if judged is None else set(judged)
    return _mf().document(
        index, run_key, hops, set(unheld), judged, verdicts or {}, "1.3.0", "2026-12-14T00:00:00Z", (0, 7)
    )


def _flags(doc, run=None):
    return [(f["run"], f["step"], f["write"], f["flag"]) for f in doc["flags"] if run is None or f["run"] == run]


#: A wrote k1=d1 and didn't hold up; B read it at its step 2 and wrote k2=d2 at steps 1 and 3; C read k2=d2.
CHAIN = {
    "runs": [
        _run("A", _step("write", 1, writes=[_w("k1", "d1")])),
        _run(
            "B",
            _step("before", 1, writes=[_w("k9", "d9")]),
            _step("read", 2, reads=[_r("k1", "d1")]),
            _step("after", 3, writes=[_w("k2", "d2")]),
        ),
        _run("C", _step("read", 1, reads=[_r("k2", "d2")]), _step("write", 2, writes=[_w("k3", "d3")])),
    ]
}


def test_a_write_of_a_run_that_didn_t_hold_up_is_flagged_with_its_verdict(examined):
    doc = _doc(CHAIN, "A", unheld={"A"}, verdicts={"A": "Contradicts its record"})
    examined(1, "unheld run")
    flag = next(f for f in doc["flags"] if f["run"] == "run-A")
    assert (flag["flag"], flag["label"], flag["step"], flag["write"]) == (
        "written_by_unheld",
        "written by a run that didn't hold up",
        "write",
        0,
    )
    assert flag["basis"] == {"verdict": "Contradicts its record", "link": "same run"}


def test_a_write_after_a_flagged_read_is_flagged_through_runs_and_none_before_it(examined):
    doc = _doc(CHAIN, "A", unheld={"A"})
    examined(3, "runs")
    assert _flags(doc, "run-B") == [("run-B", "after", 0, "written_after_flagged_read")]
    b = next(f for f in doc["flags"] if f["run"] == "run-B")
    assert b["basis"] == {
        "read_step": "read",
        "read": 0,
        "source": {"run": "run-A", "chain_head": "head-A", "step": "write", "write": 0, "flag": "written_by_unheld"},
        "link": "equal digest",
    }
    assert _flags(doc, "run-C") == [("run-C", "write", 0, "written_after_flagged_read")]
    c = next(f for f in doc["flags"] if f["run"] == "run-C")
    assert c["basis"]["source"] == {
        "run": "run-B",
        "chain_head": "head-B",
        "step": "after",
        "write": 0,
        "flag": "written_after_flagged_read",
    }


def test_an_equal_version_is_said_as_such():
    index = {
        "runs": [
            _run("A", _step("w", 1, writes=[_w("k1", "x", version="7")])),
            _run("B", _step("r", 1, reads=[_r("k1", "y", version="7")]), _step("w", 2, writes=[_w("k2", "d2")])),
        ]
    }
    doc = _doc(index, "A", unheld={"A"})
    assert next(f for f in doc["flags"] if f["run"] == "run-B")["basis"]["link"] == "equal version"


def test_writes_after_untrusted_and_after_unknown_input_are_flagged_with_the_input_s_step(examined):
    index = {
        "runs": [
            _run(
                "A",
                _step("clean", 1, writes=[_w("k0", "d0")], trust=[("q", "internal", False)]),
                _step("fetch", 2, trust=[("page", "externally-sourced", False)]),
                _step("note", 3, writes=[_w("k1", "d1")]),
            ),
            _run(
                "B",
                _step("guess", 1, trust=[("x", "", False)]),
                _step("w", 2, writes=[_w("k2", "d2")]),
                _step("marked", 3, trust=[("y", "externally-sourced", True)]),
            ),
        ]
    }
    doc = _doc(index, "A", hops=1, judged={"A"})
    examined(2, "runs")
    assert _flags(doc) == [("run-A", "note", 0, "after_untrusted_input")]
    assert doc["flags"][0]["basis"] == {"input_step": "fetch", "trust_class": "externally-sourced", "link": "same run"}
    doc_b = _doc(index, "B", hops=1, judged={"B"})
    assert _flags(doc_b) == [("run-B", "w", 0, "after_unknown_trust")]
    assert doc_b["flags"][0]["basis"] == {
        "input_step": "guess",
        "trust_class": None,
        "undeclared": False,
        "link": "same run",
    }
    assert doc["flags"][0]["label"] == "memory written after untrusted input (not proof the text was copied)"
    assert doc_b["flags"][0]["label"] == "written after input of unknown trust"


def test_the_file_flags_the_writes_the_pages_rule_flags(examined):
    from onetrace_console import memory_lineage as ml

    index = {
        "runs": [
            *CHAIN["runs"],
            _run(
                "D", _step("t", 1, trust=[("i", "externally-sourced", False)]), _step("w", 2, writes=[_w("k4", "d4")])
            ),
        ]
    }
    doc = _doc(index, "A", unheld={"A"})
    covered = {c["run"].removeprefix("run-") for c in doc["covers"]}
    pages = ml.flags(index, {"A"})
    want = {
        (run, int(step), store_key, name)
        for (run, step, side, store_key), labels in pages.items()
        if side == "write" and run in covered
        for label in labels
        for name in [_mf().NAMES[label]]
    }
    by_id = {r["run_id"]: r for r in index["runs"]}
    got = set()
    for f in doc["flags"]:
        run = by_id[f["run"]]
        step = next(s for s in run["steps"] if s["name"] == f["step"])
        w = step["state_writes"][f["write"]]
        got.add((run["key"], int(step["index"]), f"{w['store']} {w['key_digest']}", f["flag"]))
    examined(len(want), "flagged writes")
    assert got == want


def test_covers_is_the_judged_runs_within_the_hops_and_an_unjudged_run_has_no_flag(examined):
    doc = _doc(CHAIN, "A", hops=1, unheld={"A"})
    examined(1, "export")
    assert [c["run"] for c in doc["covers"]] == ["run-A", "run-B"]
    assert {f["run"] for f in doc["flags"]} == {"run-A", "run-B"}
    unjudged = _doc(CHAIN, "A", hops=2, unheld={"A"}, judged={"A", "B"})
    assert [c["run"] for c in unjudged["covers"]] == ["run-A", "run-B"]
    assert all(f["run"] != "run-C" for f in unjudged["flags"])
    assert unjudged["covers"][0] == {"run": "run-A", "chain_head": "head-A"}


def test_flags_are_sorted_by_run_step_and_write_and_hops_outside_one_to_four_are_refused(examined):
    index = {
        "runs": [
            _run("Z", _step("b", 2, writes=[_w("k1", "d1"), _w("k2", "d2")]), _step("a", 1, writes=[_w("k3", "d3")])),
            _run("Y", _step("only", 1, writes=[_w("k4", "d4")])),
        ]
    }
    doc = _doc(index, "Z", unheld={"Z", "Y"})
    examined(len(doc["flags"]), "flags")
    keys = [(f["run"], f["step"], f["write"]) for f in doc["flags"]]
    assert keys == [("run-Z", "a", 0), ("run-Z", "b", 0), ("run-Z", "b", 1)]
    for hops in (0, 5):
        with pytest.raises(ValueError):
            _doc(index, "Z", hops=hops)


def test_the_file_holds_no_value_plain_key_or_verdict_word_and_reads_back_equal(examined):
    index = {
        "runs": [
            _run(
                "A",
                _step(
                    "w",
                    1,
                    writes=[{"store": "notes", "key": "the-secret-key", "digest": "d-secret", "version": "v-secret"}],
                ),
            ),
            _run(
                "B",
                _step("r", 1, reads=[{"store": "notes", "key": "the-secret-key", "digest": "d-secret"}]),
                _step("w", 2, writes=[_w("k2", "d2")]),
            ),
        ]
    }
    doc = _doc(index, "A", unheld={"A"}, verdicts={"A": "Contradicts its record"})
    text = json.dumps(doc, ensure_ascii=False)
    examined(1, "file")
    assert doc["format"] == "onetrace-console-memory-flags/1" and doc["flags"]
    for planted in ("the-secret-key", "d-secret", "v-secret"):
        assert planted not in text, planted
    for word in ("poisoned", "safe", "clean"):
        assert word not in text.lower(), word
    assert json.loads(text) == doc
    assert set(doc) == {"format", "console_version", "checked_up_to", "made_at", "hops", "covers", "flags"}
