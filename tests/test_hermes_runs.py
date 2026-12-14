"""Hermes Agent runs as onetrace's own Hermes plugin records them (tests/fixtures/hermes; its PROVENANCE.md says how),
read by the console as any run is.

1. Each run is intact by the console's own onetrace-verify.
2. The turn that holds every step kind the plugin writes is stored, and its pages name each of its steps: the model
   call, the approval, the tool call, the child agent and the wait for a person.
"""

from __future__ import annotations

import subprocess
from html import unescape
from pathlib import Path

import pytest

RUNS = Path(__file__).resolve().parent / "fixtures" / "hermes"
NAMES = ("turn-five-kinds", "turn-child", "turn-refused")
FIVE = ("hermes.model_call", "hermes.approval", "hermes.tool_call", "hermes.subagent", "hermes.human_input")


def _stored(store, name: str):
    """The run delivered as the folder console delivers a run folder (`folder_load.delivery`), and checked."""
    from tests.test_checks import _require_installed

    _require_installed()
    from onetrace_console.checks import run_and_record
    from onetrace_console.folder_load import delivery
    from onetrace_console.ingest import accept

    got = accept(delivery(RUNS / name), store)
    assert hasattr(got, "run"), got
    return run_and_record(got.run, store)


@pytest.mark.parametrize("name", NAMES)
def test_each_run_is_intact_by_the_console_s_verifier(name, examined):
    from tests.console_scripts import required_script

    done = subprocess.run([str(required_script("onetrace-verify")), str(RUNS / name)], capture_output=True, text=True)
    said = done.stdout.splitlines() + done.stderr.splitlines()
    examined(1, name)
    assert any(line.startswith("record intact") for line in said), said[-5:]


def test_the_turn_with_every_step_kind_names_each_on_its_pages(store, examined):
    from onetrace_console.pages import render_execution

    run = _stored(store, "turn-five-kinds")
    pages = unescape("\n".join(render_execution(run, store, generated_at="2026-12-10T00:00:00+00:00").pages.values()))
    examined(len(FIVE), "step names")
    assert [s for s in FIVE if s not in pages] == []


# ------------------------------------------------------------------ ids are not settings
#: Hermes' ids and the call count, as onetrace 0.11's plugin writes them on its steps, named one by one.
HERMES_IDS = (
    "hermes.session_id", "hermes.turn_id", "hermes.api_request_id", "hermes.task_id", "hermes.tool_call_id",
    "hermes.request_id", "hermes.parent_session_id", "hermes.parent_turn_id", "hermes.child_session_id",
    "hermes.parent_run", "hermes.parent_subagent_id", "hermes.subagent_id", "hermes.child_subagent_id",
    "hermes.child_runs", "hermes.api_call_count",
)  # fmt: skip


def _steps(name: str):
    import json

    from onetrace_console.config_compare import Step

    folder = RUNS / name
    manifest = json.loads((folder / "MANIFEST.json").read_text(encoding="utf-8"))
    out = []
    for c in manifest["chain"]:
        if c["stage"] == "onetrace.close":
            continue
        out.append(Step(c["stage"], json.loads((folder / c["file"]).read_text(encoding="utf-8")), c["file"], None))
    return out


def test_two_equal_turns_with_other_ids_differ_in_no_setting(examined):
    from onetrace_console.config_compare import declared_settings

    a, b = _steps("pair-1"), _steps("pair-2")
    assert [s.node for s in a] == [s.node for s in b]
    items = [i for x, y in zip(a, b) for i in declared_settings(x, y, None)]
    examined(len(items), "declared settings compared")
    named = {i.name.removeprefix("declared setting ") for i in items}
    assert not named & set(HERMES_IDS), sorted(named & set(HERMES_IDS))
    assert "hermes.tool_name" in named, "a real setting left the comparison too"
    assert [i.name for i in items if i.word == "differs"] == []


def test_the_ids_stay_on_the_step_s_page(store, examined):
    from onetrace_console.pages import render_execution

    run = _stored(store, "pair-1")
    pages = unescape("\n".join(render_execution(run, store, generated_at="2026-12-10T00:00:00+00:00").pages.values()))
    examined(1, "the run's pages")
    assert "hermes.session_id" in pages and "session-pair-1" in pages


def test_sabotage_a_real_setting_named_an_id_is_caught():
    from onetrace_console import config_compare

    named = set(getattr(config_compare, "NOT_SETTINGS", ()))
    assert named == set(HERMES_IDS), sorted(named ^ set(HERMES_IDS))
    assert "hermes.tool_name" not in named and "hermes.transform_tool_result" not in named


def test_a_turn_with_another_child_still_shows_it_step_by_step(store, examined):
    """Two turns that differ only in how many child agents they start: their ids are no settings, so the comparison may
    read "same configuration", but the second child's step is still listed, step by step."""
    from onetrace_console import render
    from onetrace_console.compare import compare

    a, b = _stored(store, "children-1"), _stored(store, "children-2")
    page = unescape(render.render_diff(compare(a, b, store), store, generated_at="2026-12-10T00:00:00+00:00"))
    examined(1, "the comparison's page")
    assert "hermes.subagent#1" in page and "hermes.subagent#2" in page
