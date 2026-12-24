"""One console on a store folder. A console serving a store kept in a folder holds a lock on a file in
that folder (`LOCK_NAME`) for as long as it runs: taken by the operating system (`fcntl.flock` on Linux, `msvcrt.locking`
on Windows), so it goes with the process, a killed one too, and the next start after it works. A second console started
on the same folder finds it held and stops at once, saying what to do (`REFUSED`). Two consoles on one folder each wrote
the store, its pages and its logs as if alone.

Not taken where one store is shared on purpose: by replicas (`ONETRACE_CONSOLE_REPLICAS__DSN`, which coordinate
through their own database), by a public console (which writes nothing), or where the store is not a folder (S3, Azure
Blob: shared through replicas).
"""

from __future__ import annotations

import importlib
import os
from pathlib import Path

LOCK_NAME = ".console-lock"
REFUSED = (
    "another console is already serving the store at {root}",
    "stop that console first; to serve one store from several consoles, set them up as replicas "
    "(ONETRACE_CONSOLE_REPLICAS__DSN; see docs/design/service.md, section 3)",
)
#: Each lock's file, by its store folder, held open for the process's life: closing it would let the lock go. A console
#: started again in the same process on the same folder (a test's, say) finds it held by itself, and goes on.
_HELD: dict = {}


def hold(store_root: Path) -> bool:
    """Take the lock on `store_root`'s `LOCK_NAME` and keep it for this process's life: True; False where another
    process holds it."""
    store_root = Path(store_root)
    mine = os.path.realpath(store_root)
    if mine in _HELD:
        return True
    try:
        store_root.mkdir(parents=True, exist_ok=True)
        fh = open(store_root / LOCK_NAME, "a+b")  # noqa: SIM115 - held open for the process's life, on purpose
    except OSError:
        #: A store folder that can't be made or written (a file at its path, say) is not this lock's to refuse: the
        #: console's own checks after it refuse it, in their words. True: no other console holds it.
        return True
    try:
        if os.name == "nt":
            msvcrt = importlib.import_module("msvcrt")
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            fcntl = importlib.import_module("fcntl")
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        fh.close()
        return False
    _HELD[mine] = fh
    return True


def needed(config, *, replicas: bool) -> bool:
    """Whether a console with `config` holds the store folder's lock: a folder store, not public, not a replica."""
    return not replicas and not getattr(config, "public", False) and config.storage.get("backend", "folder") == "folder"


def release(store_root: Path) -> None:
    """Let `store_root`'s lock go, where this process holds it: closing the file releases the operating system's lock.
    For a console that stopped by an error after taking it (serve.main), so the folder is free for the next start."""
    fh = _HELD.pop(os.path.realpath(Path(store_root)), None)
    if fh is not None:
        fh.close()
