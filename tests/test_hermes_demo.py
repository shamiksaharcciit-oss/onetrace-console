"""The demo's Hermes Agent run and what re-records it: `examples/hermes-demo`, requirements-demo-hermes.lock and
`tools/record_hermes_demo.py`.

1. The lock pins hermes-agent 0.19.0 and every other distribution with its hashes, onetrace and onetrace-verify as
   the console's lock pins their wheels; Hermes is neither a dependency of the console nor an extra.
2. The plugin folder is onetrace's Hermes plugin as installed: its plugin.yaml is onetrace's with only the name
   changed, and its code imports onetrace's `register`.
3. The scripted endpoint answers on 127.0.0.1 alone, plainly and as a stream, the same text each way.
4. The recording's machine is the demo's own: home /home/demo, working folder /demo, kernel version `demo` by the
   harness's sitecustomize, no Python toolchain line; Hermes' code is not changed.
5. Where a Hermes environment is named (`ONETRACE_DEMO_HERMES_PYTHON`) and /demo and /home/demo are there and empty,
   the tool records one run: its request and response kept, intact by the console's own verifier with its output files
   required and no FAIL row, its one step Hermes' model call, Hermes 0.19.0 named as what it runs on, and none of this
   machine's kernel version, host name or home folder in it.
"""

from __future__ import annotations

import http.client
import json
import os
import re
import subprocess
import sys
import tomllib
from importlib import resources
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
EXAMPLE = REPO / "examples" / "hermes-demo"
LOCK = REPO / "requirements-demo-hermes.lock"


def _pins(text: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    pattern = r"^([a-z0-9_.-]+(?:\[[a-z0-9_,-]+\])?==[^ ;\\]+)((?: \\\n    --hash=sha256:[0-9a-f]{64})*)"
    for m in re.finditer(pattern, text, re.M):
        name, version = m.group(1).split("==")
        out[f"{name.split('[')[0]}=={version}"] = re.findall(r"[0-9a-f]{64}", m.group(2))
    return out


def test_the_lock_pins_hermes_0_19_0_and_every_distribution_with_its_hashes(examined):
    pins = _pins(LOCK.read_text(encoding="utf-8"))
    examined(len(pins), "pins in requirements-demo-hermes.lock")
    assert "hermes-agent==0.19.0" in pins and all(pins.values()), [p for p, h in pins.items() if not h]
    #: onetrace 0.10.0's, not the console's own 0.11.0: see the next test.
    for pin in ("onetrace==0.10.0", "onetrace-verify==0.10.0"):
        assert pin in pins, pin
    project = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    named = project["dependencies"] + [d for extra in project["optional-dependencies"].values() for d in extra]
    assert not [d for d in named if d.lower().startswith("hermes")], named


def test_the_lock_s_onetrace_records_the_lock_s_hermes(examined):
    """onetrace 0.11's plugin records nothing on a Hermes Agent older than its minimum, so a lock holding both would
    record no run: read from the installed plugin, with no Hermes environment."""
    from onetrace.hermes import _plugin

    pins = dict(p.split("==") for p in _pins(LOCK.read_text(encoding="utf-8")))
    examined(1, "pair of onetrace and Hermes Agent")
    assert _plugin.hermes_below_minimum("0.19.0") is True, "the plugin installed beside the console refuses 0.19.0"
    assert not (
        _plugin.hermes_below_minimum(pins["hermes-agent"]) and tuple(map(int, pins["onetrace"].split("."))) >= (0, 11)
    ), (pins["onetrace"], pins["hermes-agent"])


def test_the_plugin_folder_is_onetrace_s_plugin_as_installed(examined):
    installed = resources.files("onetrace.hermes").joinpath("plugin.yaml").read_text(encoding="utf-8")
    here = (EXAMPLE / "onetrace-recorder" / "plugin.yaml").read_text(encoding="utf-8")
    examined(1, "the plugin folder")
    assert here == installed.replace("name: onetrace\n", "name: onetrace-recorder\n", 1) and here != installed
    code = (EXAMPLE / "onetrace-recorder" / "__init__.py").read_text(encoding="utf-8")
    statements = [
        line for line in code.splitlines() if line and not line.startswith((" ", '"""', "#")) and "=" not in line
    ]
    assert [s for s in statements if s.startswith(("import", "from"))] == ["from onetrace.hermes import register"]
    assert sorted(p.name for p in (EXAMPLE / "onetrace-recorder").iterdir() if p.name != "__pycache__") == [
        "__init__.py",
        "plugin.yaml",
    ]


def _ask(port: int, body: dict) -> bytes:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    conn.request("POST", "/v1/chat/completions", json.dumps(body), {"Content-Type": "application/json"})
    reply = conn.getresponse()
    assert reply.status == 200, reply.status
    return reply.read()


def test_the_endpoint_answers_on_loopback_plainly_and_as_a_stream(examined):
    source = (EXAMPLE / "endpoint.py").read_text(encoding="utf-8")
    assert set(re.findall(r"\(\"([0-9.]+)\", 0\)", source)) == {"127.0.0.1"} and "http://" not in source
    server = subprocess.Popen([sys.executable, "-I", str(EXAMPLE / "endpoint.py")], stdout=subprocess.PIPE, text=True)
    try:
        port = int(server.stdout.readline())
        examined(2, "requests, plain and streamed")
        plain = json.loads(_ask(port, {"model": "m", "messages": [{"role": "user", "content": "q"}]}))
        streamed = _ask(port, {"model": "m", "stream": True, "messages": [{"role": "user", "content": "q"}]})
    finally:
        server.terminate()
        server.wait(timeout=30)
    text = plain["choices"][0]["message"]["content"]
    events = [line[len("data: ") :] for line in streamed.decode("utf-8").splitlines() if line.startswith("data: ")]
    assert events[-1] == "[DONE]"
    joined = "".join(json.loads(e)["choices"][0]["delta"].get("content") or "" for e in events[:-1])
    assert joined.strip() == text and text.startswith("The claim of 120.00 EUR")


def test_the_recording_s_machine_is_the_demo_s_own(examined):
    from tools import record_hermes_demo as r

    env = r.environment(Path("/records"))
    harness = (EXAMPLE / "harness" / "sitecustomize.py").read_text(encoding="utf-8")
    examined(1, "the recording's environment")
    assert (env["HOME"], env["HERMES_HOME"], env["TERMINAL_CWD"]) == ("/home/demo", "/home/demo/.hermes", "/demo")
    assert env["PYTHONPATH"] == str(EXAMPLE / "harness") and env["ONETRACE_HERMES_KEEP"] == "1"
    assert 'platform.release = lambda: "demo"' in harness
    assert "environment_probe: false" in r.CONFIG
    assert set(env) - {"PATH", "LC_ALL", "ONETRACE_HERMES_DIR"} - {k for k in env if "proxy" in k.lower()} == {
        "HOME",
        "HERMES_HOME",
        "TERMINAL_CWD",
        "PYTHONPATH",
        "ONETRACE_HERMES_KEEP",
    }


HERMES_PYTHON = os.environ.get("ONETRACE_DEMO_HERMES_PYTHON")
DEMO_READY = all(p.is_dir() and not any(p.iterdir()) for p in (Path("/demo"), Path("/home/demo")))


@pytest.mark.skipif(
    not HERMES_PYTHON or not DEMO_READY,
    reason="no Hermes environment named (ONETRACE_DEMO_HERMES_PYTHON), or /demo and /home/demo not there and empty",
)
def test_the_tool_records_one_intact_hermes_run(tmp_path, examined):
    from tests.console_scripts import required_script

    out = tmp_path / "p16"
    done = subprocess.run(
        [
            sys.executable,
            str(REPO / "tools" / "record_hermes_demo.py"),
            "--python",
            str(HERMES_PYTHON),
            "--out",
            str(out),
        ],
        capture_output=True,
        text=True,
        timeout=600,
    )
    assert done.returncode == 0, done.stderr
    [run] = out.iterdir()
    examined(1, "recorded run")
    assert run.name == "pzz-76-hermes-claim"
    checked = subprocess.run(
        [str(required_script("onetrace-verify")), "--require-closed", "--require-artifacts", str(run)],
        capture_output=True,
        text=True,
    )
    assert checked.returncode == 0, checked.stderr
    assert not [line for line in checked.stdout.splitlines() if line.startswith("[FAIL")]
    manifest = json.loads((run / "MANIFEST.json").read_bytes())
    assert manifest["agent"]["runs_on"] == {"kind": "framework", "name": "hermes-agent", "version": "0.19.0"}
    stages = [json.loads(p.read_bytes())["stage"]["name"] for p in sorted((run / "receipts").glob("*.json"))]
    assert stages == ["hermes.model_call", "onetrace.close"], stages
    assert sorted(p.relative_to(run).as_posix() for p in run.rglob("*") if p.is_file()) == [
        "MANIFEST.json",
        #: onetrace 0.10's plugin keeps an answered call's model-call record (`model-call-record/1.2`) beside it.
        "artifacts/01-hermes-model-call_1/model_call.json",
        "artifacts/01-hermes-model-call_1/response.json",
        "inputs/01-hermes-model-call_1/request.json",
        "receipts/01-hermes-model-call_1.json",
        "receipts/02-onetrace-close.json",
    ]
    import platform
    import socket

    for value in (platform.release(), socket.gethostname(), os.path.expanduser("~"), str(tmp_path)):
        assert not [p for p in run.rglob("*") if p.is_file() and value.encode() in p.read_bytes()], value
    request = (run / "inputs" / "01-hermes-model-call_1" / "request.json").read_text(encoding="utf-8")
    assert "Host: Linux (demo)" in request and "User home directory: /home/demo" in request
    assert "Current working directory: /demo" in request


def test_the_demo_machine_s_paths_are_posix_on_any_host(examined):
    """The demo's machine is POSIX whatever host records it: its paths are PurePosixPath, never the host's Path, which
    on Windows would give Hermes `\\home\\demo`."""
    from pathlib import PurePosixPath

    from tools import record_hermes_demo as r

    examined(3, "the demo machine's paths")
    for p in (r.DEMO_HOME, r.DEMO_CWD, r.HERMES_HOME):
        assert type(p) is PurePosixPath, (p, type(p))
