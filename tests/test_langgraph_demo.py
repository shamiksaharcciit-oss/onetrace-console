"""The demo's P15, a LangGraph expense-claim agent (`examples/langgraph-demo/app.py`), and what re-records it: the
`[demo-langgraph]` extra, its lock, and `tools/record_langgraph_demo.py`.

1. The extra is onetrace-auto, LangGraph, langgraph-checkpoint and openai, each as requirements-demo-langgraph.lock
   pins it; every pin there has its hashes, and the console's own pins are there as requirements.lock has them. None
   of the extra is a requirement of the console.
2. The app's model is a scripted endpoint it serves on 127.0.0.1: the client's base URL is loopback, its key a
   placeholder, and no other address appears in the app.
3. Where an environment with the extra is named (`ONETRACE_DEMO_LANGGRAPH_PYTHON`), the tool records the three runs,
   each intact by that environment's onetrace-verify; the memory-changed run read the policy the good run's `remember`
   node wrote (the same store, key and value digest) and answered otherwise, and the setting-changed run read the good
   run's starting policy, asked with another temperature, and answered the same.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from tests.test_pins import EXPLAIN_PINS

REPO = Path(__file__).resolve().parents[1]
LOCK = REPO / "requirements-demo-langgraph.lock"
APP = REPO / "examples" / "langgraph-demo" / "app.py"
EXTRA = ["onetrace-auto==0.11.0", "langgraph==1.2.24", "langgraph-checkpoint==4.3.2", "openai==3.58.0"]


def _pins(text: str) -> dict[str, list[str]]:
    """{name==version: its sha256 values}, for each requirement a lock names."""
    out: dict[str, list[str]] = {}
    for m in re.finditer(
        r"^([a-z0-9_.-]+(?:\[[a-z0-9_,-]+\])?==[^ ;\\]+)((?: \\\n    --hash=sha256:[0-9a-f]{64})*)", text, re.M
    ):
        name, version = m.group(1).split("==")
        out[f"{name.split('[')[0]}=={version}"] = re.findall(r"[0-9a-f]{64}", m.group(2))
    return out


def test_the_extra_is_what_its_lock_pins_with_every_hash_and_the_console_s_own_pins(examined):
    project = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["optional-dependencies"].get("demo-langgraph") == EXTRA
    pins = _pins(LOCK.read_text(encoding="utf-8"))
    #: The console's own pins the demo's environment shares: the SDK, the verifier and what they need. Explain's command
    #: and its keychain library, and neighbours by input's embedder, the console's own since 1.2, are not the demo's:
    #: that environment records runs and installs no console.
    not_the_demo = {p.split("==")[0].lower() for p in EXPLAIN_PINS} | {
        p.split("==")[0].lower() for p in _pins((REPO / "requirements-neighbours.lock").read_text(encoding="utf-8"))
    }
    console = {
        p: h
        for p, h in _pins((REPO / "requirements.lock").read_text(encoding="utf-8")).items()
        if p.split("==")[0].lower() not in not_the_demo
    }
    examined(len(pins), "pins in requirements-demo-langgraph.lock")
    assert set(EXTRA) <= set(pins), sorted(set(EXTRA) - set(pins))
    assert all(pins.values()), [p for p, h in pins.items() if not h]
    #: Each of the console's pins, at its version, with the wheel's hash the console's lock gives it.
    for pin, hashes in console.items():
        assert pin in pins and hashes[0] in pins[pin], (pin, pins.get(pin))
    names = {d.split("==")[0].split("[")[0].split(">")[0].lower() for d in project["dependencies"]}
    assert not names & {"onetrace-auto", "langgraph", "langgraph-checkpoint", "openai"}, names


def test_the_app_s_model_is_a_scripted_endpoint_on_loopback_with_no_key(examined):
    source = APP.read_text(encoding="utf-8")
    addresses = set(re.findall(r"https?://([^/:\"'{}\s]+)", source))
    examined(1, "the app")
    assert addresses == {"127.0.0.1"}, addresses
    assert 'ThreadingHTTPServer(("127.0.0.1", 0)' in source
    assert 'NO_KEY = "no-key-scripted-endpoint"' in source and "api_key=NO_KEY" in source
    assert "os.environ" not in source, "the app reads no key or setting from its environment"


LANGGRAPH_PYTHON = os.environ.get("ONETRACE_DEMO_LANGGRAPH_PYTHON")


def _answer(run: Path) -> str:
    #: Exactly one model call in each run.
    [response] = (run / "artifacts").glob("*openai-chat-completions-create*/response")
    return json.loads(response.read_bytes())["choices"][0]["message"]["content"]


def _receipt(run: Path, part: str) -> dict:
    [receipt] = (run / "receipts").glob(f"*{part}*.json")
    return json.loads(receipt.read_bytes())


@pytest.mark.skipif(
    not LANGGRAPH_PYTHON, reason="no [demo-langgraph] environment named (ONETRACE_DEMO_LANGGRAPH_PYTHON)"
)
def test_the_tool_records_three_intact_runs_that_differ_as_named(tmp_path, examined):
    out = tmp_path / "p15"
    done = subprocess.run(
        [
            sys.executable,
            str(REPO / "tools" / "record_langgraph_demo.py"),
            "--python",
            str(LANGGRAPH_PYTHON),
            "--out",
            str(out),
        ],
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stderr
    good, memory, setting = (
        out / "pzz-73-langgraph-claim-good",
        out / "pzz-74-langgraph-claim-memory-changed",
        out / "pzz-75-langgraph-claim-setting-changed",
    )
    examined(3, "recorded runs")
    assert sorted(p.name for p in out.iterdir()) == [good.name, memory.name, setting.name]
    hooks = {h["library"]: h["status"] for h in json.loads((good / "MANIFEST.json").read_bytes())["auto"]["hooks"]}
    assert {hooks.get(k) for k in ("langgraph", "langgraph-checkpoint", "openai")} == {"hooked"}, hooks
    #: The model call went to the loopback endpoint.
    assert _receipt(good, "openai")["auto"]["target"] == {"host": "127.0.0.1"}
    #: The memory read: another value, and another answer.
    assert (
        _receipt(good, "node_recall")["state_reads"][0]["digest"]
        != _receipt(memory, "node_recall")["state_reads"][0]["digest"]
    )
    assert _answer(good).startswith("approve") and _answer(memory).startswith("refer"), (_answer(good), _answer(memory))
    #: The memory-changed run read what the good run wrote: the same store, key and value digest as a write in the
    #: good run's `remember` node, the join onetrace's lineage makes.
    [read] = _receipt(memory, "node_recall")["state_reads"]
    writes = _receipt(good, "node_remember")["state_writes"]
    same = [
        w
        for w in writes
        if (w["store"], w["key_digest"], w["digest"]) == (read["store"], read["key_digest"], read["digest"])
    ]
    assert len(same) == 1, (read, writes)
    #: The setting-changed run read the same policy as the good run.
    assert (
        _receipt(setting, "node_recall")["state_reads"][0]["digest"]
        == _receipt(good, "node_recall")["state_reads"][0]["digest"]
    )
    #: The setting: another request, the same answer.
    assert _receipt(good, "openai")["inputs"][0]["digest"] != _receipt(setting, "openai")["inputs"][0]["digest"]
    assert _answer(setting) == _answer(good)
