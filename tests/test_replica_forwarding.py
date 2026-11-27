"""A queued trace, with three processes passing over the queue at once, is sent once where each claims an entry before
it tries it (`forwarding.run_once`'s `claim`). Here a claim is a file made only where none is, standing for the Postgres
claim (`replica_pg.claim_forward`), which tests/test_replica_pg.py takes across three processes."""

from __future__ import annotations

import multiprocessing
import os

from onetrace_console import forwarding as F
from onetrace_console.ingest import accept
from onetrace_console.store import Store
from tests.otlp_receiver import Receiver

_SPAWN = multiprocessing.get_context("spawn")


def _pass(root: str, claims: str, start, results) -> None:
    from pathlib import Path

    def claim(dest: str, run_key: str) -> bool:
        try:
            os.close(os.open(Path(claims) / f"{dest}-{run_key}", os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            return True
        except FileExistsError:
            return False

    start.wait()
    results.put(F.run_once(root, Store(Path(root) / "store"), claim=claim, release=lambda d, k: None))


def test_a_queued_trace_is_sent_once_by_three_processes_that_claim_it(tmp_path, delivery, examined):
    store = Store(tmp_path / "store")
    run = accept(delivery, store).run
    claims = tmp_path / "claims"
    claims.mkdir()
    with Receiver([200, 200, 200]) as r:
        F._write(tmp_path, [F.destination({"id": "0123456789abcdef", "name": "receiver", "endpoint": r.endpoint})])
        assert F.enqueue(tmp_path, run.key, "records agree") == 1
        start, results = _SPAWN.Barrier(3), _SPAWN.Queue()
        procs = [_SPAWN.Process(target=_pass, args=(str(tmp_path), str(claims), start, results)) for _ in range(3)]
        for p in procs:
            p.start()
        got = [results.get(timeout=300) for _ in procs]
        for p in procs:
            p.join(timeout=300)
        examined(len(got), "passes over the queue")
        assert sorted(x for g in got for x in g) == ["sent"], got
        assert len(r.traces()) == 1


def test_with_no_claim_a_pass_is_as_on_one_console(tmp_path, delivery):
    store = Store(tmp_path / "store")
    run = accept(delivery, store).run
    with Receiver([200]) as r:
        F._write(tmp_path, [F.destination({"id": "0123456789abcdef", "name": "receiver", "endpoint": r.endpoint})])
        F.enqueue(tmp_path, run.key, "records agree")
        assert F.run_once(tmp_path, store) == ["sent"]
        assert len(r.traces()) == 1
