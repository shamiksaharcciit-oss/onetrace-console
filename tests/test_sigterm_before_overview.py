"""SIGTERM is taken as Ctrl+C from before the console prints the line a reader waits for (`overview:`), so a stop sent
the moment that line appears unwinds every `with` around the console (`demo --public`'s temporary folder among them).

Deterministic: the console's own `print` is watched, and at the moment it prints `overview:` the handler for SIGTERM
must already be `_sigterm_as_interrupt`'s. The console runs in a process of its own: `serve.main` sets state on its
request handler's class, which must not reach the tests that run after this one. The end-to-end test that stops a
public demo with SIGTERM (`tests/test_cli_small_fixes.py`) is kept as it is; this one catches the window it could
only catch by chance.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
from pathlib import Path

import pytest

from tests.http_limits import limit

pytestmark = pytest.mark.skipif(not hasattr(signal, "SIGTERM"), reason="no catchable SIGTERM on this platform")

SRC = str(Path(__file__).resolve().parents[1] / "src")

#: In the child: a store made, `serve.main` run in local mode with the `overview:` line given, and at that line the
#: handler for SIGTERM recorded, then the stop sent (a KeyboardInterrupt, as SIGTERM then would be).
CHILD = r"""
import json, signal, socket, sys
from pathlib import Path
from onetrace_console import serve
from onetrace_console.__main__ import main as cli_main

root = Path(sys.argv[1])
(root / "store").mkdir(parents=True)
assert cli_main(["init-store", str(root / "store")]) == 0
with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
seen = []
real = print

def watched(*args, **kwargs):
    if args and str(args[0]).startswith("overview:"):
        h = signal.getsignal(signal.SIGTERM)
        seen.append(getattr(h, "__qualname__", repr(h)))
        raise KeyboardInterrupt
    return real(*args, **kwargs)

serve.print = watched
before = signal.getsignal(signal.SIGTERM)
try:
    got = serve.main([], overrides={"store_root": str(root), "port": port},
                     prepare=lambda store, config: ([("overview:", "")], ""))
except KeyboardInterrupt:
    got = "interrupted outside the console's own handling"
real(json.dumps({"seen": seen, "got": got, "restored": signal.getsignal(signal.SIGTERM) == before}))
"""


def test_at_the_overview_line_sigterm_is_already_taken_as_an_interrupt(tmp_path, examined):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ONETRACE_CONSOLE")}
    env.update({"PYTHONPATH": SRC, "PYTHONUTF8": "1", "ONETRACE_NEIGHBOURS_BY_DEFAULT": "0"})
    done = subprocess.run(
        [sys.executable, "-c", CHILD, str(tmp_path / "root")],
        env=env,
        capture_output=True,
        text=True,
        timeout=limit(120),
    )
    assert done.returncode == 0, done.stderr[-2000:]
    out = json.loads(done.stdout.strip().splitlines()[-1])
    examined(1, "the overview line printed")
    assert len(out["seen"]) == 1, "the overview line wasn't printed"
    assert "_sigterm_as_interrupt" in out["seen"][0], (
        f"at the overview line SIGTERM's handler was {out['seen'][0]}, not the console's interrupt"
    )
    assert out["got"] == 0, out["got"]
    assert out["restored"], "the handler wasn't put back"
