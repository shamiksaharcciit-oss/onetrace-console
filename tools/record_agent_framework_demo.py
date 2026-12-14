"""Record the Agent Framework runs the tests read (tests/fixtures/agent_framework), from
examples/agent-framework-demo/app.py, in the environment requirements-demo-agent-framework.lock pins.

Each run is its own process under onetrace-auto, its outputs kept, named by `ONETRACE_RUN_ID`. Each is checked with
that environment's onetrace-verify, and the tool stops on any run that is not intact. The app's model is a stub it
serves on 127.0.0.1: no model is called and nothing leaves the machine.

Usage:
    python tools/record_agent_framework_demo.py PYTHON INTO

PYTHON is that environment's interpreter; INTO a new folder for the three runs.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
APP = REPO / "examples" / "agent-framework-demo" / "app.py"
OUT = REPO / "tests" / "fixtures" / "agent_framework"
#: Each run's name, and the app's variant it records.
RUNS = {"afwf-good": "good", "afwf-rate-changed": "rate-changed", "afwf-ceiling-changed": "ceiling-changed"}
#: Outputs only, as P15's runs are kept.
KEEP = "outputs"


def environment(runs: Path, run_id: str) -> dict[str, str]:
    """The app's environment: this one's, without any onetrace setting or model address it had, plus the run's own."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ONETRACE_", "OPENAI_"))}
    env.update(
        {"ONETRACE_RUNS": str(runs), "ONETRACE_RUN_ID": run_id, "ONETRACE_AUTO_KEEP": KEEP, "ONETRACE_QUIET": "1"}
    )
    return env


def record(python: Path, into: Path) -> list[str]:
    """Record every run into `into`; return the problems, an empty list when each run is intact."""
    verifier = python.parent / "onetrace-verify"
    problems = []
    for run_id, variant in RUNS.items():
        done = subprocess.run(
            [str(python), "-I", str(APP), variant], env=environment(into, run_id), capture_output=True, text=True
        )
        if done.returncode != 0:
            problems.append(f"{run_id}: the app exited {done.returncode}: {done.stderr.strip()[-400:]}")
            continue
        checked = subprocess.run(
            [str(verifier), "--require-artifacts", str(into / run_id)], capture_output=True, text=True
        )
        said = checked.stdout.splitlines() + checked.stderr.splitlines()
        summary = next((line for line in said if line.startswith("record ")), "")
        if checked.returncode != 0 or not summary.startswith("record intact"):
            problems.append(f"{run_id}: {summary or checked.stderr.strip()[-400:]}")
    return problems


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2:
        print(__doc__.strip().splitlines()[-3], file=sys.stderr)
        return 2
    python, into = Path(args[0]), Path(args[1])
    if into.exists():
        print(f"{into} already exists; the runs are recorded only into a new folder", file=sys.stderr)
        return 2
    into.mkdir(parents=True)
    problems = record(python, into)
    for p in problems:
        print(p, file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
