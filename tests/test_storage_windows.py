"""The folder store where another process holds the same name, as on Windows (docs/design/storage_windows.md): a
replace or a read that meets `PermissionError` tries again for a bounded time, then raises `storage.Busy`; an upload
meeting it is answered 503 with Retry-After, its claim let go. Run on Linux by planted `PermissionError`s, with the
backend's Windows path on."""

from __future__ import annotations

import json
import sys
import time
import types
import urllib.error
import urllib.request

import pytest

from onetrace_console import storage
from tests.http_limits import limit

#: A short bound for the tests: the planted errors either stop within it or outlast it.
BOUND = 0.2
#: What the backend raises past the bound, and its longest wait between tries.
BUSY = getattr(storage, "Busy", type("NoBusy", (Exception,), {}))
MOST_WAIT = getattr(storage, "MOST_WAIT", 0.05)


@pytest.fixture
def windows(monkeypatch):
    monkeypatch.setattr(storage, "_WINDOWS", True, raising=False)
    monkeypatch.setattr(storage, "BUSY_SECONDS", BOUND, raising=False)


def _failing(monkeypatch, target, attr: str, times: int | None, winerror: int = 32):
    """`target.attr` raising PermissionError, with Windows' error number `winerror` as Windows sets it (32, a sharing
    violation, unless said), its first `times` calls (every call for None); the calls counted."""
    real = getattr(target, attr)
    calls = []

    def planted(*args, **kwargs):
        calls.append(args)
        if times is None or len(calls) <= times:
            e = PermissionError(13, "Access is denied")
            e.winerror = winerror
            raise e
        return real(*args, **kwargs)

    monkeypatch.setattr(target, attr, planted)
    return calls


def test_a_replace_meeting_another_process_s_hold_tries_again_and_writes(tmp_path, windows, monkeypatch):
    b = storage.FolderBackend(tmp_path)
    b.replace("runs/a.json", b"old")
    calls = _failing(monkeypatch, storage.os, "replace", 3)
    assert b.replace("runs/a.json", b"new") == storage.version_of(b"new")
    assert len(calls) == 4 and b.read("runs/a.json") == (b"new", storage.version_of(b"new"))
    assert b.list("runs/") == ["runs/a.json"], "no temporary file left"


def test_a_read_meeting_a_replace_under_way_tries_again_and_reads_whole(tmp_path, windows, monkeypatch):
    b = storage.FolderBackend(tmp_path)
    b.replace("runs/a.json", b"bytes")
    calls = _failing(monkeypatch, storage.Path, "read_bytes", 2)
    assert b.read("runs/a.json") == (b"bytes", storage.version_of(b"bytes"))
    assert len(calls) == 3


@pytest.mark.parametrize("what", ["replace", "read"])
def test_a_name_held_past_the_bound_is_busy_within_the_bound_and_one_wait(tmp_path, windows, monkeypatch, what):
    b = storage.FolderBackend(tmp_path)
    b.replace("runs/a.json", b"old")
    if what == "replace":
        _failing(monkeypatch, storage.os, "replace", None)
    else:
        _failing(monkeypatch, storage.Path, "read_bytes", None)
    started = time.monotonic()
    with pytest.raises(BUSY, match=r"runs/a\.json.*in use.*0\.2 seconds.*again") as got:
        b.replace("runs/a.json", b"new") if what == "replace" else b.read("runs/a.json")
    took = time.monotonic() - started
    assert BOUND <= took < BOUND + MOST_WAIT + 0.5, took
    assert isinstance(got.value, storage.StorageError) and isinstance(got.value.__cause__, PermissionError)
    assert b.list("runs/") == ["runs/a.json"], "no temporary file left"


def test_off_windows_a_permission_error_is_the_folder_s_own_and_raised_at_once(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "_WINDOWS", False, raising=False)
    b = storage.FolderBackend(tmp_path)
    calls = _failing(monkeypatch, storage.os, "replace", None)
    with pytest.raises(PermissionError):
        b.replace("runs/a.json", b"new")
    assert len(calls) == 1


def test_the_windows_lock_is_tried_within_the_bound_then_busy(tmp_path, windows, monkeypatch):
    tries = []

    def locking(fd, mode, n):
        tries.append(mode)
        if mode in (planted.LK_LOCK, planted.LK_NBLCK):
            raise OSError(36, "Resource deadlock avoided")

    planted = types.SimpleNamespace(LK_LOCK=1, LK_NBLCK=2, LK_UNLCK=0, locking=locking)
    monkeypatch.setitem(sys.modules, "msvcrt", planted)
    b = storage.FolderBackend(tmp_path)
    started = time.monotonic()
    with pytest.raises(BUSY, match="lock"):
        b.replace("runs/a.json", b"new", expect=storage.ABSENT)
    assert time.monotonic() - started < BOUND + MOST_WAIT + 0.5
    assert len(tries) >= 2 and planted.LK_UNLCK not in tries
    assert b.read("runs/a.json") is None


def test_an_upload_whose_write_is_busy_lets_its_claim_go_and_is_refused_to_be_sent_again(tmp_path, delivery):
    from onetrace_console.ingest import Rejection, accept
    from onetrace_console.store import Store

    store = Store(tmp_path / "store")
    claims, released = [], []

    def busy(run):
        raise BUSY("runs/x.json stayed in use by another process for 2 seconds; make the request again")

    store.put_run = busy  # type: ignore[method-assign]
    got = accept(delivery, store, claim=lambda k: claims.append(k) or True, release=released.append)
    assert isinstance(got, Rejection) and got.status == 503, got
    assert "Deliver it again" in got.body and "in use by another process" in " ".join(got.rows)
    assert released == claims and len(claims) == 1
    assert list(store.runs()) == []


def test_the_upload_is_answered_503_with_retry_after(server, delivery, monkeypatch):
    from onetrace_console.store import Store

    base, _root = server

    def busy(self, run):
        raise BUSY("runs/x.json stayed in use by another process for 2 seconds; make the request again")

    monkeypatch.setattr(Store, "put_run", busy)
    req = urllib.request.Request(f"{base}/v1/runs", data=delivery, method="POST")
    with pytest.raises(urllib.error.HTTPError) as got:
        urllib.request.urlopen(req, timeout=limit(120))
    assert got.value.code == 503 and got.value.headers["Retry-After"] == "1"
    body = json.loads(got.value.read())
    assert body["accepted"] is False and "Deliver it again" in body["body"]


def test_the_short_probe_finds_no_torn_read_and_no_error_but_busy(tmp_path):
    import subprocess
    from pathlib import Path

    tool = Path(__file__).resolve().parent.parent / "tools" / "folder_race.py"
    got = subprocess.run(
        [sys.executable, "-B", str(tool), "--seconds", "1", "--folder", str(tmp_path / "race")],
        capture_output=True,
        text=True,
        timeout=limit(300),
    )
    assert got.returncode == 0 and " 0 torn, 0 other errors" in got.stdout, (got.stdout, got.stderr)


@pytest.mark.parametrize("part", ["C:x", "a:b", "C:"])
def test_on_windows_a_name_whose_part_holds_a_colon_is_refused(part, monkeypatch):
    """A part such as C:x is drive-relative, outside the root, and a:b names a data stream: neither is a file there."""
    monkeypatch.setattr(storage, "_WINDOWS", True, raising=False)
    assert storage.name_problem(f"runs/{part}") is not None
    assert storage.name_problem(f"{part}/a.json") is not None
    monkeypatch.setattr(storage, "_WINDOWS", False, raising=False)
    assert storage.name_problem(f"runs/{part}") is None, "elsewhere a colon is a file name's own"


def test_the_windows_lock_meeting_an_error_other_than_locked_raises_it_at_once(tmp_path, windows, monkeypatch):
    tries = []

    def locking(fd, mode, n):
        tries.append(mode)
        if mode in (planted.LK_LOCK, planted.LK_NBLCK):
            raise OSError(9, "Bad file descriptor")

    planted = types.SimpleNamespace(LK_LOCK=1, LK_NBLCK=2, LK_UNLCK=0, locking=locking)
    monkeypatch.setitem(sys.modules, "msvcrt", planted)
    b = storage.FolderBackend(tmp_path)
    with pytest.raises(OSError) as got:
        b.replace("runs/a.json", b"new", expect=storage.ABSENT)
    assert got.value.errno == 9 and len(tries) == 1, (type(got.value), tries)
    assert b.read("runs/a.json") is None


#: Windows' error numbers for another process holding a name: a sharing violation and a lock violation.
SHARING = (32, 33)
#: Access denied. A replace meets it while another process reads the name or moves it
#: (docs/design/storage_windows.md), and the folder's own permissions give it too.
DENIED = 5


def _target(what: str):
    return (storage.os, "replace") if what == "replace" else (storage.Path, "read_bytes")


def _do(b, what: str):
    return b.replace("runs/a.json", b"new") if what == "replace" else b.read("runs/a.json")


@pytest.mark.parametrize(
    "what, winerror", [("replace", w) for w in (*SHARING, DENIED)] + [("read", w) for w in SHARING]
)
def test_a_name_another_process_holds_is_tried_again_and_clears(
    tmp_path, windows, monkeypatch, what, winerror, examined
):
    b = storage.FolderBackend(tmp_path)
    b.replace("runs/a.json", b"old")
    calls = _failing(monkeypatch, *_target(what), 2, winerror)
    examined(1, f"a {what} meeting WinError {winerror} twice")
    got = _do(b, what)
    assert got == (storage.version_of(b"new") if what == "replace" else (b"old", storage.version_of(b"old")))
    assert len(calls) == 3


@pytest.mark.parametrize("what", ["replace", "read"])
@pytest.mark.parametrize("winerror", SHARING)
def test_a_sharing_violation_past_the_bound_is_busy(tmp_path, windows, monkeypatch, what, winerror, examined):
    b = storage.FolderBackend(tmp_path)
    b.replace("runs/a.json", b"old")
    _failing(monkeypatch, *_target(what), None, winerror)
    examined(1, f"a {what} held past the bound, WinError {winerror}")
    with pytest.raises(BUSY, match=r"runs/a\.json.*again"):
        _do(b, what)


def test_a_read_denied_access_is_unreadable_at_once(tmp_path, windows, monkeypatch, examined):
    """A read meeting access denied is not tried again: the record is unreadable, said as the PermissionError it is,
    never as a request to make again."""
    b = storage.FolderBackend(tmp_path)
    b.replace("runs/a.json", b"old")
    calls = _failing(monkeypatch, *_target("read"), None, DENIED)
    examined(1, "a read denied")
    with pytest.raises(PermissionError) as got:
        _do(b, "read")
    assert not isinstance(got.value, storage.StorageError) and "again" not in str(got.value)
    assert len(calls) == 1


def test_a_replace_still_denied_past_the_bound_says_permission_denied_never_again(
    tmp_path, windows, monkeypatch, examined
):
    b = storage.FolderBackend(tmp_path)
    b.replace("runs/a.json", b"old")
    calls = _failing(monkeypatch, *_target("replace"), None, DENIED)
    examined(1, "a replace denied past the bound")
    with pytest.raises(PermissionError) as got:
        _do(b, "replace")
    assert not isinstance(got.value, storage.StorageError) and "again" not in str(got.value)
    assert len(calls) > 1 and b.list("runs/") == ["runs/a.json"], "tried again; no temporary file left"


@pytest.mark.parametrize("what", ["replace", "read"])
def test_any_other_permission_error_is_raised_at_once(tmp_path, windows, monkeypatch, what, examined):
    b = storage.FolderBackend(tmp_path)
    b.replace("runs/a.json", b"old")
    calls = _failing(monkeypatch, *_target(what), None, 1314)
    examined(1, f"a {what} meeting WinError 1314")
    with pytest.raises(PermissionError) as got:
        _do(b, what)
    assert not isinstance(got.value, storage.StorageError) and len(calls) == 1
