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
    """0.11 can't tell an altered non-ASCII row from a genuine one: the console says not checked, never that it holds.
    An installed verifier 0.12 or later can: there the altered row is a failure."""
    dl = _limit()
    v = vectors[1]
    row = copy.deepcopy(v["row"])
    row["action_type"] = "payments.transfer.altered"
    assert dl.limited(_receipts([v["ref"]]), [row]) is (not _installed_at_least_0_12())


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
    assert row.outcome == "not_run" and row.detail.startswith(
        "Not checked: this check was made by onetrace-verify 0.11"
    )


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


#: A check onetrace-verify 0.12 made: it digests a non-ASCII row as onedoor delivered it, so the limit is never drawn
#: for it: the reading is keyed to the stored check's verifier. The cases above are a check stored with no verifier
#: named, which a 0.11 or earlier verifier made.
MADE_BY_0_12 = "onetrace-verify 0.12.0"


def _takes_made_by(fn) -> None:
    import inspect

    assert "made_by" in inspect.signature(fn).parameters, f"{fn.__name__} isn't keyed to the check's verifier"


def test_the_limit_is_drawn_only_for_a_check_a_verifier_below_0_12_made():
    dl = _limit()
    assert hasattr(dl, "drawn_for"), "the console names which checks the limit is drawn for"
    assert [
        dl.drawn_for(v)
        for v in (
            None,
            "onetrace-verify 0.10.0",
            "onetrace-verify 0.11.0",
            "onetrace-verify 0.12.0",
            "onetrace-verify 0.13.1",
            "another 0.11.0",
        )
    ] == [True, True, True, False, False, False]


def test_for_a_0_12_check_each_non_ascii_row_is_no_limit(vectors):
    dl = _limit()
    _takes_made_by(dl.limited)
    for v in vectors[1:]:
        assert dl.limited(_receipts([v["ref"]]), [v["row"]], made_by=MADE_BY_0_12) is False, v["name"]


def test_a_0_12_check_s_export_row_is_left_as_the_verifier_wrote_it(vectors):
    dl = _limit()
    _takes_made_by(dl.reread)
    v = vectors[1]
    report = _report((EXPORT_ROW, MISMATCH))
    assert dl.reread(report, _receipts([v["ref"]]), [v["row"]], made_by=MADE_BY_0_12) is report


def test_a_0_12_check_s_authorization_rows_are_left_as_they_are(vectors):
    dl = _limit()
    _takes_made_by(dl.reread_rows)
    v = vectors[1]
    rows = [
        {"name": "decisions: gated steps cite a decision", "result": "PASS", "detail": ""},
        {"name": EXPORT_ROW, "result": "FAIL", "detail": MISMATCH},
    ]
    assert dl.reread_rows(rows, _receipts([v["ref"]]), [v["row"]], made_by=MADE_BY_0_12) == rows


#: A check onetrace-verify 0.11 made, read again here: under an installed verifier 0.12 or later, a
#: reference that doesn't match a non-ASCII row is a real failure, since that verifier digests the row as onedoor
#: delivered it; under 0.11 it reads not checked, as before. The installed version is read as test_checked_up_to reads it.
MADE_BY_0_11 = "onetrace-verify 0.11.0"


def _installed_at_least_0_12() -> bool:
    import importlib.metadata
    import re

    m = re.match(r"(\d+)\.(\d+)", importlib.metadata.version("onetrace-verify"))
    assert m is not None
    return (int(m.group(1)), int(m.group(2))) >= (0, 12)


def test_a_0_11_check_s_altered_non_ascii_row_is_a_failure_under_0_12_and_not_checked_under_0_11(vectors):
    dl = _limit()
    v = vectors[1]
    row = copy.deepcopy(v["row"])
    row["action_type"] = "payments.transfer.altered"
    report = _report((EXPORT_ROW, MISMATCH))
    got = dl.reread(report, _receipts([v["ref"]]), [row], made_by=MADE_BY_0_11)
    if _installed_at_least_0_12():
        assert got is report and got.overall == "fail", "an altered row under 0.12 is a failure, not 'not checked'"
    else:
        assert got.decision_limited is True and got.overall == "pass"


def test_a_0_11_check_s_genuine_non_ascii_row_still_reads_not_checked(vectors):
    dl = _limit()
    v = vectors[1]
    got = dl.reread(_report((EXPORT_ROW, MISMATCH)), _receipts([v["ref"]]), [v["row"]], made_by=MADE_BY_0_11)
    assert got.decision_limited is True and got.overall == "pass"


def test_the_not_checked_words_name_the_verifier_that_made_the_check():
    dl = _limit()
    assert dl.NOT_CHECKED == (
        "Not checked: this check was made by onetrace-verify 0.11, which can't check decision rows with non-ASCII "
        "text, so it vouches for neither a genuine nor an altered one. Check the run again with this console to get a "
        "result."
    )
    assert "Console 1.2" not in dl.NOT_CHECKED


def test_an_unparseable_installed_version_keeps_an_altered_non_ascii_row_a_failure(vectors, monkeypatch):
    """Where the installed verifier's version can't be read as major.minor, it is taken as 0.12 or later: an altered
    non-ASCII row on a 0.11-made check stays a failure, never "not checked"."""
    import importlib.metadata

    dl = _limit()
    v = vectors[1]
    row = copy.deepcopy(v["row"])
    row["action_type"] = "payments.transfer.altered"
    monkeypatch.setattr(importlib.metadata, "version", lambda name: "unknown")
    report = _report((EXPORT_ROW, MISMATCH))
    got = dl.reread(report, _receipts([v["ref"]]), [row], made_by=MADE_BY_0_11)
    assert got is report and got.overall == "fail"
