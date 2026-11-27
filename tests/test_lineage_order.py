"""The other runs that wrote what a step read, in the order their writes were recorded, and the ones recorded after the
read marked "wrote the same value later" (`store_state._lineage`, `run_index`).

When a write was recorded is its step's receipt's time (`time.ended`, else `time.started`), as the index keeps it
(`recorded`); when the read was is the reading step's, read the same way. A write with no recorded time is listed last,
and never marked. The words say an equal digest or version, never that the read came from the write.
"""

from __future__ import annotations

import re

from tests.test_step_kinds import _text

DIGEST = "sha256:" + "ab" * 32
READ_AT = "2026-11-12T13:00:00.000+00:00"


def _writer(key: str, run_id: str, recorded: str | None) -> dict:
    write = {"store": "tickets.notes", "key": "A-1001/1", "digest": DIGEST}
    if recorded is not None:
        write["recorded"] = recorded
    return {"key": key, "run_id": run_id, "steps": [{"name": "archive", "index": 2, "state_writes": [write]}]}


def _index(*runs: dict) -> dict:
    from onetrace_console import run_index

    return {"format": run_index.FORMAT, run_index.LINEAGE: "state_writes", "runs": list(runs)}


def _reader() -> dict:
    return {
        "state_reads": [{"store": "tickets.notes", "key": "A-1001/1", "digest": DIGEST, "found": "true"}],
        "time": {"started": READ_AT, "ended": READ_AT},
    }


def _drawn(index: dict) -> str:
    from onetrace_console import run_index
    from onetrace_console.store_state import _lineage

    with run_index.drawing(index):
        return _lineage(_reader(), "r" * 64)


def test_the_writers_are_listed_in_the_order_their_writes_were_recorded(examined):
    later = _writer("c" * 64, "run-later", "2026-11-12T14:00:00.000+00:00")
    unknown = _writer("d" * 64, "run-no-time", None)
    earlier = _writer("b" * 64, "run-earlier", "2026-11-12T12:00:00.000+00:00")
    drawn = _drawn(_index(later, unknown, earlier))
    listed = re.findall(r'<li data-lineage-run="([^"]+)"', drawn)
    examined(len(listed), "writers listed")
    assert listed == ["b" * 64, "c" * 64, "d" * 64], listed


def test_a_write_recorded_after_the_read_is_marked_wrote_the_same_value_later(examined):
    later = _writer("c" * 64, "run-later", "2026-11-12T14:00:00.000+00:00")
    earlier = _writer("b" * 64, "run-earlier", "2026-11-12T12:00:00.000+00:00")
    unknown = _writer("d" * 64, "run-no-time", None)
    drawn = _drawn(_index(later, earlier, unknown))
    rows = dict(re.findall(r'<li data-lineage-run="([^"]+)"(.*?)</li>', drawn, re.S))
    examined(len(rows), "writers read")
    assert "wrote the same value later" in _text(rows["c" * 64]), rows["c" * 64]
    assert "wrote the same value later" not in _text(rows["b" * 64]), rows["b" * 64]
    assert "wrote the same value later" not in _text(rows["d" * 64]), rows["d" * 64]
    assert all("equal digest" in _text(r) and "came from" not in _text(r) for r in rows.values()), rows


def test_the_index_keeps_when_each_write_was_recorded():
    from onetrace_console.run_index import _writes

    write = {"store": "tickets.notes", "key": "A-1001/1", "digest": DIGEST}
    ended = {"state_writes": [write], "time": {"started": "2026-11-12T13:52:22.000+00:00", "ended": READ_AT}}
    started = {"state_writes": [write], "time": {"started": READ_AT}}
    assert [w.get("recorded") for w in _writes(ended)] == [READ_AT]
    assert [w.get("recorded") for w in _writes(started)] == [READ_AT]
    assert [w.get("recorded") for w in _writes({"state_writes": [write]})] == [None]
