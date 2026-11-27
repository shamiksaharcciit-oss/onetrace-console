"""The folder backend (`storage.FolderBackend`) passes the storage conformance suite, with its concurrent writers as
separate processes and its partial write cut off by the writing process ending part way."""

from __future__ import annotations

import multiprocessing
import os
from pathlib import Path

import pytest

from onetrace_console import storage
from tests.storage_conformance import Conformance

_SPAWN = multiprocessing.get_context("spawn")


def _write(i: int, root: str, op: str, name: str, data: bytes, expect, start, results) -> None:
    b = storage.FolderBackend(root)
    start.wait()
    try:
        got = b.create(name, data) if op == "create" else b.replace(name, data, expect=expect)
        results.put((i, got))
    except storage.StorageError as e:
        results.put((i, type(e).__name__))


def _die_while_writing(root: str, name: str, data: bytes) -> None:
    """Write `name`, and end this process the moment the temporary file is written, before it is moved into place."""
    os.fsync = lambda fd: os._exit(9)  # type: ignore[assignment]
    b = storage.FolderBackend(root)
    if b.read(name) is None:
        b.create(name, data)
    else:
        b.replace(name, data)


class TestFolderBackend(Conformance):
    root: Path

    def make(self) -> storage.Backend:
        self.root = self.tmp / "store"
        return storage.FolderBackend(self.root)

    def racers(self, backend, op, name, datas, expect=None):
        start, results = _SPAWN.Barrier(len(datas)), _SPAWN.Queue()
        ops = op if isinstance(op, list) else [op] * len(datas)
        procs = [
            _SPAWN.Process(target=_write, args=(i, str(self.root), o, name, d, expect, start, results))
            for i, (o, d) in enumerate(zip(ops, datas))
        ]
        for p in procs:
            p.start()
        got = dict(results.get(timeout=120) for _ in procs)
        for p in procs:
            p.join(timeout=120)
        named = {"Differs": storage.Differs("by another writer"), "Stale": storage.Stale("by another writer")}
        return [named.get(got[i], got[i]) if got[i] in ("Differs", "Stale") else got[i] for i in range(len(datas))]

    def another(self, backend):
        return storage.FolderBackend(self.root)

    def die_midway(self, backend, name, data):
        p = _SPAWN.Process(target=_die_while_writing, args=(str(self.root), name, data))
        p.start()
        p.join(timeout=120)
        assert p.exitcode == 9


def test_the_folder_backend_names_are_the_store_folder_s_own_paths(tmp_path):
    b = storage.FolderBackend(tmp_path)
    b.create("objects/ab/" + "a" * 64, b"x")
    b.replace("runs/k.json", b"{}")
    assert (tmp_path / "objects" / "ab" / ("a" * 64)).read_bytes() == b"x"
    assert (tmp_path / "runs" / "k.json").read_bytes() == b"{}"
    assert b.list("") == ["objects/ab/" + "a" * 64, "runs/k.json"]


def test_a_conditional_write_s_lock_and_a_cut_write_s_temporary_file_are_never_names(tmp_path):
    b = storage.FolderBackend(tmp_path)
    b.replace("noise/n.json", b"one", expect=storage.ABSENT)
    (tmp_path / "noise" / ".tmp-abandoned").write_bytes(b"half")
    assert b.list("noise/") == ["noise/n.json"]
    with pytest.raises(storage.StorageError):
        b.read("noise/.tmp-lock")
