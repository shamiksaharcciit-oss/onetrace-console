"""Stopping `demo --public` while it holds its temporary folder, without leaving the folder behind.

A signal never interrupts the demo's own steps: the handler for SIGTERM, and for Ctrl+C (SIGINT, and SIGBREAK where
there is one, as on Windows), only sets a stop event and raises nothing (`StopOnSignal`). So the folder is never half
made, nor its owner half set up, when a stop arrives. The demo looks at the event only where the folder is already
held (`TempFolder`): just after it is made, and after the build. While the console serves, the handlers step aside
(`StopOnSignal.paused`), and a stop ends serving as it always has.

Leaving, the folder's owner waits for the threads the build started (up to `THREADS_WAIT_SECONDS`), so nothing still
writes in the folder; removes it, trying again briefly where removal fails; and where it still can't, names the folder
on the error stream, as written, and makes the demo's exit non-zero.

The Windows path (Ctrl+C and Ctrl+Break) isn't exercised on Linux; the Windows batch checks it.
"""

from __future__ import annotations

import os
import shutil
import signal
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path

THREADS_WAIT_SECONDS = 30.0
REMOVE_TRIES = 5
REMOVE_PAUSE_SECONDS = 0.2
#: The signals that stop the demo: a terminate, and Ctrl+C (and Ctrl+Break where the platform has it).
SIGNALS = tuple(getattr(signal, n) for n in ("SIGTERM", "SIGINT", "SIGBREAK") if hasattr(signal, n))


class StopOnSignal:
    """While held, each of `SIGNALS` only sets `event`; the handlers before are put back after. From the main thread
    alone, where Python delivers signals; elsewhere nothing is changed and the event is never set."""

    def __init__(self) -> None:
        self.event = threading.Event()
        self._old: dict = {}

    def handler(self, signum, frame) -> None:
        """Sets the stop event. Raises nothing, whenever it runs."""
        self.event.set()

    def _install(self) -> None:
        if threading.current_thread() is not threading.main_thread():
            return
        for s in SIGNALS:
            self._old[s] = signal.signal(s, self.handler)

    def _restore(self) -> None:
        for s, old in self._old.items():
            signal.signal(s, old)
        self._old = {}

    def __enter__(self) -> StopOnSignal:
        self._install()
        return self

    def __exit__(self, *exc) -> None:
        self._restore()

    @contextmanager
    def paused(self):
        """The handlers as they were before, while serving: a stop ends serving as it always has. A stop that came
        before is kept in the event."""
        self._restore()
        try:
            yield
        finally:
            self._install()

    def is_set(self) -> bool:
        return self.event.is_set()


class TempFolder:
    """A temporary folder held from the moment it exists: made in `__enter__`, and removed in `__exit__` once the
    threads started while it was held have finished. `failed` is the folder, as written, where it could not be
    removed."""

    def __init__(self, prefix: str) -> None:
        self.prefix = prefix
        self.path: Path | None = None
        self.failed = ""
        self._threads: set[threading.Thread] = set()

    def __enter__(self) -> Path:
        self._threads = set(threading.enumerate())
        self.path = Path(tempfile.mkdtemp(prefix=self.prefix))
        return self.path

    def _wait_for_threads(self) -> None:
        deadline = time.monotonic() + THREADS_WAIT_SECONDS
        for t in [t for t in threading.enumerate() if t not in self._threads and not t.daemon]:
            t.join(max(0.0, deadline - time.monotonic()))

    def __exit__(self, *exc) -> None:
        if self.path is None:
            return
        self._wait_for_threads()
        last: OSError | None = None
        for attempt in range(REMOVE_TRIES):
            try:
                shutil.rmtree(self.path)
                return
            except FileNotFoundError:
                return
            except OSError as e:
                last = e
                time.sleep(REMOVE_PAUSE_SECONDS * (attempt + 1))
        from onetrace_console.oserror import said

        self.failed = os.fspath(self.path)
        print(
            f"error: the demo's temporary folder could not be removed: {self.failed} ({said(last) if last else ''})",
            file=sys.stderr,
        )
