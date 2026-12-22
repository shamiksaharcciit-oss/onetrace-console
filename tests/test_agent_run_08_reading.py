"""A real format 0.8 run (tests/fixtures/agent_run_08: Agent Framework, recorded with onetrace 0.12) as the pinned
onetrace-verify checks it and as the console reads it.

onetrace-verify 0.12 checks the run's 0.8 members (its two `agent_run` rows and `step ids are unique`, which 0.11 passes
unread) and passes the run; its only rows not PASS are each step's `effect_label as the producer documents
it`, not run because the verifier has no documented bases for agent-framework-core's effect labels, and each receipt's
originality row, as for every unanchored record. The effect labels are part of what the run claims and they were not
checked, so the console reads the run "couldn't check" (a known issue in 1.3.0's notes; LangGraph runs are unaffected).
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

RUN = Path(__file__).resolve().parent / "fixtures" / "agent_run_08" / "run"
EFFECT = "effect_label as the producer documents it"
NO_BASES = "agent-framework-core: no documented bases"
ORIGINALITY = "record is declared unanchored; this verifier can establish consistency, not originality"


def _rows(folder: Path) -> dict:
    got = subprocess.run(
        [sys.executable, "-m", "onetrace_verify.cli", "--json", "MANIFEST.json"],
        cwd=folder,
        capture_output=True,
        text=True,
    )
    return json.loads(got.stdout)


def test_the_pinned_verifier_passes_the_0_8_run_with_only_its_effect_labels_and_originality_not_run(tmp_path, examined):
    from tests.test_checks import _require_installed

    _require_installed()
    folder = shutil.copytree(RUN, tmp_path / "run")
    doc = _rows(folder)
    receipts = sorted(p.name for p in (folder / "receipts").glob("*.json"))
    steps = [r for r in receipts if not r.endswith("-onetrace-close.json")]
    examined(len(doc["rows"]), "rows of the 0.8 run")
    assert doc["summary"]["result"] == "PASS"
    #: The run's 0.8 members were checked, not passed unread: its two agent runs and the step ids they rest on.
    assert sorted(
        (r["name"], r["result"]) for r in doc["rows"] if "agent_run" in r["name"] or "step ids" in r["name"]
    ) == [
        ("receipts/05-agent-framework-agent_quoter-1.json: agent_run", "PASS"),
        ("receipts/08-agent-framework-agent_checker-2.json: agent_run", "PASS"),
        ("step ids are unique", "PASS"),
    ]
    assert sorted((r["name"], r["result"], r.get("detail")) for r in doc["rows"] if r["result"] != "PASS") == sorted(
        [(f"receipts/{f}: {EFFECT}", "NOT-RUN", NO_BASES) for f in steps]
        + [(f"receipts/{f}: originality", "NOT-RUN", ORIGINALITY) for f in receipts]
    )


def test_the_console_reads_the_0_8_run_couldn_t_check(tmp_path, store, examined):
    from onetrace_console import records
    from tests.test_format_08_notice import _stored

    run = _stored(store, shutil.copytree(RUN, tmp_path / "run"))
    examined(1, "the 0.8 run")
    assert records.state(run, store) == records.COULDNT
    #: The run's own reading names why, once, for the lists and the chip; the per-step lines stay on its pages.
    assert records.why(run, store).count(NO_BASES) == 1
