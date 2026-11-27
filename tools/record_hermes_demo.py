"""Record the demo's Hermes Agent run (P16) into the runs the console ships (`onetrace_console.demo_store.recorded`).

Hermes Agent and onetrace's Hermes plugin record it: one turn of `hermes -z`, answered by the scripted endpoint in
`examples/hermes-demo/endpoint.py` on 127.0.0.1. Hermes needs packages the console's own pins conflict with, so it runs
from an environment of its own, installed from requirements-demo-hermes.lock:

    python -m venv ../hermes && ../hermes/bin/python -m pip install --require-hashes -r requirements-demo-hermes.lock
    python tools/record_hermes_demo.py --python ../hermes/bin/python

Hermes writes the machine it runs on into its system prompt: the kernel version, the user's home folder and the
working folder. The run keeps its request, so each is the demo's own, fixed in the recording and not in Hermes' code:

- the home folder `/home/demo` (HOME), Hermes' own folder `/home/demo/.hermes` (HERMES_HOME);
- the working folder `/demo` (Hermes is started there, and TERMINAL_CWD names it);
- the kernel version `demo`, by `examples/hermes-demo/harness/sitecustomize.py` on PYTHONPATH;
- no Python toolchain line (Hermes' `agent.environment_probe: false`).

`/demo` and `/home/demo` must exist and be empty: make them as root, or record in a container. Hermes' own folder is
made for the run and removed after it. Every proxy variable names a closed port on 127.0.0.1, with only 127.0.0.1
exempt, so any request Hermes made elsewhere would fail rather than leave the machine.

The run must be the only one written; verify, with its output files required, with no FAIL row by that environment's
onetrace-verify; and hold none of this machine's kernel version, host name or home folder, nor the path of the
temporary folder or of this repository. Otherwise it is refused and the shipped run is left as it was. The run id is
the plugin's own, the time it was recorded: the plugin gives no way to set it.
"""

from __future__ import annotations

import argparse
import os
import platform
import shutil
import socket
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath

REPO = Path(__file__).resolve().parents[1]
EXAMPLE = REPO / "examples" / "hermes-demo"
OUT = REPO / "src" / "onetrace_console" / "demo_store" / "recorded" / "p16"
RUN = "pzz-76-hermes-claim"
PROMPT = "Expense claim: taxi to the airport, 120.00 EUR. Travel policy limit: 150.00 EUR. Approve or refer?"
CLOSED = "http://127.0.0.1:9"
DEMO_HOME = PurePosixPath("/home/demo")
DEMO_CWD = PurePosixPath("/demo")
#: The demo machine is POSIX on any host that records it: these name its paths, and `Path(...)` reads one here.
HERMES_HOME = DEMO_HOME / ".hermes"
CONFIG = """model:
  default: example-scripted-model
  provider: custom
  base_url: http://127.0.0.1:{port}/v1
  api_key: no-key-scripted-endpoint
  context_length: 128000
toolsets: []
agent:
  environment_probe: false
plugins:
  enabled: [onetrace-recorder]
"""


def environment(records: Path) -> dict[str, str]:
    """Hermes' whole environment: the demo's machine, and nothing of the caller's."""
    env = {
        "PATH": "/usr/bin:/bin",
        "HOME": str(DEMO_HOME),
        "HERMES_HOME": str(HERMES_HOME),
        "TERMINAL_CWD": str(DEMO_CWD),
        "PYTHONPATH": str(EXAMPLE / "harness"),
        "LC_ALL": "C.UTF-8",
        "ONETRACE_HERMES_DIR": str(records),
        "ONETRACE_HERMES_KEEP": "1",
    }
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        env[name] = CLOSED
    env.update({"NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1"})
    return env


def machine_details(tmp: Path) -> dict[str, str]:
    """What must not be in the run: this machine's own details, and the folders the recording used."""
    details = {
        "kernel version": platform.release(),
        "host name": socket.gethostname(),
        "home folder": os.path.expanduser("~"),
        "temporary folder": str(tmp),
        "repository": str(REPO),
    }
    return {k: v for k, v in details.items() if v and v not in ("/", str(DEMO_HOME))}


def ready() -> list[str]:
    """Where the demo's folders are not there, or not empty."""
    return [
        f"{p} must exist and be empty" for p in (Path(DEMO_HOME), Path(DEMO_CWD)) if not p.is_dir() or any(p.iterdir())
    ]


def record(python: Path, tmp: Path) -> tuple[Path | None, list[str]]:
    """Run one Hermes turn; return its run folder and the problems, an empty list when it may ship."""
    records = tmp / "records"
    shutil.copytree(EXAMPLE / "onetrace-recorder", Path(HERMES_HOME) / "plugins" / "onetrace-recorder")
    endpoint = subprocess.Popen(
        [str(python), "-I", str(EXAMPLE / "endpoint.py")],
        stdout=subprocess.PIPE,
        text=True,
        env={"PATH": "/usr/bin:/bin"},
    )
    try:
        port = int(endpoint.stdout.readline())
        (Path(HERMES_HOME) / "config.yaml").write_text(CONFIG.format(port=port), encoding="utf-8")
        done = subprocess.run(
            [str(python.parent / "hermes"), "-z", PROMPT],
            env=environment(records),
            cwd=DEMO_CWD,
            capture_output=True,
            text=True,
            timeout=300,
        )
    finally:
        endpoint.terminate()
        endpoint.wait(timeout=30)
    if done.returncode != 0:
        return None, [f"hermes exited {done.returncode}: {done.stderr.strip()[-400:]}"]
    runs = sorted((records / "runs").glob("*")) if (records / "runs").is_dir() else []
    if len(runs) != 1:
        return None, [f"{len(runs)} runs written, not one: {[r.name for r in runs]}"]
    run = runs[0]
    checked = subprocess.run(
        [str(python.parent / "onetrace-verify"), "--require-artifacts", str(run)], capture_output=True, text=True
    )
    said = checked.stdout.splitlines() + checked.stderr.splitlines()
    summary = next((line for line in said if line.startswith("record ")), "")
    problems = []
    if checked.returncode != 0 or not summary.startswith("record intact"):
        problems.append(summary or checked.stderr.strip()[-400:])
    problems += [line for line in said if line.startswith("[FAIL")]
    for what, value in machine_details(tmp).items():
        named = [
            p.relative_to(run).as_posix() for p in run.rglob("*") if p.is_file() and value.encode() in p.read_bytes()
        ]
        if named:
            problems.append(f"the {what} is in {named}")
    return run, problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--python", required=True, type=Path, help="the Python of the Hermes environment")
    parser.add_argument("--out", type=Path, default=OUT, help="where the recorded run goes (default: the package's)")
    args = parser.parse_args(argv)
    missing = ready()
    if missing:
        print("refused:", *missing, sep="\n  ", file=sys.stderr)
        return 2
    with tempfile.TemporaryDirectory(prefix="p16-") as tmp:
        try:
            run, problems = record(args.python, Path(tmp))
            if not problems and any(Path(DEMO_CWD).iterdir()):
                problems.append(f"Hermes wrote into {DEMO_CWD}: {sorted(p.name for p in Path(DEMO_CWD).iterdir())}")
            if problems:
                print("refused; the shipped run is unchanged:", *problems, sep="\n  ", file=sys.stderr)
                return 1
            if args.out.exists():
                shutil.rmtree(args.out)
            args.out.mkdir(parents=True)
            shutil.copytree(run, args.out / RUN)
        finally:
            #: Hermes' own folder, made for this run.
            shutil.rmtree(HERMES_HOME, ignore_errors=True)
    print(f"recorded {RUN} into {args.out}, intact, in the demo's machine")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
