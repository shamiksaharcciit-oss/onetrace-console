"""deploy/bicep/main.bicep suppresses one compiler diagnostic, and says why.

The build must have no warning (tests/test_template_tools.py). One line reads a value Bicep types as `null | string`:
the jobs step's role assignment on the role job (`startDbRole`) takes the jobs step identity's principal id in the true
branch of `startJobs ? … : null`, and the assignment is made only where startJobs (and createDbRole) holds, so the null
never reaches Azure. That one line carries `#disable-next-line BCP321`, with its reason on the line above; no other
diagnostic is suppressed anywhere in the file.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

BICEP = Path(__file__).resolve().parent.parent / "deploy" / "bicep" / "main.bicep"
REASON = "    // null never reaches Azure: this assignment is made only where startJobs (and createDbRole) holds."
LINE = "    principalId: startJobs ? jobsStarter!.properties.principalId : null"


def suppressions(text: str) -> list[tuple[str, str, str, str]]:
    """Each `#disable-next-line`: (the resource it sits in, its codes, the line above it, the line it suppresses)."""
    lines = text.splitlines()
    out = []
    for i, line in enumerate(lines):
        m = re.match(r"\s*#disable-next-line\s+(.+?)\s*$", line)
        if m:
            heads = [h for h in lines[:i] if re.match(r"resource \w+ ", h)]
            resource = re.match(r"resource (\w+) ", heads[-1]).group(1) if heads else ""
            out.append((resource, m.group(1), lines[i - 1], lines[i + 1] if i + 1 < len(lines) else ""))
    return out


def test_the_bicep_suppresses_one_diagnostic_on_the_jobs_step_s_role_assignment_saying_why(examined):
    got = suppressions(BICEP.read_text(encoding="utf-8"))
    examined(len(got), "suppressions in deploy/bicep/main.bicep")
    assert got == [("startDbRole", "BCP321", REASON, LINE)]


def test_sabotage_a_second_suppression_is_named():
    text = BICEP.read_text(encoding="utf-8")
    more = text.replace("resource app ", "#disable-next-line BCP318\nresource app ", 1)
    assert more != text
    with pytest.raises(AssertionError):
        assert suppressions(more) == [("startDbRole", "BCP321", REASON, LINE)]
