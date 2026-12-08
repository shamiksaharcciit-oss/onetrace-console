"""A console starts in a shell that also runs onetrace: the SDK's own client variables share the console's prefix
(`ONETRACE_CONSOLE_TOKEN`, the token a run sends with), and the console reads every other variable with that prefix as
a setting. Each of the SDK's is left to the SDK: the console starts, and its start says the variable is the SDK's and
is not read, never its value. A variable that names no setting and is not the SDK's is still refused.
"""

from __future__ import annotations

import os
import queue
import re
import socket
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from onetrace_console import config_env
from onetrace_console.config import Config

REPO = Path(__file__).resolve().parents[1]
SECRET = "a-token-value-never-printed"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _start(tmp_path: Path, extra: dict[str, str]) -> tuple[subprocess.Popen, list[str], queue.Queue]:
    """`serve` with a configuration file named, as a service or a second console starts: in local mode, with none
    named, the console reads no variable at all."""
    import json

    from onetrace_console.__main__ import main as cli

    #: Sign-in is on with a configuration file named, and a console refuses a store with no device key: the store
    #: takes its key once first, as every store does before its first start.
    (tmp_path / "root").mkdir()
    assert cli(["init-store", str(tmp_path / "root")]) == 0
    conf = tmp_path / "console.json"
    conf.write_text(json.dumps({"port": _free_port(), "store_root": str(tmp_path / "root")}), encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.startswith(config_env.PREFIX)}
    env.update(PYTHONPATH=str(REPO / "src"), ONETRACE_CONSOLE_CONFIG=str(conf), **extra)
    proc = subprocess.Popen(
        [sys.executable, "-B", "-m", "onetrace_console", "serve"],
        cwd=tmp_path,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    lines: queue.Queue = queue.Queue()
    threading.Thread(target=lambda: [lines.put(x) for x in proc.stdout] and lines.put(None), daemon=True).start()
    return proc, [], lines


def _read_until(lines: queue.Queue, seen: list[str], prefix: str, timeout: float = 120) -> bool:
    while True:
        line = lines.get(timeout=timeout)
        if line is None:
            return False
        seen.append(line)
        if line.startswith(prefix):
            return True


@pytest.mark.parametrize("name", sorted(config_env.PREFIX + v for v in config_env.SDK_VARIABLES))
def test_a_console_starts_with_an_sdk_variable_set_and_says_it_is_the_sdk_s(tmp_path, name, examined):
    proc, seen, lines = _start(tmp_path, {name: SECRET})
    try:
        started = _read_until(lines, seen, "onetrace-console serving on")
        if started:
            _read_until(lines, seen, f"not read: {name}", timeout=30)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill()
    out = "".join(seen)
    examined(1, f"a console started with {name} set")
    assert started, out
    assert f"not read: {name} is onetrace's own" in out, out
    assert SECRET not in out


def test_the_sdk_s_variables_are_skipped_as_settings_and_said(examined):
    environ = {config_env.PREFIX + v: SECRET for v in config_env.SDK_VARIABLES} | {"ONETRACE_CONSOLE_PORT": "9090"}
    over, used = config_env.overlay(environ, Config())
    examined(len(environ), "variables")
    assert over == {"port": 9090} and used == [("port", "ONETRACE_CONSOLE_PORT")]
    lines = config_env.said(used)
    for v in config_env.SDK_VARIABLES:
        assert any(f"not read: {config_env.PREFIX + v} is onetrace's own" in line for line in lines), lines
    assert SECRET not in "".join(lines)


def test_sabotage_a_variable_that_is_neither_a_setting_nor_the_sdk_s_is_still_refused(examined):
    examined(1, "an unknown variable")
    with pytest.raises(ValueError, match="ONETRACE_CONSOLE_NOT_A_THING names no setting"):
        config_env.overlay({"ONETRACE_CONSOLE_NOT_A_THING": "x"}, Config())


def test_every_console_variable_the_installed_sdk_names_is_one_the_console_leaves_to_it(examined):
    import onetrace

    sdk = Path(onetrace.__file__).resolve().parent
    named = set()
    for path in sdk.rglob("*.py"):
        named |= set(re.findall(r"ONETRACE_CONSOLE_([A-Z0-9_]+)", path.read_text(encoding="utf-8", errors="replace")))
    examined(len(named), "console variables the SDK names")
    assert named, "the SDK names none: the scan read nothing"
    assert named <= set(config_env.SDK_VARIABLES), sorted(named - set(config_env.SDK_VARIABLES))
