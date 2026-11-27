"""A store keeps its records and objects through its backend (`storage.Backend`), and the folder as before where no
backend is given: a run delivered to a store over another backend is kept there, read back by a new store over the
same backend, and leaves no record in the folder."""

from __future__ import annotations

import threading

from onetrace_console import storage
from onetrace_console.ingest import Accepted, accept
from onetrace_console.store import Store


class MemoryBackend:
    """Names and bytes in a dict: a backend that is no folder."""

    def __init__(self) -> None:
        self.kept: dict[str, bytes] = {}
        self._lock = threading.Lock()

    def create(self, name, data):
        with self._lock:
            if name in self.kept:
                if self.kept[name] != data:
                    raise storage.Differs(name)
                return False
            self.kept[storage._checked(name)] = data
            return True

    def replace(self, name, data, expect=None):
        with self._lock:
            now = storage.version_of(self.kept[name]) if name in self.kept else storage.ABSENT
            if expect is not None and expect != now:
                raise storage.Stale(name)
            self.kept[storage._checked(name)] = data
            return storage.version_of(data)

    def read(self, name):
        data = self.kept.get(storage._checked(name))
        return None if data is None else (data, storage.version_of(data))

    def list(self, prefix="", after="", limit=storage.PAGE):
        return sorted(n for n in self.kept if n.startswith(prefix) and n > after)[:limit]

    def delete(self, name, expect=None):
        with self._lock:
            if expect is not None:
                now = storage.version_of(self.kept[name]) if name in self.kept else storage.ABSENT
                if expect != now:
                    raise storage.Stale(name)
            self.kept.pop(name, None)


def test_a_run_delivered_to_a_store_over_a_backend_is_kept_there_and_read_back(delivery, files, tmp_path, examined):
    b = MemoryBackend()
    s = Store(tmp_path / "store", backend=b)
    got = accept(delivery, s)
    assert isinstance(got, Accepted), getattr(got, "rows", got)
    run = got.run
    assert b.list("runs/") == [f"runs/{run.key}.json"]
    objects = b.list("objects/")
    examined(len(objects), "objects kept through the backend")
    assert {f"objects/{k[:2]}/{k}" for _, k in run.listing} <= set(objects)
    again = Store(tmp_path / "elsewhere", backend=b)
    assert again.get_run(run.key) == run
    assert [r.key for r in again.runs()] == [run.key]
    for path, key in run.listing:
        assert again.get(key) == files[path]
    assert not (tmp_path / "store" / "runs").exists() and not (tmp_path / "store" / "objects").exists()


def test_a_store_s_reports_and_moved_keys_go_through_its_backend(tmp_path):
    b = MemoryBackend()
    s = Store(tmp_path / "store", backend=b)
    k1, k2 = "1" * 64, "2" * 64
    s.put_drift(k1, {"drift": 1})
    s.put_kept("verdicts", k1, {"verdict": "holds"})
    s.put_moved(k1, k2)
    assert s.get_drift(k1) == {"drift": 1}
    assert s.get_kept("verdicts", k1) == {"verdict": "holds"}
    assert s.moved_to(k1) == k2
    assert sorted(b.kept) == [f"drift/{k1}.json", f"moved/{k1}.json", f"verdicts/{k1}.json"]
    assert not (tmp_path / "store" / "drift").exists()


def test_a_store_with_no_backend_keeps_its_folder_as_before(delivery, tmp_path):
    s = Store(tmp_path / "store")
    assert isinstance(s.backend, storage.FolderBackend) and s.backend.root == tmp_path / "store"
    run = accept(delivery, s).run
    assert (tmp_path / "store" / "runs" / f"{run.key}.json").is_file()
    for _, key in run.listing:
        assert (tmp_path / "store" / "objects" / key[:2] / key).is_file()
