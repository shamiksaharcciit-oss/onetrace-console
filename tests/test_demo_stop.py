"""Stopping `demo --public` while it holds its temporary folder (`demo_stop`): each in a process of its own, as a
container's terminate reaches the demo.

1. SIGTERM while the folder is being made (the window made wide on purpose): the folder is gone after the process ends.
2. A build thread still writing in the folder after SIGTERM: the stop waits for it, then the folder is gone.
3. Removal that keeps failing: the error stream names the folder, as written, and the exit is non-zero.
4. The handler only sets the stop event: SIGTERM and SIGINT sent to the process raise nothing.

Ctrl+C and Ctrl+Break on Windows aren't exercised here; the Windows batch checks them.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
PREFIX = "onetrace-console-public-demo-"

pytestmark = pytest.mark.skipif(
    os.name == "nt", reason="SIGTERM can't be caught on Windows; the Windows batch checks Ctrl+C"
)

#: Run the demo's own entry, with one piece patched by `PATCH` (Python, run first).
DRIVER = """
import sys, time, threading, tempfile, shutil, errno
from pathlib import Path
{patch}
from onetrace_console.__main__ import main
sys.exit(main(["demo", "--public", "--port", sys.argv[1]]))
"""

#: A build that keeps working in steps (so a stop is seen between them), started by the demo as its own would be.
STEPPING_BUILD = """
from onetrace_console import folder_load, startup_progress
def build(folder, builder=None):
    folder.mkdir(parents=True, exist_ok=True)
    with startup_progress.phase("building", 400) as step:
        for _ in range(400):
            time.sleep(0.05)
            step()
    return [], ""
folder_load.build_public = build
"""


def _free_port() -> int:
    from tests.test_folder_load import _free_port as free

    return free()


def _run(tmp_path: Path, patch: str, *, until) -> tuple[subprocess.Popen, Path]:
    temp = tmp_path / "tmp"
    temp.mkdir()
    script = tmp_path / "driver.py"
    script.write_text(DRIVER.format(patch=patch), encoding="utf-8")
    env = {**os.environ, "TMPDIR": str(temp), "PYTHONPATH": str(REPO / "src"), "PYTHONUTF8": "1"}
    env.pop("ONETRACE_CONSOLE_CONFIG", None)
    proc = subprocess.Popen(
        [sys.executable, "-B", str(script), str(_free_port())],
        env=env,
        cwd=tmp_path,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    deadline = time.monotonic() + 60
    while not until(temp):
        assert proc.poll() is None and time.monotonic() < deadline, (
            proc.stderr.read() if proc.poll() is not None else "waited"
        )
        time.sleep(0.01)
    return proc, temp


def _left(temp: Path) -> list[str]:
    return [p.name for p in temp.iterdir() if p.name.startswith(PREFIX)]


def test_sigterm_while_the_folder_is_made_leaves_no_folder(tmp_path, examined):
    patch = (
        "real = tempfile.mkdtemp\n"
        "def slow(*a, **k):\n    p = real(*a, **k)\n    time.sleep(2)\n    return p\n"
        "tempfile.mkdtemp = slow\n" + STEPPING_BUILD
    )
    proc, temp = _run(tmp_path, patch, until=lambda t: bool(_left(t)))
    proc.send_signal(signal.SIGTERM)
    proc.wait(timeout=60)
    examined(1, "stop inside the folder's making")
    assert _left(temp) == [], proc.stderr.read()
    assert proc.returncode == 0


def test_a_build_thread_still_writing_is_waited_for_then_the_folder_is_gone(tmp_path, examined):
    marker = tmp_path / "thread-finished"
    patch = (
        "from onetrace_console import folder_load, startup_progress\n"
        "def build(folder, builder=None):\n"
        "    folder.mkdir(parents=True, exist_ok=True)\n"
        "    def write():\n"
        "        for i in range(30):\n"
        "            (folder / f'w{i}').write_text('x')\n"
        "            time.sleep(0.05)\n"
        f"        Path({str(marker)!r}).write_text('done')\n"
        "    threading.Thread(target=write).start()\n"
        "    with startup_progress.phase('building', 400) as step:\n"
        "        for _ in range(400):\n"
        "            time.sleep(0.05)\n"
        "            step()\n"
        "    return [], ''\n"
        "folder_load.build_public = build\n"
    )
    proc, temp = _run(tmp_path, patch, until=lambda t: any((p / "demo" / "w0").exists() for p in t.glob(PREFIX + "*")))
    proc.send_signal(signal.SIGTERM)
    proc.wait(timeout=60)
    examined(1, "stop with a thread still writing")
    assert marker.read_text() == "done", "the stop didn't wait for the writing thread"
    assert _left(temp) == [], proc.stderr.read()


def test_a_folder_that_can_t_be_removed_is_named_and_the_exit_is_non_zero(tmp_path, examined):
    patch = (
        "def refuse(path, *a, **k):\n    raise OSError(errno.EBUSY, 'Device or resource busy', str(path))\n"
        "from onetrace_console import demo_stop\ndemo_stop.REMOVE_PAUSE_SECONDS = 0.01\n"
        "demo_stop.shutil.rmtree = refuse\n" + STEPPING_BUILD
    )
    proc, temp = _run(tmp_path, patch, until=lambda t: bool(_left(t)))
    proc.send_signal(signal.SIGTERM)
    proc.wait(timeout=60)
    err = proc.stderr.read()
    examined(1, "a removal that keeps failing")
    [left] = _left(temp)
    assert proc.returncode == 1, err
    assert f"the demo's temporary folder could not be removed: {temp / left}" in err


def test_the_handler_only_sets_the_stop_event(tmp_path):
    script = tmp_path / "handler.py"
    script.write_text(
        "import os, signal, time\n"
        "from onetrace_console.demo_stop import StopOnSignal\n"
        "s = StopOnSignal()\n"
        "with s:\n"
        "    s.handler(signal.SIGTERM, None)\n"
        "    for sig in (signal.SIGTERM, signal.SIGINT):\n"
        "        os.kill(os.getpid(), sig)\n"
        "        time.sleep(0.2)\n"
        "    print('set' if s.is_set() else 'not set')\n"
        "print('after')\n",
        encoding="utf-8",
    )
    env = {**os.environ, "PYTHONPATH": str(REPO / "src")}
    got = subprocess.run([sys.executable, "-B", str(script)], env=env, capture_output=True, text=True, timeout=60)
    assert got.returncode == 0, got.stderr
    assert got.stdout.split() == ["set", "after"]
