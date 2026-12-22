"""The standing rule: a check that reports success also reports what it examined.

    Every check shows that it examined more than zero items. A check that reports success
    must also report the number of items it looked at. A count of zero is a failure of the
    check, whatever its exit code.

WHY THIS IS A MODULE AND NOT A HABIT
------------------------------------
Because the register now holds three instances of one shape, each found by accident:

- **F15** — a guard that could not fire at all;
- **F18** — a test that could only fire inside a two-character window of a temp path;
- and a *check on the guards* that reported a mutation as caught when pytest had
  collected nothing.

Every one reported success for having looked at nothing. Counting is the cheapest thing
that makes that impossible to do quietly, so the count is recorded and printed rather than
left to whoever reads the assertion.

HOW IT IS USED
--------------
    def test_something(examined):
        pages = collect()
        examined(len(pages), "rendered pages")
        for page in pages:
            ...

`examined` raises if the count is zero, and records it. `pytest_terminal_summary` prints
every recorded count at the end of the run, which is where the report's per-check numbers
come from -- generated, never transcribed.

WHAT COUNTS AS A POPULATION
---------------------------
A check over a *collection* reports its size. A check asserting one named fact examines
exactly one thing and does not need telling; the rule exists for the case where a loop runs
zero times and the test passes. Where that reading is wrong, the fix is to call `examined`
in more places, not fewer -- it costs one line.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Report:
    """One check's account of what it looked at."""

    nodeid: str
    what: str
    count: int


#: Everything recorded during the session, in the order it was recorded.
RECORDS: list[Report] = []


class NothingExamined(AssertionError):
    """A check reported success over an empty population. That is a failed check."""


def record(nodeid: str, count: int, what: str) -> int:
    """Record and return `count`, refusing zero.

    Returns the count so a caller can write `n = examined(len(xs), "xs")` and keep going.
    """
    if not isinstance(count, int):
        raise NothingExamined(
            f"{nodeid}: examined() was given {count!r} ({type(count).__name__}), not a "
            f"count. The rule is about a number of items, and a truthy object is how a "
            f"zero gets past it."
        )
    if count <= 0:
        raise NothingExamined(
            f"{nodeid}: examined {count} {what}. A check that looks at nothing establishes "
            f"nothing, so this is a FAILURE of the check and not a pass with an empty "
            f"population. Either the fixture stopped producing items or the filter is "
            f"wrong; both are worth knowing."
        )
    RECORDS.append(Report(nodeid=nodeid, what=what, count=count))
    return count


def summary_lines() -> list[str]:
    """The per-check counts, and the totals, as the run's own account of its coverage."""
    if not RECORDS:
        return [
            "items examined: NOTHING WAS RECORDED. No check that ran reported a count: a test that takes no "
            "`examined` checks what it asserts; a count of 0 is the failure (NothingExamined), and a listed run "
            "that should record reads this line (tools/listed_ran.py)."
        ]
    width = max(len(r.what) for r in RECORDS)
    lines = [f"items examined, by check ({len(RECORDS)} reports):"]
    for r in RECORDS:
        lines.append(f"  {r.count:>6}  {r.what:<{width}}  {r.nodeid}")
    total = sum(r.count for r in RECORDS)
    lines.append(f"  {total:>6}  total items examined across {len(RECORDS)} reports")
    return lines


#: The tests held to the rule one by one, each failing where it passed and recorded nothing: the Windows proof's
#: cases, the list the windows-check job runs (one pytest node id a line). Every other test is held only by the
#: summary's line. The public export carries the list too; where it is absent (an sdist, which takes the tests but
#: not tools/), no test is held.
LISTED_FILE = Path(__file__).resolve().parent.parent / "tools" / "windows_proof_tests.txt"
_listed: frozenset[str] | None = None


def listed_ids() -> frozenset[str]:
    """The node ids in `LISTED_FILE`, read once; none where it is absent."""
    global _listed
    if _listed is None:
        try:
            lines = LISTED_FILE.read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            lines = []
        _listed = frozenset(s.strip() for s in lines if s.strip() and not s.lstrip().startswith("#"))
    return _listed


def held_to_record(nodeid: str, report, listed=None) -> None:
    """Turn a listed test's passing call report into a failure where it recorded nothing it examined. Read in the
    process that ran the test, a worker under xdist, where its records are (`RECORDS`)."""
    if report.when != "call" or not report.passed:
        return
    if nodeid not in (listed_ids() if listed is None else listed):
        return
    if any(r.nodeid == nodeid for r in RECORDS):
        return
    report.outcome = "failed"
    report.longrepr = (
        f"{nodeid} passed but examined nothing: it is on the Windows proof's list ({LISTED_FILE.name}), and each test "
        "there records what it examined through the `examined` fixture (tests/examined.py)."
    )
