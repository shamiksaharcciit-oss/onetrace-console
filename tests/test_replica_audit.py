"""The audit log's appends from three processes sharing its folder, each taking the replica lock before the file lock
(`AuditLog.replica_lock`), are one chain the verifier passes. Here the replica lock is a file lock of the test's own,
standing for Postgres's advisory lock, which tests/test_replica_pg.py takes across three processes; each holder marks
its hold under it, so the marks show no two held it at once."""

from __future__ import annotations

import importlib
import multiprocessing
import sys
import time
from contextlib import contextmanager

from onetrace_console import audit_verify
from onetrace_console.audit import AuditLog

_SPAWN = multiprocessing.get_context("spawn")
EACH = 20
#: How long each holder keeps the replica lock: long enough that holders without a lock overlap.
HOLD = 0.005


def _append(root: str, heads: str, marks: str, n: int, start) -> None:
    from pathlib import Path

    def mark(word: str) -> None:
        with open(marks, "a", encoding="utf-8") as f:
            f.write(f"{word}-{n}\n")

    @contextmanager
    def held():
        """An exclusive lock on the marks' own lock file, across processes, with its marks written under it: an append
        from several processes is not whole on Windows without it."""
        with open(f"{marks}.lock", "a+b") as fh:
            fh.seek(0)
            if sys.platform == "win32":
                msvcrt = importlib.import_module("msvcrt")
                while True:
                    try:
                        msvcrt.locking(fh.fileno(), msvcrt.LK_LOCK, 1)
                        break
                    except OSError:
                        continue  # LK_LOCK gave up after its own ten tries; the test's join bounds the wait
            else:
                importlib.import_module("fcntl").flock(fh.fileno(), 2)  # LOCK_EX
            try:
                mark("in")
                time.sleep(HOLD)
                yield
                mark("out")
            finally:
                fh.seek(0)
                if sys.platform == "win32":
                    msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    importlib.import_module("fcntl").flock(fh.fileno(), 8)  # LOCK_UN

    log = AuditLog(root, Path(heads), replica_lock=held)
    start.wait()
    for i in range(EACH):
        log.append(f"replica-{n}", "test.appended", f"item-{i}", {"i": i})


def test_appends_from_three_processes_through_the_replica_lock_are_one_chain(tmp_path, examined):
    root, heads, marks = tmp_path / "audit_log", tmp_path / "heads", tmp_path / "marks"
    start = _SPAWN.Barrier(3)
    procs = [_SPAWN.Process(target=_append, args=(str(root), str(heads), str(marks), n, start)) for n in range(3)]
    for p in procs:
        p.start()
    for p in procs:
        p.join(timeout=300)
    assert [p.exitcode for p in procs] == [0, 0, 0]
    entries = AuditLog(root, heads).entries()
    examined(len(entries), "entries")
    assert len(entries) == 3 * EACH
    assert [e["seq"] for e in entries] == list(range(1, 3 * EACH + 1))
    rows = audit_verify.verify(root)
    assert not [r for r in rows if r[0] == "FAIL"], rows
    held = marks.read_text(encoding="utf-8").split()
    assert sorted(held) == sorted(f"{w}-{n}" for n in range(3) for w in ("in", "out") for _ in range(EACH))
    overlapped = [(i, a, b) for i, (a, b) in enumerate(zip(held[::2], held[1::2])) if a != "in" + b[3:]]
    assert overlapped == [], f"two processes held the replica lock at once: {overlapped[:3]}"


def test_with_no_replica_lock_the_log_is_as_on_one_console(tmp_path):
    log = AuditLog(tmp_path / "audit_log", tmp_path / "heads")
    assert log.replica_lock is None
    log.append("cli", "test.appended", "one", {})
    assert [e["seq"] for e in log.entries()] == [1]


class _PlantedLockError(Exception):
    """Stands for the replicas' database's own errors (unreachable, lock_timeout): not an OSError."""


def test_a_replica_lock_that_can_t_be_taken_is_the_log_unavailable_and_nothing_is_appended(tmp_path):
    from pathlib import Path

    import pytest

    from onetrace_console.audit import AuditUnavailable

    failing = []

    @contextmanager
    def lock():
        if failing:
            raise _PlantedLockError("lock_timeout")
        yield

    log = AuditLog(tmp_path / "log", Path(tmp_path / "heads.jsonl"), replica_lock=lock)
    log.append("first", "test.appended", "item", {})
    failing.append(True)
    with pytest.raises(AuditUnavailable, match="replicas' lock on the audit log could not be taken"):
        log.append("second", "test.appended", "item", {})
    assert [e["actor"] for e in log.entries()] == ["first"]


def test_the_replicas_lock_is_waited_for_as_long_as_the_log_s_own(tmp_path, monkeypatch):
    from pathlib import Path

    from onetrace_console import replica_pg, serve

    waits = []

    @contextmanager
    def advisory_lock(db, name=None, wait=30.0):
        waits.append(wait)
        yield

    monkeypatch.setattr(replica_pg, "advisory_lock", advisory_lock)
    log = AuditLog(tmp_path / "log", Path(tmp_path / "heads.jsonl"), lock_wait=2.5)
    log.replica_lock = serve.audit_replica_lock(log, object())
    log.append("a", "test.appended", "item", {})
    assert waits == [2.5]
