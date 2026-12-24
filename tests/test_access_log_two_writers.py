"""The access log without its lock, made certain: two writers held at the same point, so the damage
always happens, each kind on its own, and each named by what the console has to find it:

- **a broken chain**: both compose their entry from the same head, so two entries name one `prev`;
- **a write's error**: both replace the head at once, and Windows refuses the second (modelled), so a request fails;
- **a line over another**: a writer that is not an append lays its line over the other's (modelled), and the chain
  check names the line.

The earlier test let eight writers race and asserted only "an error, or a broken chain": it could pass by chance, and
the third kind made the chain check raise. With the lock, the same two writers do no damage.
"""

from __future__ import annotations

import contextlib
import os
import threading

import pytest

from onetrace_console import access_log
from onetrace_console import store as store_module

#: Long enough for both writers to reach the point; past it, with the lock held, the one waiting goes on alone.
MEET = 2.0


def _two(log) -> list[str]:
    errors, threads = [], []

    def one(i):
        try:
            #: Two lines of two lengths: one laid over the other leaves part of the longer.
            log.append(principal="anonymous", method="GET", path=f"/w{i}" + "-" * (40 * i), status=200)
        except BaseException as e:  # noqa: BLE001 - counted
            errors.append(type(e).__name__)

    for i in range(2):
        threads.append(threading.Thread(target=one, args=(i,)))
    for t in threads:
        t.start()
    for t in threads:
        t.join(30)
    return errors


def _meet():
    barrier = threading.Barrier(2, timeout=MEET)

    def wait():
        with contextlib.suppress(threading.BrokenBarrierError):
            barrier.wait()

    return wait


def _unlocked(monkeypatch, locked: bool):
    if not locked:
        monkeypatch.setattr(access_log, "_APPEND_LOCK", contextlib.nullcontext())


@pytest.mark.parametrize("locked", [False, True])
def test_two_writers_composing_from_one_head_break_the_chain_unless_locked(tmp_path, monkeypatch, locked, examined):
    _unlocked(monkeypatch, locked)
    log = access_log.AccessLog(tmp_path / "log", max_segment_bytes=10_000_000)
    log.append(principal="anonymous", method="GET", path="/first", status=200)
    meet, real = _meet(), access_log._canonical_json

    def composed(entry):
        meet()  #: both hold an entry naming the same head
        return real(entry)

    monkeypatch.setattr(access_log, "_canonical_json", composed)
    errors = _two(log)
    ok, why = log.verify_chain()
    examined(2, "writers")
    assert errors == []
    if locked:
        assert ok, why
    else:
        #: Unlocked, two writers break the chain in one of two ways: both entries name the same head ("prev="), or their
        #: appends interleave and a line is torn (Windows appends by a seek and a write; windows-longpaths, 22 Dec).
        assert ok is False and ("prev=" in why) != ("cannot be read as an entry" in why), why


@pytest.mark.parametrize("windows", [False, True], ids=["posix", "windows"])
@pytest.mark.parametrize("locked", [False, True])
def test_two_writers_replacing_the_head_at_once_fail_a_request_unless_locked(
    tmp_path, monkeypatch, locked, windows, examined
):
    """The clash is Windows' own (access denied on a replace), which the Windows path waits out and tries again
    (`storage._held_back`) for `BUSY_SECONDS`: here none, so on both paths the loser's request fails unless the
    append lock keeps them apart."""
    from onetrace_console import storage

    _unlocked(monkeypatch, locked)
    monkeypatch.setattr(storage, "_WINDOWS", windows)
    monkeypatch.setattr(storage, "BUSY_SECONDS", 0.0)
    log = access_log.AccessLog(tmp_path / "log", max_segment_bytes=10_000_000)
    meet, tried, busy, real = _meet(), _meet(), threading.Lock(), os.replace
    #: Whether each replace had the head to itself: a clash is one that didn't.
    had: list[bool] = []

    def replace(src, dst):
        meet()  #: both are replacing the head now
        got = busy.acquire(blocking=False)
        had.append(got)
        tried()  #: and both have tried before either is done
        if not got:
            raise PermissionError(13, "Access is denied", os.fspath(dst))
        try:
            real(src, dst)
        finally:
            busy.release()

    monkeypatch.setattr(store_module.os, "replace", replace)
    errors = _two(log)
    examined(2, "writers")
    if locked:
        assert errors == [] and log.verify_chain()[0]
        assert had == [True, True]
    else:
        assert errors == ["AccessLogExhausted"], errors
        #: A real clash: the two replaces met, and one found the head taken.
        assert sorted(had) == [False, True], had


@pytest.mark.parametrize("locked", [False, True])
def test_a_writer_laying_its_line_over_another_is_named_unless_locked(tmp_path, monkeypatch, locked, examined):
    _unlocked(monkeypatch, locked)
    log = access_log.AccessLog(tmp_path / "log", max_segment_bytes=10_000_000)
    meet, longer_written = _meet(), _meet()

    class AtOpen:
        """A segment written where it ended when the writer opened it, not at its end as an append is."""

        def __init__(self, path, mode):
            self.path, self.at = path, (os.path.getsize(path) if os.path.exists(path) else 0)

        def __enter__(self):
            meet()  #: both opened the segment where it ended
            return self

        def write(self, data):
            #: The longer line first, then the shorter over it: part of the longer is left after it.
            short = b"/w0" in data
            if short:
                longer_written()
            with open(self.path, "r+b" if os.path.exists(self.path) else "wb") as f:
                f.seek(self.at)
                f.write(data)
            if not short:
                longer_written()

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(access_log, "open", AtOpen, raising=False)
    errors = _two(log)
    ok, why = access_log.AccessLog(tmp_path / "log", max_segment_bytes=10_000_000).verify_chain()
    examined(2, "writers")
    assert errors == []
    if locked:
        assert ok, why
    else:
        assert ok is False and ": line " in why, why
