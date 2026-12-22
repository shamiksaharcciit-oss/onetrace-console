"""The run page's agents' runs (format 0.8, onetrace 0.12): each step whose receipt carries `agent_run`, under the
executor or agent run its record names, with the verifier's `<receipt>: agent_run` row beside it and its `step ids
are unique` row above. The fixture is one Agent Framework run recorded with onetrace's 0.12 release candidate, and
that verifier's rows (tests/fixtures/agent_run_08/PROVENANCE.md)."""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "agent_run_08"
RUN = FIXTURE / "run"


def _view():
    import importlib
    import importlib.util

    assert importlib.util.find_spec("onetrace_console.agent_runs") is not None, "the console draws no agents' runs"
    return importlib.import_module("onetrace_console.agent_runs")


def _steps() -> list[dict]:
    manifest = json.loads((RUN / "MANIFEST.json").read_text(encoding="utf-8"))
    return [
        {
            "index": str(e.get("index", "")),
            "file": e["file"],
            "receipt": json.loads((RUN / e["file"]).read_text("utf-8")),
        }
        for e in manifest["chain"]
    ]


def _rows() -> list[dict]:
    return json.loads((FIXTURE / "rows-0.12.json").read_text(encoding="utf-8"))["rows"]


def _text(html: str) -> list[str]:
    from html import unescape

    return [unescape(t.strip()) for t in re.sub(r"<[^>]+>", "\n", html).split("\n") if t.strip()]


def test_each_agent_s_run_is_drawn_under_its_executor_with_its_row(examined):
    agent_runs = _view()

    html = agent_runs.run_section(_steps(), _rows())
    examined(2, "agent runs in the recorded run")
    assert re.findall(r'data-agent-executor="([^"]*)"', html) == [
        "agent_framework.executor#quoter.1",
        "agent_framework.executor#checker.2",
    ]
    assert re.findall(r'data-agent-run="([^"]*)"', html) == [
        "agent_framework.agent#quoter.1",
        "agent_framework.agent#checker.2",
    ]
    assert re.findall(r'data-agent-row="([^"]*)"', html) == ["PASS", "PASS", "PASS"]
    assert _text(html) == [
        agent_runs.HEADING,
        agent_runs.LEAD,
        "step ids are unique:",
        "Pass",
        "—",
        "10 steps, each node id once",
        "Under executor",
        "agent_framework.executor#quoter.1",
        "quoter",
        "agent_framework.agent#quoter.1",
        "Pass",
        "—",
        "agent quoter: step, parent and nesting agree",
        "Under executor",
        "agent_framework.executor#checker.2",
        "checker",
        "agent_framework.agent#checker.2",
        "Pass",
        "—",
        "agent checker: step, parent and nesting agree",
    ]


def test_a_verifier_with_no_agent_run_row_leaves_each_with_none_said(examined):
    agent_runs = _view()

    html = agent_runs.run_section(_steps(), [])
    examined(2, "agent runs checked by a verifier before 0.12")
    assert re.findall(r'data-agent-row="([^"]*)"', html) == ["none", "none"]
    assert "\n".join(_text(html)).count(agent_runs.NO_ROW) == 2 and "data-agent-unique" not in html


def test_a_failing_row_is_drawn_with_its_words(examined):
    agent_runs = _view()

    rows = copy.deepcopy(_rows())
    for r in rows:
        if r["name"] == "receipts/08-agent-framework-agent_checker-2.json: agent_run":
            r["result"], r["detail"] = "FAIL", "parent executor 'x' names no step of this run"
    html = agent_runs.run_section(_steps(), rows)
    examined(1, "a failing agent_run row")
    assert re.findall(r'data-agent-row="([^"]*)"', html) == ["PASS", "PASS", "FAIL"]
    assert "parent executor 'x' names no step of this run" in _text(html)


def test_a_run_with_no_agent_run_draws_nothing_and_a_member_out_of_form_is_drawn_apart(examined):
    agent_runs = _view()

    plain = [s for s in _steps() if "agent_run" not in s["receipt"]]
    odd = copy.deepcopy(_steps())
    odd[4]["receipt"]["agent_run"]["parent"] = {}
    html = agent_runs.run_section(odd, [])
    examined(2, "a run with none, and a member out of form")
    assert agent_runs.run_section(plain, _rows()) == ""
    assert re.findall(r'data-agent-executor="([^"]*)"', html) == ["agent_framework.executor#checker.2", ""]
    assert agent_runs.NO_PARENT in html


def test_the_run_page_s_sections_hold_the_tree(tmp_path, store, examined):
    from onetrace_console import run_panels
    from tests.test_format_08_notice import _stored

    _view()

    run = _stored(store, RUN)
    html = run_panels.sections(run, store)
    examined(1, "the recorded run, stored and drawn")
    assert html.count('data-section="agent-runs"') == 1
    assert re.findall(r'data-agent-run="([^"]*)"', html) == [
        "agent_framework.agent#quoter.1",
        "agent_framework.agent#checker.2",
    ]
