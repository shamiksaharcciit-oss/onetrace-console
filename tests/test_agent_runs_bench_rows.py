"""The agent-run view's bench rows (16 Dec): the two format 0.8 rows, `step ids are unique` and
`<receipt>: agent_run`, drawn as onetrace-verify 0.12's `--json` gives them, with the row strings and the nested
example of the build lane's collector-bench-rows.md (sha256 0847ee59…64ec), which quotes onetrace 0.12's
docs/format.md. 0.12 has no collector rows, so none is drawn."""

from __future__ import annotations

import re

from onetrace_console import agent_runs


def _receipt(index: int, name: str, parent: str | None, agent_run: dict | None) -> dict:
    r: dict = {"stage": {"index": str(index), "name": name}, "step": {"kind": "other"}}
    if parent:
        r["parent"] = parent
    if agent_run is not None:
        r["agent_run"] = agent_run
    return {"index": str(index), "file": f"receipts/{index:02d}-{name}.json", "receipt": r}


#: docs/format.md's example, as collector-bench-rows.md 2.1 quotes it: the executor plan_executor runs the agent
#: planner, inside whose run the agent researcher runs; written innermost first.
EXAMPLE = [
    _receipt(
        1,
        "researcher.run",
        "planner.run",
        {"step": "researcher.run", "agent": "researcher", "parent": {"agent_run": "planner.run"}},
    ),
    _receipt(
        2,
        "planner.run",
        "plan_executor",
        {"step": "planner.run", "agent": "planner", "parent": {"executor": "plan_executor"}},
    ),
    _receipt(3, "plan_executor", None, None),
]
PASS = [
    {"name": "step ids are unique", "result": "PASS", "detail": "3 steps, each node id once"},
    {
        "name": "receipts/01-researcher.run.json: agent_run",
        "result": "PASS",
        "detail": "agent researcher: step, parent and nesting agree",
    },
    {
        "name": "receipts/02-planner.run.json: agent_run",
        "result": "PASS",
        "detail": "agent planner: step, parent and nesting agree",
    },
]


def test_the_nested_example_draws_researcher_inside_planner_under_its_executor(examined):
    html = agent_runs.run_section(EXAMPLE, PASS)
    examined(2, "agents' runs in docs/format.md's example")
    assert re.findall(r'data-agent-executor="([^"]*)"', html) == ["plan_executor"]
    #: researcher's item opens inside planner's, before planner's closes.
    assert re.findall(r'data-agent-run="([^"]*)"', html) == ["planner.run", "researcher.run"]
    planner = html.index('data-agent-run="planner.run"')
    researcher = html.index('data-agent-run="researcher.run"')
    assert planner < researcher < html.index("</li>", researcher) < html.rindex("</li>")
    assert re.findall(r'data-agent-row="([^"]*)"', html) == ["PASS", "PASS", "PASS"]


def test_the_rows_strings_are_drawn_as_the_verifier_gives_them(examined):
    rows = [
        {
            "name": "step ids are unique",
            "result": "FAIL",
            "detail": "planner.run is held by receipts/02-planner.run.json and receipts/04-planner.run.json",
        },
        {"name": "receipts/01-researcher.run.json: agent_run", "result": "NOT-RUN", "detail": "the id names two steps"},
        {
            "name": "receipts/02-planner.run.json: agent_run",
            "result": "FAIL",
            "detail": "parent executor 'plan_executor' carries an agent_run",
        },
    ]
    html = agent_runs.run_section(EXAMPLE, rows)
    examined(3, "rows of each result")
    assert re.findall(r'data-agent-row="([^"]*)"', html) == ["FAIL", "FAIL", "NOT-RUN"]
    from html import unescape

    text = unescape(re.sub(r"<[^>]+>", " ", html))
    for r in rows:
        assert r["detail"] in text, r["detail"]
