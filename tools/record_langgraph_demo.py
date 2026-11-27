"""Record the demo's P15, the LangGraph expense-claim agent (`examples/langgraph-demo/app.py`), into the runs the
console ships (`onetrace_console.demo_store.recorded`).

The app needs LangGraph, which the console never installs. Run this with the console's own Python, and name the
Python of an environment the `[demo-langgraph]` extra's lock was installed into:

    python -m venv ../lg && ../lg/bin/python -m pip install --require-hashes -r requirements-demo-langgraph.lock
    python tools/record_langgraph_demo.py --python ../lg/bin/python

Each run is its own process under onetrace-auto, its outputs kept, named by `ONETRACE_RUN_ID`. Each is checked with
that environment's onetrace-verify (`--require-artifacts`) before it replaces anything: a run that is not intact is
refused, and the shipped runs are left as they were.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
APP = REPO / "examples" / "langgraph-demo" / "app.py"
OUT = REPO / "src" / "onetrace_console" / "demo_store" / "recorded" / "p15"
#: Each run's name, and the app's variant it records, in the order they are recorded: the memory-changed run starts
#: from the store the good run left (`STORE_FROM`), so its read is of the policy the good run's `remember` wrote.
RUNS = {
    "pzz-73-langgraph-claim-good": "good",
    "pzz-74-langgraph-claim-memory-changed": "memory-changed",
    "pzz-75-langgraph-claim-setting-changed": "setting-changed",
}
#: The run whose store each run starts from, where it is not the starting policy.
STORE_FROM = {"pzz-74-langgraph-claim-memory-changed": "pzz-73-langgraph-claim-good"}
#: Outputs only: with inputs kept, onetrace-auto 0.9.1 writes an assertion onetrace-verify 0.9.1 refuses.
KEEP = "outputs"


def environment(runs: Path, run_id: str) -> dict[str, str]:
    """The app's environment: this one's, without any onetrace setting it had, plus the run's own."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("ONETRACE_")}
    env.update(
        {"ONETRACE_RUNS": str(runs), "ONETRACE_RUN_ID": run_id, "ONETRACE_AUTO_KEEP": KEEP, "ONETRACE_QUIET": "1"}
    )
    return env


def record(python: Path, into: Path) -> list[str]:
    """Record every run into `into`; return the problems, an empty list when each run is intact."""
    verifier = python.parent / "onetrace-verify"
    problems = []
    for run_id, variant in RUNS.items():
        store_in = into.parent / f"{STORE_FROM[run_id]}.store.json" if run_id in STORE_FROM else None
        store_out = into.parent / f"{run_id}.store.json"
        done = subprocess.run(
            [str(python), str(APP), variant, str(store_in or ""), str(store_out)],
            env=environment(into, run_id),
            capture_output=True,
            text=True,
        )
        if done.returncode != 0:
            problems.append(f"{run_id}: the app exited {done.returncode}: {done.stderr.strip()[-400:]}")
            continue
        checked = subprocess.run(
            [str(verifier), "--require-artifacts", str(into / run_id)], capture_output=True, text=True
        )
        #: The verifier writes its rows to stdout and its one-line summary to stderr.
        said = checked.stdout.splitlines() + checked.stderr.splitlines()
        summary = next((line for line in said if line.startswith("record ")), "")
        if checked.returncode != 0 or not summary.startswith("record intact"):
            problems.append(f"{run_id}: {summary or checked.stderr.strip()[-400:]}")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--python", required=True, type=Path, help="the Python of the [demo-langgraph] environment")
    parser.add_argument("--out", type=Path, default=OUT, help="where the recorded runs go (default: the package's)")
    args = parser.parse_args(argv)
    with tempfile.TemporaryDirectory(prefix="p15-") as tmp:
        into = Path(tmp) / "runs"
        into.mkdir()
        problems = record(args.python, into)
        if problems:
            print("refused; the shipped runs are unchanged:", *problems, sep="\n  ", file=sys.stderr)
            return 1
        if args.out.exists():
            shutil.rmtree(args.out)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(into, args.out)
    print(f"recorded {len(RUNS)} runs into {args.out}, each intact")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
