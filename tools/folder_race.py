"""A short probe of the folder store under contention, for the windows-check job (docs/design/storage_windows.md):
two processes replacing one name while four read it, for a few seconds.

    python tools/folder_race.py [--seconds N] [--folder DIR]

Each writer replaces the name with bytes of its own, each version a whole block of one repeated byte; each reader
reads it and checks the bytes are one whole version. It prints the counts and exits 0 only where no read was torn and
no process met any error but `storage.Busy` (counted, and allowed: it is the bounded answer to a name held too long).
"""

from __future__ import annotations

import argparse
import multiprocessing
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

NAME = "runs/raced.json"
SIZE = 64 * 1024
WRITERS, READERS = 2, 4


def _writer(root: str, n: int, until: float, out) -> None:
    from onetrace_console import storage

    b, counts = storage.FolderBackend(root), {"writes": 0, "busy": 0, "errors": []}
    i = 0
    try:
        while time.monotonic() < until:
            i += 1
            try:
                b.replace(NAME, bytes([(n * 100 + i) % 251]) * SIZE)
                counts["writes"] += 1
            except storage.Busy:
                counts["busy"] += 1
    except BaseException as e:  # reported, never lost: the probe fails on it
        counts["errors"].append(repr(e))
    out.put(("writer", counts))


def _reader(root: str, until: float, out) -> None:
    from onetrace_console import storage

    b, counts = storage.FolderBackend(root), {"reads": 0, "busy": 0, "torn": 0, "errors": []}
    try:
        while time.monotonic() < until:
            try:
                got = b.read(NAME)
            except storage.Busy:
                counts["busy"] += 1
                continue
            counts["reads"] += 1
            if got is None or len(got[0]) != SIZE or got[0].count(got[0][:1]) != SIZE:
                counts["torn"] += 1
    except BaseException as e:  # reported, never lost: the probe fails on it
        counts["errors"].append(repr(e))
    out.put(("reader", counts))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seconds", type=float, default=5.0)
    ap.add_argument("--folder", default=None)
    args = ap.parse_args(argv)
    from onetrace_console import storage

    root = args.folder or tempfile.mkdtemp(prefix="folder-race-")
    storage.FolderBackend(root).replace(NAME, bytes([0]) * SIZE)
    spawn = multiprocessing.get_context("spawn")
    out = spawn.Queue()
    until = time.monotonic() + args.seconds + 2.0
    procs = [spawn.Process(target=_writer, args=(root, n, until, out)) for n in range(WRITERS)]
    procs += [spawn.Process(target=_reader, args=(root, until, out)) for _ in range(READERS)]
    for p in procs:
        p.start()
    got = [out.get(timeout=args.seconds + 120) for _ in procs]
    for p in procs:
        p.join(timeout=60)
    total = {"writes": 0, "reads": 0, "busy": 0, "torn": 0}
    errors = []
    for _kind, c in got:
        for k in total:
            total[k] += c.get(k, 0)
        errors += c["errors"]
    print(
        f"{WRITERS} writers, {READERS} readers, {args.seconds:g} s: {total['writes']} replaces, {total['reads']} reads, "
        f"{total['busy']} busy, {total['torn']} torn, {len(errors)} other errors"
    )
    for e in errors:
        print(f"  error: {e}")
    return 0 if not errors and not total["torn"] and total["writes"] and total["reads"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
