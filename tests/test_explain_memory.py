"""Explain's packet gains the runs' memory (`explain.memory_packet`, `explain.MEMORY_FILE`): an interface for
onetrace-explain 0.4.0, written beside the two runs and the report each time a packet is prepared.

1. P15's memory pair: run B read what run A wrote; B's upstream, at hop 1, names A, with an equal digest.
2. P12's good run read what the run broken on purpose wrote: its read carries "read from a run that didn't hold up".
3. Preparing a packet writes the file, as `memory_packet` makes it.
4. A store holding no run lists each side with no reads, writes or runs either way.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest


@pytest.fixture(scope="module")
def demo(shared_demo):
    from onetrace_console.store import Store

    store = Store(shared_demo["folder"] / "store" / "store")
    return store, {r.run_id: r.key for r in store.runs()}


def _pair(store, ids, a: str, b: str):
    [c] = [c for c in store.comparisons() if (c.run_a, c.run_b) == (ids[a], ids[b])]
    return c


def test_the_memory_pair_s_b_names_a_upstream(demo, examined):
    from onetrace_console import explain
    from onetrace_console import memory_lineage as ml

    store, ids = demo
    got = explain.memory_packet(
        _pair(store, ids, "pzz-73-langgraph-claim-good", "pzz-74-langgraph-claim-memory-changed"), store
    )
    examined(len(got["runs"]), "runs")
    assert got["format"] == explain.MEMORY_FORMAT and got["hops"] == ml.DEFAULT_HOPS and got["index"]
    assert got["words"] == "equality of recorded values, not a cause"
    b = got["runs"]["b"]
    assert b["run_id"] == "pzz-74-langgraph-claim-memory-changed" and b["reads"]
    assert {h["run_id"] for h in b["upstream"][0]} == {"pzz-73-langgraph-claim-good"}
    assert {h["equal"] for h in b["upstream"][0]} == {"digest"}
    assert got["runs"]["a"]["writes"]


def test_the_good_run_s_read_is_flagged_as_read_from_a_run_that_did_not_hold_up(demo, examined):
    from onetrace_console import explain
    from onetrace_console import memory_lineage as ml

    store, ids = demo
    got = explain.memory_packet(_pair(store, ids, "pzz-66-invoice-agent-good", "pzz-67-invoice-agent-misread"), store)
    flags = [f for f in got["runs"]["a"]["flags"] if f["side"] == "read"]
    examined(len(flags), "flagged reads")
    assert any(ml.READ_FROM_UNHELD in f["flags"] for f in flags), flags


def test_preparing_a_packet_writes_the_file(demo, tmp_path, examined):
    from onetrace_console import explain

    store, ids = demo
    c = _pair(store, ids, "pzz-73-langgraph-claim-good", "pzz-74-langgraph-claim-memory-changed")
    explain._prepare(c, store, tmp_path / "c")
    written = json.loads((tmp_path / "c" / explain.MEMORY_FILE).read_text(encoding="utf-8"))
    examined(1, "file")
    assert written == json.loads(json.dumps(explain.memory_packet(c, store)))


def test_a_store_holding_no_run_lists_nothing_either_way(tmp_path, examined):
    from onetrace_console import explain
    from onetrace_console.store import Store

    got = explain.memory_packet(SimpleNamespace(run_a="a" * 64, run_b="b" * 64), Store(tmp_path / "store"))
    examined(len(got["runs"]), "sides")
    for side in got["runs"].values():
        assert side["reads"] == side["writes"] == side["upstream"] == side["downstream"] == side["flags"] == []


def test_memory_json_is_written_as_bytes_whatever_the_platform_s_newline(demo, tmp_path, monkeypatch, examined):
    """`memory.json` is written as bytes, as the rest of `_prepare` writes: with text mode writing Windows' newline,
    the file still has no CR byte, and its bytes are the packet's JSON exactly."""
    import pathlib

    from onetrace_console import explain

    real = pathlib.Path.write_text

    def as_on_windows(self, data, encoding=None, errors=None, newline=None):
        return real(self, data, encoding=encoding, errors=errors, newline="\r\n" if newline is None else newline)

    monkeypatch.setattr(pathlib.Path, "write_text", as_on_windows)
    store, ids = demo
    c = _pair(store, ids, "pzz-73-langgraph-claim-good", "pzz-74-langgraph-claim-memory-changed")
    explain._prepare(c, store, tmp_path / "c")
    data = (tmp_path / "c" / explain.MEMORY_FILE).read_bytes()
    examined(1, "memory.json written with text mode set to Windows' newline")
    assert b"\r" not in data
    assert data == (json.dumps(explain.memory_packet(c, store), indent=1, sort_keys=True) + "\n").encode("utf-8")
