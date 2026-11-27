"""A run delivered to three console processes at once, sharing one store, is stored once: its objects by create
(idempotent), its record with the same bytes from each. On the folder, with three processes; the index's half of it,
indexed once, is in tests/test_index_pg.py."""

from __future__ import annotations

import multiprocessing

from onetrace_console.store import Store

_SPAWN = multiprocessing.get_context("spawn")


def _deliver(root: str, data: bytes, start, checked, results) -> None:
    """One process's delivery; whatever it meets, an error included, is put on `results`, so a failure is reported at
    once and never waited for. Each waits at `checked` once it has found the run not yet stored, so the three always
    write it at once: the race is run in every round, never left to the machine's load."""
    from onetrace_console.ingest import Accepted, accept

    store = Store(root)
    looked = store.get_run

    def get_run(key):
        found = looked(key)
        if found is None and not getattr(get_run, "waited", False):
            get_run.waited = True
            checked.wait(timeout=60)
        return found

    store.get_run = get_run
    try:
        start.wait()
        got = accept(data, store)
        results.put(
            (got.run.key, got.created) if isinstance(got, Accepted) else (repr(getattr(got, "rows", got)), False)
        )
    except BaseException as e:
        results.put((f"error: {e!r}", False))


#: Rounds of the race, each with a store of its own; the three write at once in every one.
ROUNDS = 3


def test_a_run_delivered_to_three_processes_at_once_is_stored_once(tmp_path, delivery, examined):
    for n in range(ROUNDS):
        root = str(tmp_path / f"store-{n}")
        Store(root)
        start, checked, results = _SPAWN.Barrier(3), _SPAWN.Barrier(3), _SPAWN.Queue()
        procs = [_SPAWN.Process(target=_deliver, args=(root, delivery, start, checked, results)) for _ in range(3)]
        for p in procs:
            p.start()
        got = [results.get(timeout=300) for _ in procs]
        for p in procs:
            p.join(timeout=300)
        keys = [k for k, _ in got]
        assert len(set(keys)) == 1 and len(keys[0]) == 64, got
        #: Each of the three found the run not yet stored, and wrote it.
        assert [created for _, created in got] == [True, True, True], got
        s = Store(root)
        assert [r.key for r in s.runs()] == keys[:1]
        for _, key in s.get_run(keys[0]).listing:
            s.get(key)
        assert not list((tmp_path / f"store-{n}").rglob(".tmp-*"))
    examined(ROUNDS * 3, "deliveries")
