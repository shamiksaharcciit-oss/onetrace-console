"""The unlisted-input row's path is shown on no other surface either: the bisect page's unsettled rows leave the row
out (it is information, not a check that could not run), and an incident quoting the verifier's whole output withholds
the path, line for line. The demo's Hermes claim run keeps such a file."""

from __future__ import annotations

import dataclasses

import pytest

HERMES = "2026-11-24T09:49:40.818Z-50de8dc9"
UNLISTED = "inputs/01-hermes-model-call_1/request.json"


@pytest.fixture(scope="module")
def demo(shared_demo):
    from tests.test_checks import _require_installed
    from tests.test_one_reading import Demo

    _require_installed()
    return Demo(shared_demo["folder"], shared_demo["said"])


def _hermes(demo):
    (run,) = [r for r in demo.runs if r.run_id == HERMES]
    return run


def test_the_bisect_page_s_unsettled_rows_leave_the_unlisted_row_out(demo, tmp_path, examined):
    from onetrace_console.bisect_page import unsettled_rows
    from onetrace_console.checks import materialise
    from onetrace_console.pages import _envelope
    from onetrace_console.viewer.model import _unlisted_input, _whole_run
    from onetrace_console.viewer.record import read_record
    from onetrace_console.viewer.report import parse

    run = _hermes(demo)
    report = parse(_envelope(run, demo.store))
    whole = _whole_run(read_record(materialise(run, demo.store, tmp_path / "run")), report)
    assert [f for f in report.findings if _unlisted_input(f)], "the Hermes run's check holds the unlisted-input row"
    expected = [
        f.line
        for f in report.findings
        if f.outcome == "not_run" and f.property != "originality" and f.subject not in whole and not _unlisted_input(f)
    ]
    rows = unsettled_rows(run, demo.store)
    examined(len(rows) + 1, "unsettled rows read, and the unlisted row left out")
    assert rows == expected
    assert sum(r.count(UNLISTED) for r in rows) == 0


def test_an_incident_quoting_the_whole_output_withholds_the_unlisted_path_line_for_line(demo, monkeypatch, examined):
    from onetrace_console import incidents
    from onetrace_console.pages import _envelope
    from onetrace_console.viewer import report as report_module

    run = _hermes(demo)
    stdout = _envelope(run, demo.store)["stdout"]
    assert stdout.count(UNLISTED) == 1
    real = report_module.parse
    monkeypatch.setattr(report_module, "parse", lambda env: dataclasses.replace(real(env), rows_readable=False))
    (incident,) = incidents._contradicts(dataclasses.replace(run, check_verdict="contradicts"), demo.store)
    examined(1, "an incident quoting the whole output")
    assert incident.field_path == incidents.WHOLE_OUTPUT
    assert incident.quoted.count(UNLISTED) == 0
    assert len(incident.quoted.splitlines()) == len(stdout.splitlines())


def test_an_incident_withholds_the_path_where_parse_raises_another_error(monkeypatch):
    """A parse that fails with any error, not only an unreadable report, still leaves the quote withheld by the row's
    printed form, as the receipt page does."""
    from onetrace_console import incidents
    from onetrace_console.viewer import report as report_module

    def broken(envelope):
        raise RuntimeError("a parse that fails some other way")

    monkeypatch.setattr(report_module, "parse", broken)
    row = f"[NOT-RUN] inputs/: unlisted file -- {UNLISTED}: no receipt lists it as kept, so it is never shown"
    envelope = {"stdout": f"[PASS   ] the close receipt -- closed: by exit\n{row}\n"}
    try:
        quoted = incidents._withheld(envelope)
    except Exception as e:  # noqa: BLE001 - an error that escapes is the failure this test names
        quoted = f"raised {type(e).__name__}"
    assert quoted.count(UNLISTED) == 0 and "unlisted file -- (name withheld" in quoted, quoted
