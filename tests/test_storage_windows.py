"""The folder store where another process holds the same name, as on Windows (docs/design/storage_windows.md): a
replace or a read that meets `PermissionError` tries again for a bounded time, then raises `storage.Busy`; an upload
meeting it is answered 503 with Retry-After, its claim let go. Run on Linux by planted `PermissionError`s, with the
backend's Windows path on."""

from __future__ import annotations

import json
import re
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


#: A planted error with no Windows error number: Python's `open` on Windows gives a read's sharing violation or
#: access denied as the C runtime's errno 13 (EACCES) alone, with `winerror` None.
NO_WINERROR = None


def _failing(monkeypatch, target, attr: str, times: int | None, winerror: int | None = 32, errno: int = 13):
    """`target.attr` raising PermissionError, with Windows' error number `winerror` as Windows sets it (32, a sharing
    violation, unless said; `NO_WINERROR` for none, as `open` gives it) and the C runtime's `errno`, its first `times`
    calls (every call for None); the calls counted."""
    real = getattr(target, attr)
    calls = []

    def planted(*args, **kwargs):
        calls.append(args)
        if times is None or len(calls) <= times:
            e = PermissionError(errno, "Access is denied")
            if winerror is not None:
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
    #: What the backend asks to sleep, recorded while it still really sleeps: the bound is held on the product's own
    #: waits, not on the wall clock, where a loaded runner's stall counted (windows-noutf8, 22 Dec: 0.735 s).
    slept: list[float] = []
    real_sleep = time.sleep

    def sleeping(seconds):
        slept.append(seconds)
        real_sleep(seconds)

    monkeypatch.setattr(storage.time, "sleep", sleeping)
    started = time.monotonic()
    with pytest.raises(BUSY, match=r"runs/a\.json.*in use.*0\.2 seconds.*again") as got:
        b.replace("runs/a.json", b"new") if what == "replace" else b.read("runs/a.json")
    took = time.monotonic() - started
    assert BOUND <= took, took
    assert sum(slept) < BOUND + MOST_WAIT, slept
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


#: The probe's count line, as `tools/folder_race.py` prints it: the replaces and reads it made, then what it met.
PROBE_COUNTS = re.compile(r"^\d+ writers, \d+ readers, [0-9.]+ s: (\d+) replaces, (\d+) reads, ", re.M)


def _probe_examined(stdout: str, examined) -> tuple[int, int]:
    """The replaces and reads the probe's output says it made, each recorded as what the short probe examined: a probe
    that made none of either examined nothing, which fails (`tests/examined.py`)."""
    found = PROBE_COUNTS.search(stdout)
    assert found, ("the probe printed no count line", stdout)
    replaces, reads = int(found.group(1)), int(found.group(2))
    examined(replaces, "replaces the short probe made")
    examined(reads, "reads the short probe made")
    return replaces, reads


@pytest.mark.parametrize(
    "said",
    [
        "2 writers, 4 readers, 1 s: 722 replaces, 0 reads, 0 busy, 0 torn, 0 other errors\n",
        "2 writers, 4 readers, 1 s: 0 replaces, 115 reads, 0 busy, 0 torn, 0 other errors\n",
        "no count line\n",
    ],
    ids=["no-reads", "no-replaces", "no-count-line"],
)
def test_a_probe_that_made_no_reads_or_no_replaces_fails_the_short_probe(said, examined):
    from tests.examined import NothingExamined

    with pytest.raises((NothingExamined, AssertionError)):
        _probe_examined(said, examined)
    assert _probe_examined(
        "2 writers, 4 readers, 1 s: 722 replaces, 115 reads, 0 busy, 0 torn, 0 other errors\n", examined
    ) == (722, 115)


#: A folder kept after the run (a CI job's uploaded records), named by this variable: the short probe writes its record
#: file there, as `short-probe-race-errors.txt`, so its errors outlive the test's own temporary folder.
RACE_RECORDS = "ONETRACE_TEST_RACE_RECORDS"


def _probe_record(tmp_path):
    """Where the short probe writes its record file: in the folder `RACE_RECORDS` names, made if need be, else in the
    test's own temporary folder."""
    import os
    from pathlib import Path

    kept = os.environ.get(RACE_RECORDS)
    if not kept:
        return tmp_path / "race-errors.txt"
    Path(kept).mkdir(parents=True, exist_ok=True)
    return Path(kept) / "short-probe-race-errors.txt"


def test_the_probe_s_record_goes_to_the_kept_folder_where_one_is_named(tmp_path, monkeypatch):
    monkeypatch.delenv(RACE_RECORDS, raising=False)
    assert _probe_record(tmp_path) == tmp_path / "race-errors.txt"
    monkeypatch.setenv(RACE_RECORDS, str(tmp_path / "kept" / "records"))
    assert _probe_record(tmp_path) == tmp_path / "kept" / "records" / "short-probe-race-errors.txt"
    assert (tmp_path / "kept" / "records").is_dir()


def test_the_short_probe_finds_no_torn_read_and_no_error_but_busy(tmp_path, examined):
    import subprocess
    from pathlib import Path

    tool = Path(__file__).resolve().parent.parent / "tools" / "folder_race.py"
    record = _probe_record(tmp_path)
    got = subprocess.run(
        [
            sys.executable,
            "-B",
            str(tool),
            "--seconds",
            "1",
            "--folder",
            str(tmp_path / "race"),
            "--record",
            str(record),
        ],
        capture_output=True,
        text=True,
        timeout=limit(300),
    )
    #: Every error, in full, is in the probe's record file: the output below may be cut short, the file never is.
    held = record.read_text(encoding="utf-8") if record.is_file() else "(no record file written)"
    assert got.returncode == 0 and " 0 torn, 0 other errors" in got.stdout, (
        f"every error in full: {record}",
        held,
        got.stdout,
        got.stderr,
    )
    _probe_examined(got.stdout, examined)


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


@pytest.mark.parametrize("what, winerror", [(what, w) for what in ("replace", "read") for w in (*SHARING, DENIED)])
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


def test_a_read_still_denied_past_the_bound_is_unreadable_never_busy(tmp_path, windows, monkeypatch, examined):
    """A read meeting access denied is tried again within the bound, as Windows gives it for a moment while another
    process replaces the name; still denied past the bound, the record is unreadable, said as the PermissionError it
    is, never as a request to make again."""
    b = storage.FolderBackend(tmp_path)
    b.replace("runs/a.json", b"old")
    calls = _failing(monkeypatch, *_target("read"), None, DENIED)
    examined(1, "a read denied past the bound")
    start = time.monotonic()
    with pytest.raises(PermissionError) as got:
        _do(b, "read")
    took = time.monotonic() - start
    assert not isinstance(got.value, storage.StorageError) and "again" not in str(got.value)
    assert len(calls) > 1 and BOUND <= took < BOUND + MOST_WAIT + 1.0, (len(calls), took)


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


#: How many tries in a row a name's readers can meet a replace with, where they keep it open most of the time. At a
#: longest wait of 50 ms the bound gave about 45 tries, and both of the short probe's writers ran out on a hosted machine.
MANY = 100


def test_a_replace_denied_many_times_in_a_row_by_readers_still_writes_within_the_bound(tmp_path, monkeypatch, examined):
    monkeypatch.setattr(storage, "_WINDOWS", True)
    b = storage.FolderBackend(tmp_path)
    b.replace("runs/a.json", b"old")
    calls = _failing(monkeypatch, *_target("replace"), MANY, DENIED)
    examined(1, f"a replace denied {MANY} times, then let through")
    assert b.replace("runs/a.json", b"new") == storage.version_of(b"new")
    assert len(calls) == MANY + 1 and b.read("runs/a.json") == (b"new", storage.version_of(b"new"))
    assert b.list("runs/") == ["runs/a.json"], "no temporary file left"


def test_a_replace_denied_for_good_raises_windows_own_error_once_the_bound_has_passed(tmp_path, monkeypatch, examined):
    """However often it is tried, a folder's own permissions are said as they are: the error Windows gave, never Busy."""
    monkeypatch.setattr(storage, "_WINDOWS", True)
    b = storage.FolderBackend(tmp_path)
    b.replace("runs/a.json", b"old")
    calls = _failing(monkeypatch, *_target("replace"), None, DENIED)
    examined(1, "a replace denied for good")
    start = time.monotonic()
    with pytest.raises(PermissionError) as got:
        b.replace("runs/a.json", b"new")
    took = time.monotonic() - start
    assert got.value.winerror == DENIED and not isinstance(got.value, storage.StorageError)
    assert storage.BUSY_SECONDS <= took < storage.BUSY_SECONDS + 1.0 and len(calls) > MANY, (took, len(calls))
    assert b.read("runs/a.json") == (b"old", storage.version_of(b"old")) and b.list("runs/") == ["runs/a.json"]


#: Each form a read or a replace meets on Windows while another process replaces the name: `open`'s errno 13 with no
#: Windows error number, access denied (WinError 5), a sharing violation (WinError 32).
HELD_FORMS = [
    pytest.param(NO_WINERROR, id="errno13-no-winerror"),
    pytest.param(5, id="winerror5"),
    pytest.param(32, id="winerror32"),
]


@pytest.mark.parametrize("winerror", HELD_FORMS)
def test_a_read_meeting_each_form_of_a_replace_under_way_is_tried_again_and_clears(
    tmp_path, windows, monkeypatch, winerror, examined
):
    b = storage.FolderBackend(tmp_path)
    b.replace("runs/a.json", b"old")
    calls = _failing(monkeypatch, *_target("read"), 2, winerror)
    examined(1, f"a read meeting winerror {winerror} twice")
    assert b.read("runs/a.json") == (b"old", storage.version_of(b"old"))
    assert len(calls) == 3


#: Of those, the forms raised as they are past the bound: a lasting permission problem gives the same error, so the
#: real reason is said, never a request to make again.
DENIED_FORMS = [pytest.param(NO_WINERROR, id="errno13-no-winerror"), pytest.param(DENIED, id="winerror5")]


@pytest.mark.parametrize("what", ["read", "replace"])
@pytest.mark.parametrize("winerror", DENIED_FORMS)
def test_a_denied_form_still_held_past_the_bound_is_tried_again_then_raised_as_it_is(
    tmp_path, windows, monkeypatch, what, winerror, examined
):
    b = storage.FolderBackend(tmp_path)
    b.replace("runs/a.json", b"old")
    calls = _failing(monkeypatch, *_target(what), None, winerror)
    examined(1, f"a {what} meeting winerror {winerror} past the bound")
    start = time.monotonic()
    with pytest.raises(PermissionError) as got:
        _do(b, what)
    took = time.monotonic() - start
    assert not isinstance(got.value, storage.StorageError) and "again" not in str(got.value)
    assert getattr(got.value, "winerror", None) == winerror and got.value.errno == 13
    assert len(calls) > 1 and BOUND <= took < BOUND + MOST_WAIT + 1.0, (len(calls), took)
    assert b.list("runs/") == ["runs/a.json"], "no temporary file left"


@pytest.mark.parametrize("what", ["read", "replace"])
def test_a_sharing_violation_still_held_past_the_bound_is_tried_again_then_busy(
    tmp_path, windows, monkeypatch, what, examined
):
    b = storage.FolderBackend(tmp_path)
    b.replace("runs/a.json", b"old")
    calls = _failing(monkeypatch, *_target(what), None, 32)
    examined(1, f"a {what} meeting winerror 32 past the bound")
    with pytest.raises(BUSY, match=r"runs/a\.json.*again") as got:
        _do(b, what)
    assert len(calls) > 1 and isinstance(got.value.__cause__, PermissionError)


@pytest.mark.parametrize("what", ["read", "replace"])
@pytest.mark.parametrize(
    "winerror, errno",
    [pytest.param(NO_WINERROR, 1, id="eperm-no-winerror"), pytest.param(1314, 13, id="winerror1314")],
)
def test_an_unrelated_permission_error_is_raised_at_once(
    tmp_path, windows, monkeypatch, what, winerror, errno, examined
):
    """A PermissionError that is no form of another process holding the name (EPERM with no Windows error number; a
    Windows error number other than access denied, a sharing or a lock violation) is raised as it is, untried."""
    b = storage.FolderBackend(tmp_path)
    b.replace("runs/a.json", b"old")
    calls = _failing(monkeypatch, *_target(what), None, winerror, errno)
    examined(1, f"a {what} meeting errno {errno}, winerror {winerror}")
    with pytest.raises(PermissionError) as got:
        _do(b, what)
    assert not isinstance(got.value, storage.StorageError) and len(calls) == 1


@pytest.mark.parametrize("what", ["replace", "read"])
def test_any_other_permission_error_is_raised_at_once(tmp_path, windows, monkeypatch, what, examined):
    b = storage.FolderBackend(tmp_path)
    b.replace("runs/a.json", b"old")
    calls = _failing(monkeypatch, *_target(what), None, 1314)
    examined(1, f"a {what} meeting WinError 1314")
    with pytest.raises(PermissionError) as got:
        _do(b, what)
    assert not isinstance(got.value, storage.StorageError) and len(calls) == 1


def _probe():
    import importlib.util
    from pathlib import Path

    tool = Path(__file__).resolve().parent.parent / "tools" / "folder_race.py"
    spec = importlib.util.spec_from_file_location("folder_race_probe", tool)
    probe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(probe)
    return probe


def _race_in_process(probe, root, out) -> list:
    """One reader and one writer of the probe, run in this process, so planted errors reach them; what each put."""
    until = time.monotonic() + 5
    probe._reader(str(root), until, out)
    probe._writer(str(root), 0, until, out)
    return [out.get_nowait() for _ in range(2)]


@pytest.mark.parametrize(
    "read_form, replace_form",
    [
        pytest.param(DENIED, 32, id="read-winerror5-replace-sharing"),
        pytest.param(NO_WINERROR, DENIED, id="read-errno13-no-winerror-replace-winerror5"),
    ],
)
def test_the_probe_names_each_error_s_side_and_winerror(
    tmp_path, windows, monkeypatch, read_form, replace_form, examined
):
    """The race probe (`tools/folder_race.py`) says of each error it meets which side met it, a reader or a writer,
    its type, errno and Windows' error number, so a run on a Windows disk says what each one was. On the Windows path
    the store first tries a held name again (`storage._held_back`): a read or a replace still denied past the bound,
    in either form, reaches the probe as the error it is, said with its side; a replace still meeting a sharing
    violation past it is `Busy`, which the probe counts and does not call an error."""
    import queue

    probe = _probe()
    storage.FolderBackend(tmp_path).replace(probe.NAME, b"x")
    reads = _failing(monkeypatch, *_target("read"), None, read_form)
    replaces = _failing(monkeypatch, *_target("replace"), None, replace_form)
    got = dict(_race_in_process(probe, tmp_path, queue.Queue()))
    examined(len(reads) + len(replaces), "planted errors the probe's reader and writer met")
    assert len(reads) > 1 and len(replaces) > 1, ("each side tried its held name again", len(reads), len(replaces))
    (reader,) = got["reader"]["errors"]
    assert reader.startswith(f"reader met PermissionError, errno 13, winerror {read_form}, raised in planted ")
    assert "called from _held_back (storage.py line " in reader, reader
    assert reader.endswith(": PermissionError(13, 'Access is denied')")
    if replace_form == DENIED:
        (writer,) = got["writer"]["errors"]
        assert writer.startswith(f"writer met PermissionError, errno 13, winerror {DENIED}, raised in planted ")
        assert "(storage.py line " in writer, writer
    else:
        assert got["writer"]["errors"] == [] and got["writer"]["busy"] >= 1, got["writer"]


def test_the_probe_records_every_error_in_full_with_its_type_and_call_site(tmp_path, monkeypatch, capsys, examined):
    """Each error the probe meets is written whole to its record file, with its side, type, errno, Windows' error
    number and where it was raised (the function and line, and the store's own function and line that called it);
    the printed lines name the file, since a test's output may cut them short."""
    import queue

    probe = _probe()
    root = tmp_path / "race"
    storage.FolderBackend(root).replace(probe.NAME, b"x")
    _failing(monkeypatch, *_target("read"), None, NO_WINERROR)

    def bad_argument(*args, **kwargs):
        raise OSError(22, "Invalid argument")

    monkeypatch.setattr(storage.os, "replace", bad_argument)
    got = _race_in_process(probe, root, queue.Queue())
    record = tmp_path / "race-errors.txt"
    assert probe._report(got, 1.0, record) == 1
    held = record.read_text(encoding="utf-8").splitlines()
    examined(len(held), "lines of the probe's record file")
    said = capsys.readouterr().out
    assert f"every error in full: {record}" in said
    reader = [line for line in held if line.startswith("reader met ")]
    writer = [line for line in held if line.startswith("writer met ")]
    assert len(reader) == 1 and len(writer) == 1, held
    assert "PermissionError, errno 13, winerror None" in reader[0]
    assert "raised in planted (test_storage_windows.py line " in reader[0]
    assert "called from read (storage.py line " in reader[0] or "called from _held_back (storage.py line " in reader[0]
    assert "OSError, errno 22, winerror None" in writer[0]
    assert "raised in bad_argument (test_storage_windows.py line " in writer[0]
    assert "(storage.py line " in writer[0]
