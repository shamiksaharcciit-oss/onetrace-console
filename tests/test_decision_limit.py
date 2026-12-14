"""A onedoor decision row with non-ASCII text, which onetrace-verify 0.11 can't check, reads "Not checked", never
verified and never tampered; anything else the verifier fails stays a failure.

onedoor's own vectors (tests/fixtures/onedoor_non_ascii/, pinned by sha256): five rows each, an ASCII control and four
with non-ASCII text, each with the reference whose digest onedoor computed. Under onetrace-verify 0.11 the control
matches and the four don't (`digest_mismatch`). The console asks the verifier's own `decision_ref_check`, and reads the
export row as not checked only where every reference that doesn't match is a digest mismatch over rows that all hold
non-ASCII text.
"""

from __future__ import annotations

import copy
import dataclasses
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

VECTORS = Path(__file__).resolve().parent / "fixtures" / "onedoor_non_ascii"
PINNED = {
    "decision_digests_non_ascii.json": "dca60ddd59038793a0e6f803fbaa11d1b9a32885c54f381c58b02f2955219bbd",
    "decision_digests_non_ascii_0132.json": "c0e6d3a785e20d7a2064da3ad7ff40f2972455d92d664acf61eba61d2e3c357d",
}
EXPORT_ROW = "decisions: the decision is in the export"
MISMATCH = "a reference's outcome against the export is 'digest_mismatch', not 'matches'"


def _limit():
    spec = importlib.util.find_spec("onetrace_console.decision_limit")
    assert spec is not None, "the console reads the verifier's known limit with non-ASCII decision rows"
    from onetrace_console import decision_limit

    return decision_limit


def _vectors(name: str) -> list[dict]:
    raw = (VECTORS / name).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == PINNED[name], f"{name} isn't the file onedoor gave"
    return json.loads(raw)["vectors"]


def _receipts(refs: list[dict]) -> list[dict]:
    return [{"authorization": {"decisions": [{"ref": r} for r in refs]}}]


@pytest.fixture(params=sorted(PINNED), ids=["0.13.1", "0.13.2"])
def vectors(request):
    return _vectors(request.param)


def test_the_ascii_control_verifies_and_is_no_limit(vectors):
    dl = _limit()
    control = vectors[0]
    assert dl.limited(_receipts([control["ref"]]), [control["row"]]) is False


def test_each_non_ascii_row_reads_not_checked(vectors):
    dl = _limit()
    for v in vectors[1:]:
        assert dl.limited(_receipts([v["ref"]]), [v["row"]]) is True, v["name"]


def test_a_tampered_ascii_row_still_fails(vectors):
    dl = _limit()
    row = copy.deepcopy(vectors[0]["row"])
    row["action_type"] = "payments.transfer.altered"
    assert dl.limited(_receipts([vectors[0]["ref"]]), [row]) is False


def test_a_tampered_non_ascii_row_reads_not_checked_never_verified(vectors):
    """0.11 can't tell an altered non-ASCII row from a genuine one: the console says not checked, never that it holds."""
    dl = _limit()
    v = vectors[1]
    row = copy.deepcopy(v["row"])
    row["action_type"] = "payments.transfer.altered"
    assert dl.limited(_receipts([v["ref"]]), [row]) is True


def test_a_receipt_citing_one_non_ascii_row_and_one_tampered_ascii_row_fails(vectors):
    dl = _limit()
    ascii_row = copy.deepcopy(vectors[0]["row"])
    ascii_row["action_type"] = "payments.transfer.altered"
    refs = [vectors[1]["ref"], vectors[0]["ref"]]
    assert dl.limited(_receipts(refs), [vectors[1]["row"], ascii_row]) is False


def _report(*failing: tuple[str, str]):
    from onetrace_console.viewer.report import Finding, Report

    rows = [Finding("pass", "manifest", "chain head", "", "PASS manifest: chain head")]
    rows += [
        Finding("fail", name.split(": ", 1)[0], name.split(": ", 1)[1], detail, f"FAIL {name}")
        for name, detail in failing
    ]
    return Report(
        ran_at="2026-12-13T00:00:00+00:00",
        command=("onetrace-verify",),
        cwd_note="where.run",
        exit_status="1",
        output="",
        findings=tuple(rows),
        overall="fail",
        source="rows",
        outputs_required=("1", "fail"),
        outputs_failing=tuple(n for n, _d in failing),
    )


def test_the_report_s_export_row_reads_not_checked_where_the_limit_explains_it(vectors):
    dl = _limit()
    v = vectors[1]
    got = dl.reread(_report((EXPORT_ROW, MISMATCH)), _receipts([v["ref"]]), [v["row"]])
    assert got.decision_limited is True and got.overall == "pass"
    (row,) = [f for f in got.findings if f"{f.subject}: {f.property}" == EXPORT_ROW]
    assert row.outcome == "not_run" and row.detail.startswith("Not checked: a known limit of onetrace-verify 0.11")


def test_another_failing_row_or_another_outcome_leaves_the_report_failing(vectors):
    dl = _limit()
    v = vectors[1]
    receipts, rows = _receipts([v["ref"]]), [v["row"]]
    other = _report((EXPORT_ROW, MISMATCH), ("decisions: the permit covers the recorded action", "no permit"))
    assert dl.reread(other, receipts, rows) is other
    damaged = _report((EXPORT_ROW, "the export file or its .sha256 sidecar is damaged"))
    assert dl.reread(damaged, receipts, rows) is damaged
    assert dl.reread(_report((EXPORT_ROW, MISMATCH)), receipts, None).overall == "fail", "no export kept: no reading"


def test_the_authorization_rows_read_the_same_way(vectors):
    dl = _limit()
    v = vectors[1]
    rows = [
        {"name": "decisions: gated steps cite a decision", "result": "PASS", "detail": ""},
        {"name": EXPORT_ROW, "result": "FAIL", "detail": MISMATCH},
    ]
    got = dl.reread_rows(rows, _receipts([v["ref"]]), [v["row"]])
    assert [r["result"] for r in got] == ["PASS", "NOT-RUN"]
    tampered = copy.deepcopy(vectors[0]["row"])
    tampered["action_type"] = "payments.transfer.altered"
    assert dl.reread_rows(rows, _receipts([vectors[0]["ref"]]), [tampered]) == rows


def test_the_stored_report_is_never_changed(vectors):
    dl = _limit()
    v = vectors[1]
    before = _report((EXPORT_ROW, MISMATCH))
    kept = dataclasses.replace(before)
    dl.reread(before, _receipts([v["ref"]]), [v["row"]])
    assert before == kept


def test_a_reference_that_is_not_a_digest_mismatch_is_no_limit(vectors):
    """Only `digest_mismatch` is the known limit: a malformed reference over the same non-ASCII row still fails."""
    dl = _limit()
    v = vectors[1]
    malformed = {**v["ref"], "format": "onedoor-decision-ref/0"}
    assert dl.limited(_receipts([malformed]), [v["row"]]) is False


def test_the_authorization_rows_with_a_second_failure_stay_as_they_are(vectors):
    dl = _limit()
    v = vectors[1]
    rows = [
        {"name": EXPORT_ROW, "result": "FAIL", "detail": MISMATCH},
        {"name": "decisions: the permit covers the recorded action", "result": "FAIL", "detail": "no permit"},
    ]
    assert dl.reread_rows(rows, _receipts([v["ref"]]), [v["row"]]) == rows
