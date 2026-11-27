"""The conformance suite every storage backend passes (`onetrace_console.storage`): writes, reads, listing, a missing
name, a partial write, bytes that don't match their digest, and concurrent writers.

A backend's own test file subclasses `Conformance` and gives `make()`, a new empty backend; `writers()`, how its
concurrent writers run (processes where the backend is shared across processes, as the folder is); and
`die_midway(backend, name, data)`, a `replace` cut off part way through, as its own backend can be cut.
"""

from __future__ import annotations

import threading
from collections.abc import Callable

import pytest

from onetrace_console import storage
from onetrace_console.storage import ABSENT, Differs, Stale

#: How many writers race in each concurrent test.
WRITERS = 6


def race(calls: list[Callable[[], object]]) -> list[object]:
    """Run `calls` at once on threads, each started together; each one's result, or the exception it raised."""
    out: list[object] = [None] * len(calls)
    start = threading.Barrier(len(calls))

    def one(i: int) -> None:
        start.wait()
        try:
            out[i] = calls[i]()
        except Exception as e:  # noqa: BLE001 - the test reads what each raised
            out[i] = e

    threads = [threading.Thread(target=one, args=(i,)) for i in range(len(calls))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return out


class Conformance:
    @pytest.fixture(autouse=True)
    def _where(self, tmp_path):
        """A folder of the test's own, for a backend that needs one."""
        self.tmp = tmp_path

    def make(self) -> storage.Backend:
        raise NotImplementedError

    def racers(self, backend: storage.Backend, op, name: str, datas: list[bytes], expect=None) -> list[object]:
        """Each of `datas` written to `name` at once by its own writer (`op`: create or replace with `expect`, or a
        list of them, one per writer), each writer's result or exception. Threads, unless a backend's file says
        processes."""
        ops = op if isinstance(op, list) else [op] * len(datas)
        return race(
            [
                (lambda d=d: backend.create(name, d))
                if o == "create"
                else (lambda d=d: backend.replace(name, d, expect=expect))
                for o, d in zip(ops, datas)
            ]
        )

    def another(self, backend: storage.Backend) -> storage.Backend:
        """A second backend over the same store, as another process or replica holds one. The same, unless a
        backend's file says otherwise."""
        return backend

    def die_midway(self, backend: storage.Backend, name: str, data: bytes) -> None:
        raise NotImplementedError

    # ------------------------------------------------------------------------------- writes and reads

    def test_a_backend_is_one(self):
        assert isinstance(self.make(), storage.Backend)

    def test_what_is_created_reads_back_with_a_version(self):
        b = self.make()
        assert b.create("objects/ab/one", b"one") is True
        data, version = b.read("objects/ab/one")
        assert data == b"one" and isinstance(version, str) and version

    def test_creating_the_same_bytes_again_writes_nothing_and_says_so(self):
        b = self.make()
        b.create("runs/r.json", b"{}")
        before = b.read("runs/r.json")
        assert b.create("runs/r.json", b"{}") is False
        assert b.read("runs/r.json") == before

    def test_creating_other_bytes_under_a_name_is_refused_and_keeps_the_first(self):
        b = self.make()
        b.create("runs/r.json", b"first")
        with pytest.raises(Differs):
            b.create("runs/r.json", b"second")
        assert b.read("runs/r.json")[0] == b"first"

    def test_a_missing_name_reads_as_none_and_is_listed_nowhere(self):
        b = self.make()
        assert b.read("runs/none.json") is None
        assert b.list("runs/") == []
        b.delete("runs/none.json")  # removing what isn't there is not an error
        assert b.read("runs/none.json") is None

    def test_replace_writes_whole_and_gives_the_new_version(self):
        b = self.make()
        b.create("noise/n.json", b"old")
        v = b.replace("noise/n.json", b"new")
        assert b.read("noise/n.json") == (b"new", v)

    def test_replace_with_a_stale_version_is_refused_and_keeps_what_is_there(self):
        b = self.make()
        b.create("noise/n.json", b"one")
        _, v1 = b.read("noise/n.json")
        v2 = b.replace("noise/n.json", b"two", expect=v1)
        with pytest.raises(Stale):
            b.replace("noise/n.json", b"three", expect=v1)
        assert b.read("noise/n.json") == (b"two", v2)

    def test_replace_expecting_nothing_there_writes_once(self):
        b = self.make()
        b.replace("noise/n.json", b"one", expect=ABSENT)
        with pytest.raises(Stale):
            b.replace("noise/n.json", b"two", expect=ABSENT)
        assert b.read("noise/n.json")[0] == b"one"

    def test_delete_with_a_stale_version_is_refused(self):
        b = self.make()
        b.create("noise/n.json", b"one")
        _, v1 = b.read("noise/n.json")
        b.replace("noise/n.json", b"two")
        with pytest.raises(Stale):
            b.delete("noise/n.json", expect=v1)
        _, v2 = b.read("noise/n.json")
        b.delete("noise/n.json", expect=v2)
        assert b.read("noise/n.json") is None

    def test_a_name_that_is_not_a_relative_path_is_refused(self, examined):
        b = self.make()
        bads = ("", "/runs/r.json", "runs/../r.json", "runs//r.json", "runs\\r.json", "runs/.tmp-x")
        examined(len(bads), "names that are not relative paths")
        for bad in bads:
            with pytest.raises(storage.StorageError):
                b.create(bad, b"x")

    # ---------------------------------------------------------------------------------------- listing

    def test_listing_is_sorted_by_prefix_and_in_pages(self, examined):
        b = self.make()
        made = [f"runs/{i:04d}.json" for i in range(7)] + ["objects/ab/x", "comparisons/c.json"]
        examined(len(made), "names listed")
        for n in made:
            b.create(n, n.encode())
        assert b.list("runs/") == sorted(n for n in made if n.startswith("runs/"))
        assert b.list("runs/000") == [f"runs/{i:04d}.json" for i in range(7)]
        assert b.list("") == sorted(made)
        first = b.list("runs/", limit=3)
        rest = b.list("runs/", after=first[-1], limit=10)
        assert first == [f"runs/{i:04d}.json" for i in range(3)]
        assert rest == [f"runs/{i:04d}.json" for i in range(3, 7)]
        assert list(storage.names(b, "runs/")) == [f"runs/{i:04d}.json" for i in range(7)]

    # ------------------------------------------------------------------------------- a partial write

    def test_a_write_cut_off_part_way_leaves_the_old_bytes(self):
        b = self.make()
        b.create("runs/r.json", b"old")
        self.die_midway(b, "runs/r.json", b"new " * 50_000)
        assert b.read("runs/r.json")[0] == b"old"
        assert b.list("runs/") == ["runs/r.json"]

    def test_a_create_cut_off_part_way_leaves_nothing(self):
        b = self.make()
        self.die_midway(b, "objects/ab/half", b"x" * 200_000)
        assert b.read("objects/ab/half") is None
        assert b.list("objects/") == []

    # ------------------------------------------------------- bytes that don't match their digest

    def test_bytes_that_do_not_match_their_digest_are_refused_by_the_store(self, tmp_path):
        from onetrace_console.store import Store, StoreError

        b = self.make()
        s = Store(tmp_path / "store", backend=b)
        key = s.put(b"the object")
        assert s.get(key) == b"the object"
        b.replace(f"objects/{key[:2]}/{key}", b"other bytes")
        with pytest.raises(StoreError, match="reads back as"):
            s.get(key)

    # ------------------------------------------------------------------------------- concurrent writers

    def test_concurrent_creates_of_one_name_with_the_same_bytes_write_it_once(self, examined):
        b = self.make()
        got = self.racers(b, "create", "objects/ab/same", [b"same"] * WRITERS)
        examined(len(got), "concurrent writers")
        assert sorted(map(repr, got)) == sorted(map(repr, [True] + [False] * (WRITERS - 1))), got
        assert b.read("objects/ab/same")[0] == b"same"

    def test_concurrent_creates_of_one_name_with_other_bytes_keep_exactly_one(self, examined):
        b = self.make()
        datas = [f"writer {i}".encode() for i in range(WRITERS)]
        got = self.racers(b, "create", "runs/r.json", datas)
        examined(len(got), "concurrent writers")
        won = [d for d, g in zip(datas, got) if g is True]
        assert len(won) == 1, got
        assert all(isinstance(g, Differs) for g in got if g is not True), got
        assert b.read("runs/r.json")[0] == won[0]

    def test_a_create_landing_between_a_replace_s_read_and_its_write_leaves_exactly_one_winner(self):
        """A `replace` expecting the name absent, and a `create` of the name by another holder of the store landing
        after the replace has read it and before it writes: the create wins and the replace is `Stale`. Where a
        backend's replace reads nothing first, the create comes after it, and is refused: either way exactly one."""
        b = self.make()
        other = self.another(b)
        real = b.read
        planted: list[object] = []
        began: list[bool] = []

        def read_then_created(name):
            got = real(name)
            if not began:
                began.append(True)  # once: the create may read through this same backend
                planted.append(other.create(name, b"created"))
            return got

        b.read = read_then_created  # type: ignore[method-assign]
        try:
            replaced = b.replace("runs/a.json", b"replaced", expect=ABSENT)
        except Stale:
            replaced = None
        finally:
            del b.read
        if planted:
            assert planted == [True] and replaced is None, "the create landed first: the replace must be Stale"
            assert b.read("runs/a.json")[0] == b"created"
        else:
            with pytest.raises(Differs):
                other.create("runs/a.json", b"created")
            assert isinstance(replaced, str) and b.read("runs/a.json")[0] == b"replaced"
        assert b.list("runs/") == ["runs/a.json"]

    def test_concurrent_creates_and_replaces_expecting_nothing_let_exactly_one_win(self, examined):
        b = self.make()
        datas = [f"writer {i}".encode() for i in range(WRITERS)]
        ops = ["create", "replace"] * (WRITERS // 2)
        got = self.racers(b, ops, "runs/r.json", datas, expect=ABSENT)
        examined(len(got), "concurrent writers")
        won = [d for d, g in zip(datas, got) if g is True or isinstance(g, str)]
        assert len(won) == 1, got
        for o, g in zip(ops, got):
            if not (g is True or isinstance(g, str)):
                assert isinstance(g, Differs if o == "create" else Stale), (o, g)
        assert b.read("runs/r.json")[0] == won[0]

    def test_concurrent_replaces_given_one_version_let_exactly_one_win(self, examined):
        b = self.make()
        b.create("noise/n.json", b"start")
        _, v = b.read("noise/n.json")
        datas = [f"writer {i}".encode() for i in range(WRITERS)]
        got = self.racers(b, "replace", "noise/n.json", datas, expect=v)
        examined(len(got), "concurrent writers")
        won = [d for d, g in zip(datas, got) if isinstance(g, str)]
        assert len(won) == 1, got
        assert all(isinstance(g, Stale) for g in got if not isinstance(g, str)), got
        assert b.read("noise/n.json")[0] == won[0]
