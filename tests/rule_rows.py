"""The verifier's `--json` rows with `about`, for tests of a run that broke a rule.

The verifier installed here does not write `about` yet. `mark` adds it to the rows it prints, as its next release is to
write it: `run` for an expectation's row, `record` for every other."""

from __future__ import annotations

import json
from pathlib import Path

#: A recorded run whose record is intact and that broke one expectation, `score.low`.
BROKE_A_RULE = Path(__file__).resolve().parent / "format_05_expect" / "expect-record"


def expected(name: str) -> str | None:
    return "run" if name.startswith("expect ") else "record"


def mark(monkeypatch, about=expected) -> None:
    """Each row gets `about(its name)`; None leaves it without."""
    from onetrace_console.viewer import report

    plain = report._cli_run

    def run(*args, **kw):
        part = plain(*args, **kw)
        doc = json.loads(part["stdout"])
        for row in doc["rows"]:
            if (word := about(row["name"])) is not None:
                row["about"] = word
        return {**part, "stdout": json.dumps(doc)}

    monkeypatch.setattr(report, "_cli_run", run)
