"""One console on a store folder. Today's behaviour, tried before the change: two consoles started in
one folder both served the same store. Now the second stops at once and says what to do; after the first is killed,
the next start works; replicas, a public console and a store that is no folder take no lock.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

from onetrace_console.config import Config
from tests.http_limits import limit

SRC = str(Path(__file__).resolve().parents[1] / "src")
#: One small run folder to serve.
RUN = Path(__file__).resolve().parent / "fixtures" / "demo-runs-rc2" / "ingest-day1"


def _start(folder: Path, port: int) -> subprocess.Popen:
    env = {k: v for k, v in os.environ.items() if not k.startswith("ONETRACE_CONSOLE")}
    env.update({"PYTHONPATH": SRC, "PYTHONUTF8": "1", "ONETRACE_NEIGHBOURS_BY_DEFAULT": "0"})
    import shutil

    if not (folder / "runs").exists():
        shutil.copytree(RUN, folder / "runs" / RUN.name)
    return subprocess.Popen(
        [sys.executable, "-m", "onetrace_console", "runs", "--port", str(port), "--no-watch"],
        cwd=folder,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def _serving(port: int, seconds: float = 90) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=limit(2)) as r:
                return r.status == 200
        except OSError:
            time.sleep(0.3)
    return False


def _free_port() -> int:
    import socket

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.mark.skipif(os.name == "nt", reason="a killed process is killed by signal here; Windows' own run is the PC's")
def test_a_second_console_on_one_folder_stops_and_the_next_start_after_a_kill_works(tmp_path, examined):
    first = _start(tmp_path, _free_port())
    try:
        assert _serving(int(first.args[first.args.index("--port") + 1])), first.stderr.read() if first.poll() else ""
        second = _start(tmp_path, _free_port())
        try:
            code = second.wait(60)
        except subprocess.TimeoutExpired:
            second.kill()
            pytest.fail("the second console did not stop")
        said = second.stderr.read()
        examined(2, "consoles on one folder")
        assert code == 1, said
        assert "another console is already serving the store at" in said and "replicas" in said, said
        #: Killed outright, as a crash would: the operating system lets the lock go with the process.
        first.send_signal(signal.SIGKILL)
        first.wait(30)
        third_port = _free_port()
        third = _start(tmp_path, third_port)
        try:
            assert _serving(third_port), third.stderr.read() if third.poll() else "the next start did not serve"
        finally:
            third.terminate()
            third.wait(30)
    finally:
        if first.poll() is None:
            first.terminate()
            first.wait(30)


def test_the_lock_is_held_for_the_process_and_refused_to_another(tmp_path, examined):
    from onetrace_console import store_lock

    assert store_lock.hold(tmp_path) is True
    probe = (
        "import sys; sys.path.insert(0, sys.argv[1]); from onetrace_console import store_lock; "
        "print(store_lock.hold(sys.argv[2]))"
    )
    other = subprocess.run(
        [sys.executable, "-c", probe, SRC, str(tmp_path)], capture_output=True, text=True, timeout=60
    )
    examined(1, "second process")
    assert other.stdout.strip() == "False", other.stderr


def test_replicas_a_public_console_and_a_store_that_is_no_folder_take_no_lock(examined):
    from onetrace_console import store_lock

    examined(4, "configurations")
    assert store_lock.needed(Config(), replicas=False) is True
    assert store_lock.needed(Config(), replicas=True) is False
    assert store_lock.needed(Config(public=True), replicas=False) is False
    assert store_lock.needed(Config(storage={"backend": "s3", "bucket": "b"}), replicas=False) is False
