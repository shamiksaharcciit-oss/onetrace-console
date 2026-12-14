"""A comparison compares the two runs' step lists first (tests/fixtures/step_lists; its PROVENANCE.md says how each run
was recorded).

A step in one run only is a difference: the page names it ("<step>: only in run B") and its headline says "Different
steps: N only in run A, M only in run B" before any comparison of outputs. "No difference … the same at every step"
is said only where both runs have exactly the same steps and the same outputs at each. Four pairs: Hermes turns with
one child agent and with two, each way round; Agent Framework's workflow with one tool call and with two; and
LangGraph's graph with and without its `remember` node.
"""

from __future__ import annotations

import os
import re
import subprocess
from html import unescape
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
REPO = TESTS.parent
AF_PYTHON = os.environ.get("ONETRACE_DEMO_AGENT_FRAMEWORK_PYTHON")
LG_PYTHON = os.environ.get("ONETRACE_DEMO_LANGGRAPH_PYTHON")
HERE = TESTS / "fixtures" / "step_lists"
AF_GOOD = TESTS / "fixtures" / "agent_framework" / "afwf-good"
LG_GOOD = TESTS.parent / "src" / "onetrace_console" / "demo_store" / "recorded" / "p15" / "pzz-73-langgraph-claim-good"


def _stored(store, folder: Path):
    from tests.test_checks import _require_installed

    _require_installed()
    from onetrace_console.checks import run_and_record
    from onetrace_console.folder_load import delivery
    from onetrace_console.ingest import accept

    got = accept(delivery(folder), store)
    assert hasattr(got, "run"), got
    return run_and_record(got.run, store)


def _recorded(python: str | None, example: str, variant: str, run_id: str, into: Path) -> Path:
    """The example's variant, recorded now under onetrace-auto in the environment named for it."""
    if not python:
        pytest.skip(f"no environment named for {example}")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ONETRACE_", "OPENAI_"))}
    env.update(
        {"ONETRACE_RUNS": str(into), "ONETRACE_RUN_ID": run_id, "ONETRACE_AUTO_KEEP": "outputs", "ONETRACE_QUIET": "1"}
    )
    app = REPO / "examples" / example / "app.py"
    done = subprocess.run(
        [python, "-I", str(app), variant], cwd=app.parent, env=env, capture_output=True, text=True, timeout=600
    )
    assert done.returncode == 0, done.stderr[-1500:]
    return into / run_id


def _page(store, a: Path, b: Path) -> str:
    from onetrace_console import render
    from onetrace_console.compare import compare

    run_a, run_b = _stored(store, a), _stored(store, b)
    html = render.render_diff(compare(run_a, run_b, store), store, generated_at="2026-12-10T00:00:00+00:00")
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", unescape(html)))


PAIRS = [
    pytest.param(HERE / "hermes-children-1", HERE / "hermes-children-2", 0, 1, "hermes.subagent#2", "B", id="hermes-b"),
    pytest.param(HERE / "hermes-children-2", HERE / "hermes-children-1", 1, 0, "hermes.subagent#2", "A", id="hermes-a"),
]


@pytest.mark.parametrize(
    ("python_var", "example", "variant", "run_id", "a", "step"),
    [
        pytest.param("AF", "agent-framework-demo", "no-surcharge", "afwf-no-surcharge", AF_GOOD, "agent_framework.tool", id="agent-framework"),
        pytest.param("LG", "langgraph-demo", "no-memory-write", "pzz-langgraph-claim-no-memory-write", LG_GOOD, "langgraph.node", id="langgraph"),
    ],
)  # fmt: skip
def test_a_demo_environment_s_run_with_one_step_fewer_is_named(
    store, tmp_path, examined, python_var, example, variant, run_id, a, step
):
    """Each demo environment's example, recorded now with one step fewer than its kept run: that step is named as in
    run A only."""
    python = AF_PYTHON if python_var == "AF" else LG_PYTHON
    b = _recorded(python, example, variant, run_id, tmp_path / "runs")
    page = _page(store, a, b)
    examined(1, "the comparison's page")
    assert "Different steps: 1 only in run A, 0 only in run B" in page
    assert re.search(re.escape(step) + r"\S*: only in run A", page), page[:600]
    assert "No difference" not in page and "same at every step" not in page


@pytest.mark.parametrize(("a", "b", "only_a", "only_b", "step", "side"), PAIRS)
def test_a_step_in_one_run_only_is_named_and_the_headline_says_so(store, examined, a, b, only_a, only_b, step, side):
    page = _page(store, a, b)
    examined(1, "the comparison's page")
    assert f"Different steps: {only_a} only in run A, {only_b} only in run B" in page
    assert re.search(re.escape(step) + r"\S*: only in run " + side, page), page[:600]
    assert "No difference" not in page and "same at every step" not in page


def test_an_extra_trailing_step_onetrace_calls_identical_reads_as_different(store, examined):
    """onetrace 0.11's diff pairs steps by declared position, and calls a pair identical where run B has an extra
    step at the end: the console compares the step lists itself, so the page says the step lists differ."""
    page = _page(store, HERE / "hermes-children-1", HERE / "hermes-children-2")
    examined(1, "the comparison's page")
    assert "Different steps: 0 only in run A, 1 only in run B" in page
    assert "No difference" not in page and "identical" not in page.split("Different steps", 1)[1][:200]


def test_steps_that_could_not_be_checked_are_never_the_same(store, examined):
    """The same steps, each one onetrace could not check: the page doesn't say "No difference"."""
    page = _page(store, HERE / "hermes-pair-1", HERE / "hermes-pair-2")
    examined(1, "the comparison's page")
    assert "No difference" not in page and "same at every step" not in page
    assert "Different steps" not in page


@pytest.mark.parametrize(("verdicts", "said"), [
    (["same", "COULD NOT CHECK"], "1 of 2 steps couldn't be compared"),
    (["same", "same"], "The runs are the same at every step"),
])  # fmt: skip
def test_no_difference_only_where_every_step_matched(verdicts, said):
    """The first card: where no step differs but one could not be compared, it says how many, never "No difference";
    "No difference" only where every step matched."""
    from onetrace_console import compare_view
    from onetrace_console.compare_view import Facts, Step

    f = Facts(steps=[Step(str(i), f"s{i}", v, "", None, None) for i, v in enumerate(verdicts)])
    card = unescape(compare_view.first_card(f, None, None, text_tab=False))
    assert said in card
    assert ("No difference" in card) == (verdicts == ["same", "same"])
