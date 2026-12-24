"""A decision row onetrace-verify 0.11 can't check: the onedoor decision rows with non-ASCII text.

onetrace-verify 0.11 computes a decision row's digest in a way that differs from onedoor's wherever the row holds
non-ASCII text (fixed in onetrace 0.12), so its "decisions: the decision is in the export" row fails for a genuine
row, and would fail for an altered one too. That row then says nothing either way. Where it is the only failing row,
the console asks the verifier's own `decision_ref_check` about each reference the run cites, against the export kept
beside the run, and reads the row as not checked only where every reference that doesn't match is a
`digest_mismatch` and every export row carrying its request id holds non-ASCII text. Any other failing row, any other
outcome, or a failing reference over ASCII-only rows leaves the report as it is: a failure.

The stored check is never changed: this is a reading of it, made where rung 1 and the authorization rung are read.
It is made only for a check a verifier below 0.12 made (`drawn_for`): the check names the verifier that made it
(`checks.checked_by`), and one stored before a check named it was made by console 1.1 or earlier, whose verifier was
0.11 or earlier. A check onetrace-verify 0.12 or later made is read as the verifier wrote it.
"""

from __future__ import annotations

import dataclasses
import json
import re

from onetrace_console.bounded_json import load_json_bounded

#: The verifier's row, as `onetrace_verify.decisions.CHECK_EXPORT` names it.
EXPORT_ROW = "decisions: the decision is in the export"
#: What the verifier says on that row when a reference's digest doesn't match.
MISMATCH_DETAIL = "'digest_mismatch'"
NOT_CHECKED = (
    "Not checked: this check was made by onetrace-verify 0.11, which can't check decision rows with non-ASCII text, "
    "so it vouches for neither a genuine nor an altered one. Check the run again with this console to get a result."
)
#: The first verifier that digests a non-ASCII decision row as onedoor delivered it.
FIXED_IN = (0, 12)


def drawn_for(made_by: str | None) -> bool:
    """Whether the limit is drawn for a check that names `made_by` as its verifier (`checks.checked_by`): one stored
    with none named (made by 0.11 or earlier), or onetrace-verify below 0.12. Any other names nothing to explain."""
    if made_by is None:
        return True
    m = re.fullmatch(r"onetrace-verify (\d+)\.(\d+)(?:\.\S+)?", made_by)
    return m is not None and (int(m.group(1)), int(m.group(2))) < FIXED_IN


def _installed_verifier() -> tuple[int, int]:
    """The installed onetrace-verify's major and minor, read as tests/test_checked_up_to.py reads it; a version not
    read as major.minor is taken as `FIXED_IN`, so a mismatch stays a failure."""
    import importlib.metadata

    m = re.match(r"(\d+)\.(\d+)", importlib.metadata.version("onetrace-verify"))
    return (int(m.group(1)), int(m.group(2))) if m is not None else FIXED_IN


#: The most an export is read to, as the verifier's own reading of it is bounded.
MAX_EXPORT_BYTES = 64 * 1024 * 1024


def export_rows(store, key: str) -> list[dict] | None:
    """The decision export kept beside run `key`, as rows; None where none is kept or it can't be read as rows."""
    from onetrace_console import beside

    held = beside.read(store, key).get(beside.DECISIONS)
    if not isinstance(held, str):
        return None
    try:
        raw = store.get(held)
    except (KeyError, OSError):
        return None
    if raw is None or len(raw) > MAX_EXPORT_BYTES:
        return None
    rows = []
    for line in raw.decode("utf-8", "replace").splitlines():
        if not line.strip():
            continue
        try:
            row = load_json_bounded(line, "a decision export row")
        except (ValueError, RecursionError):
            return None
        if not isinstance(row, dict):
            return None
        rows.append(row)
    return rows


def _non_ascii(row: dict) -> bool:
    return any(ord(c) > 0x7F for c in json.dumps(row, ensure_ascii=False))


def limited(receipts: list[dict], rows: list[dict], made_by: str | None = None) -> bool:
    """For a check `drawn_for` names: every reference the run cites either matches an ASCII-only row by the installed
    verifier's own check, or is over export rows that all hold non-ASCII text, where the verifier that made the check
    couldn't tell (`digest_mismatch` under 0.11; under 0.12 such a row may also match); and at least one is of that
    second kind. For any other check, False."""
    if not drawn_for(made_by):
        return False
    from onetrace_verify import onedoor_ref
    from onetrace_verify.decisions import _all_refs

    refs: list[dict] = [
        e["ref"] for _n, _a, _t, e in _all_refs(receipts) if isinstance(e, dict) and isinstance(e.get("ref"), dict)
    ]
    unmatched = 0
    for ref in refs:
        outcome = onedoor_ref.decision_ref_check(ref, rows)
        same = [r for r in rows if r.get("request_id") == ref.get("request_id")]
        non_ascii = bool(same) and all(_non_ascii(r) for r in same)
        if outcome == onedoor_ref.MATCHES:
            #: A 0.11 verifier mismatched this row where it holds non-ASCII text; an ASCII row it matched too.
            unmatched += non_ascii
            continue
        if outcome != onedoor_ref.DIGEST_MISMATCH or not non_ascii:
            return False
        if _installed_verifier() >= FIXED_IN:
            #: The installed verifier digests the row as onedoor delivered it: a mismatch is a real failure.
            return False
        unmatched += 1
    return unmatched > 0


def reread(report, receipts: list[dict], rows: list[dict] | None, made_by: str | None = None):
    """`report` with the export row read as not checked where the limit explains its failure, else as it is. Both of
    the check's runs must fail on that row alone: the plain one's rows, and the one with output files required."""
    if report is None or rows is None or not report.rows_readable:
        return report
    failing = [f for f in report.findings if f.outcome == "fail"]
    names = {f"{f.subject}: {f.property}" if f.subject else f.property for f in failing}
    if names != {EXPORT_ROW} or not all(MISMATCH_DETAIL in f.detail for f in failing):
        return report
    if report.outputs_required is not None and report.outputs_required[1] == "fail":
        if set(report.outputs_failing) != {EXPORT_ROW}:
            return report
    if not limited(receipts, rows, made_by):
        return report
    findings = tuple(
        dataclasses.replace(f, outcome="not_run", detail=NOT_CHECKED) if f in failing else f for f in report.findings
    )
    required = report.outputs_required
    if required is not None and required[1] == "fail":
        required = ("0", "pass")
    return dataclasses.replace(
        report, findings=findings, overall="pass", outputs_required=required, decision_limited=True
    )


def reread_rows(
    rows: list[dict], receipts: list[dict], export: list[dict] | None, made_by: str | None = None
) -> list[dict]:
    """The verifier's `decisions:` rows (`{"name", "result", "detail"}`, as the authorization rung reads them), with the
    export row read as not checked under the same rule as `reread`: it is the only one that failed, as a digest
    mismatch, and the limit explains it. Otherwise the rows as they are."""
    if export is None:
        return rows
    failed = [r for r in rows if r.get("result") == "FAIL"]
    if len(failed) != 1 or failed[0].get("name") != EXPORT_ROW or MISMATCH_DETAIL not in str(failed[0].get("detail")):
        return rows
    if not limited(receipts, export, made_by):
        return rows
    return [{**r, "result": "NOT-RUN", "detail": NOT_CHECKED} if r is failed[0] else r for r in rows]
