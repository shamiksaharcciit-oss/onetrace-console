"""The unlisted-input row's path is withheld even where the printed line and the parsed row's line differ (a trailing
space): the row is found by its printed form as well as by its identity, on the receipt page and on the run's pages."""

from __future__ import annotations

import copy
import dataclasses
import re
from html import unescape

import pytest

HERMES = "2026-11-24T09:49:40.818Z-50de8dc9"
UNLISTED = "inputs/01-hermes-model-call_1/request.json"


@pytest.fixture(scope="module")
def demo(shared_demo):
    from tests.test_checks import _require_installed
    from tests.test_one_reading import Demo

    _require_installed()
    return Demo(shared_demo["folder"], shared_demo["said"])


def _spaced(demo):
    """The Hermes run, its stored report, that report parsed, and a copy whose unlisted row's printed line ends in a
    space: the parsed row's line no longer equals the printed one."""
    from onetrace_console.pages import _envelope
    from onetrace_console.viewer.report import parse

    (run,) = [r for r in demo.runs if r.run_id == HERMES]
    envelope = _envelope(run, demo.store)
    report = parse(envelope)
    lines = envelope["stdout"].split("\n")
    (i,) = [k for k, line in enumerate(lines) if UNLISTED in line]
    spaced = copy.deepcopy(envelope)
    spaced["stdout"] = "\n".join(lines[:i] + [lines[i] + " "] + lines[i + 1 :])
    return run, report, spaced


def test_the_receipt_page_withholds_a_path_whose_printed_line_differs_by_a_trailing_space(demo, monkeypatch):
    from onetrace_console import pages, receipt_page
    from onetrace_console.viewer import report as report_module

    run, report, spaced = _spaced(demo)
    monkeypatch.setattr(pages, "_envelope", lambda run, store, required=False: spaced)
    monkeypatch.setattr(report_module, "parse", lambda envelope: report)
    printed = unescape(re.sub(r"<[^>]+>", "", receipt_page._printed(run, demo.store)))
    assert printed.count(UNLISTED) == 0


def test_the_run_s_quoted_output_withholds_a_path_whose_printed_line_differs_by_a_trailing_space(
    demo, monkeypatch, tmp_path
):
    from onetrace_console.checks import materialise
    from onetrace_console.viewer import model
    from onetrace_console.viewer.record import read_record

    run, report, spaced = _spaced(demo)
    #: The run page quotes the parsed report's own output: there the row's printed line ends in the space, its parsed
    #: line doesn't.
    spaced_report = dataclasses.replace(report, output=spaced["stdout"])
    assert spaced_report.output.count(UNLISTED) == 1
    monkeypatch.setattr(model, "parse", lambda envelope: spaced_report)
    materialise(run, demo.store, tmp_path / "run")
    built = model.build_model(read_record(tmp_path / "run"), spaced, "2026-12-20T00:00:00Z", own_check=True)
    assert built.report_output.count(UNLISTED) == 0
