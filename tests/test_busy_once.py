"""On Windows, a record another process holds past the bound costs the bound once per reading, not once per read.

The folder store reads a name another process holds under a bounded wait, then raises `storage.Busy`
(docs/design/storage_windows.md). Within one reading (`Store.reading`, one request's or one build's), a name that
was Busy is Busy again at once for the rest of that reading: a page set that reads one held record from many pages
waits the bound once. Outside a reading, and after any write, the name is read again, waiting as before.
"""

from __future__ import annotations

import time

import pytest

from onetrace_console import storage

#: A bound long enough to tell one wait from several, and short enough for the suite.
BOUND = 0.3


@pytest.fixture
def held(tmp_path, monkeypatch):
    """A store whose run record `cd…cd.json` another process holds for good, as on Windows; each bound waited out
    counted."""
    from pathlib import Path

    from onetrace_console.store import Store

    monkeypatch.setattr(storage, "_WINDOWS", True)
    monkeypatch.setattr(storage, "BUSY_SECONDS", BOUND)
    store = Store(tmp_path / "store")
    record = store.root / "runs" / f"{'cd' * 32}.json"
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text("{}", encoding="utf-8")
    real = Path.read_bytes

    def planted(self):
        if self == record:
            e = PermissionError(13, "The process cannot access the file because it is being used by another process")
            e.winerror = 32  # type: ignore[attr-defined]
            raise e
        return real(self)

    monkeypatch.setattr(Path, "read_bytes", planted)
    #: Each bound waited out: `Busy` is worded once each time the wait runs out (`storage._busy_words`).
    waits, words = [], storage._busy_words
    monkeypatch.setattr(storage, "_busy_words", lambda what: waits.append(what) or words(what))
    return store, f"{'cd' * 32}", waits


def _waits(waits: list[str]) -> int:
    return len(waits)


def test_within_one_reading_a_busy_record_waits_the_bound_once(held, examined):
    store, key, tries = held
    start = time.monotonic()
    with store.reading():
        assert store.runs() == () and any(key in u and "Busy" in u for u in store.unreadable_runs)
        for _ in range(5):
            with pytest.raises(storage.Busy):
                store.get_run(key)
        store.runs()
    took = time.monotonic() - start
    examined(7, "reads of one held record in one reading")
    assert _waits(tries) == 1, tries
    assert took < BOUND * 2, took


def test_outside_a_reading_and_after_a_write_the_record_is_read_again(held, examined):
    store, key, tries = held
    for _ in range(2):
        with pytest.raises(storage.Busy):
            store.get_run(key)
    assert _waits(tries) == 2, "outside a reading, each read waits"
    with store.reading():
        with pytest.raises(storage.Busy):
            store.get_run(key)
        store.put(b"a write")
        with pytest.raises(storage.Busy):
            store.get_run(key)
    examined(4, "reads outside a reading and either side of a write")
    assert _waits(tries) == 4, "a write forgets what the reading read"
