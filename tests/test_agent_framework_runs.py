"""Microsoft Agent Framework runs, recorded by onetrace-auto 0.11.0 from a real workflow on a stub model on 127.0.0.1
(examples/agent-framework-demo/app.py; tests/fixtures/agent_framework), read by the console as any run is.

1. The `[demo-agent-framework]` extra is what its lock pins, every file by its hash; none of it is the console's own.
2. The app's model is a stub on loopback, with no key; the app reads nothing from its environment.
3. Each run is intact by the console's own onetrace-verify.
4. In the console each reads "Couldn't check": onetrace-verify 0.11.0 documents no effect labels for
   the framework, and the run's Proof says so in the verifier's words, beside what the recorder could not see.
5. No public text calls Agent Framework supported.
6. Where an environment with the extra is named (`ONETRACE_DEMO_AGENT_FRAMEWORK_PYTHON`), the tool records the three
   runs again, each intact.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
APP = REPO / "examples" / "agent-framework-demo" / "app.py"
LOCK = REPO / "requirements-demo-agent-framework.lock"
RUNS = REPO / "tests" / "fixtures" / "agent_framework"
NAMES = ("afwf-good", "afwf-rate-changed", "afwf-ceiling-changed")
EXTRA = ["onetrace-auto==0.11.0", "agent-framework-openai==1.18.2", "openai==3.66.0"]
#: The framework itself, asked for by its OpenAI-compatible client and pinned by the lock.
FRAMEWORK = "agent-framework-core==1.27.0"
#: The verifier's own words where it documents no effect labels for the hook's library.
NO_BASES = "agent-framework-core: no documented bases"


def _pins(text: str) -> dict[str, list[str]]:
    out, current = {}, None
    for line in text.splitlines():
        m = re.match(r"^([A-Za-z0-9_.-]+==\S+)", line)
        if m:
            current = m.group(1).lower()
            out[current] = []
        for h in re.findall(r"--hash=sha256:([0-9a-f]{64})", line):
            out[current].append(h)
    return out


def _stored(store, name: str):
    """The run delivered as the folder console delivers a run folder (`folder_load.delivery`), and checked."""
    from onetrace_console.checks import run_and_record
    from onetrace_console.folder_load import delivery
    from onetrace_console.ingest import accept

    got = accept(delivery(RUNS / name), store)
    assert hasattr(got, "run"), got
    return run_and_record(got.run, store)


def test_the_extra_is_what_its_lock_pins_with_every_hash(examined):
    project = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    pins = _pins(LOCK.read_text(encoding="utf-8"))
    examined(len(pins), "pins in requirements-demo-agent-framework.lock")
    assert project["optional-dependencies"].get("demo-agent-framework") == EXTRA
    assert {e.lower() for e in [*EXTRA, FRAMEWORK]} <= set(pins), sorted({e.lower() for e in EXTRA} - set(pins))
    assert all(pins.values()), [p for p, h in pins.items() if not h]
    names = {d.split("==")[0].split("[")[0].split(">")[0].lower() for d in project["dependencies"]}
    assert not names & {"onetrace-auto", "agent-framework-core", "agent-framework-openai", "openai"}, names


def test_the_app_s_model_is_a_stub_on_loopback_with_no_key(examined):
    source = APP.read_text(encoding="utf-8")
    addresses = set(re.findall(r"https?://([^/:\"'{}\s]+)", source))
    examined(1, "the app")
    assert addresses == {"127.0.0.1"}, addresses
    assert 'ThreadingHTTPServer(("127.0.0.1", 0)' in source
    assert "api_key=NO_KEY" in source and "os.environ" not in source


@pytest.mark.parametrize("name", NAMES)
def test_each_run_is_intact_by_the_console_s_verifier(name, examined):
    from tests.console_scripts import required_script

    done = subprocess.run(
        [str(required_script("onetrace-verify")), "--require-artifacts", str(RUNS / name)],
        capture_output=True,
        text=True,
    )
    said = done.stdout.splitlines() + done.stderr.splitlines()
    examined(1, name)
    assert any(line.startswith("record intact") for line in said), said[-5:]


@pytest.mark.parametrize("name", NAMES)
def test_each_run_reads_couldn_t_check_and_its_proof_says_why(name, tmp_path, examined):
    from onetrace_console import records
    from onetrace_console.pages import RUN_PROOF, render_execution
    from onetrace_console.store import Store

    store = Store(tmp_path / "store")
    run = _stored(store, name)
    proof = render_execution(run, store, generated_at="2026-12-10T00:00:00+00:00").pages[RUN_PROOF]
    examined(1, name)
    assert records.state(run, store) == records.COULDNT, records.state(run, store)
    assert NO_BASES in proof, "the verifier's reason is not on the run's Proof"
    assert "workflows&#x27; executors and edges" in proof or "workflows' executors and edges" in proof


def test_no_public_text_calls_agent_framework_supported(examined):
    texts = [REPO / n for n in ("README.md", "PYPI_DESCRIPTION.md", "OPERATOR_README.md", "CHANGELOG.md")]
    texts += sorted((REPO / "docs").rglob("*.md")) + [APP, RUNS / "PROVENANCE.md", LOCK]
    found = []
    for p in texts:
        for sentence in re.split(r"(?<=[.!?])\s+", " ".join(p.read_text(encoding="utf-8").split())):
            if re.search(r"Agent Framework", sentence) and re.search(r"\bsupport", sentence, re.I):
                found.append(f"{p.relative_to(REPO)}: {sentence[:120]}")
    examined(len(texts), "public texts")
    assert found == [], found


AF_PYTHON = os.environ.get("ONETRACE_DEMO_AGENT_FRAMEWORK_PYTHON")


@pytest.mark.skipif(
    not AF_PYTHON,
    reason="no [demo-agent-framework] environment named (ONETRACE_DEMO_AGENT_FRAMEWORK_PYTHON)",
)
def test_the_tool_records_three_intact_runs_again(tmp_path, examined):
    done = subprocess.run(
        [
            sys.executable,
            str(REPO / "tools" / "record_agent_framework_demo.py"),
            str(AF_PYTHON),
            str(tmp_path / "runs"),
        ],
        capture_output=True,
        text=True,
        timeout=900,
    )
    examined(len(NAMES), "runs recorded")
    assert done.returncode == 0, done.stderr[-2000:]
    assert sorted(p.name for p in (tmp_path / "runs").iterdir()) == sorted(NAMES)
