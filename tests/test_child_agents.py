"""A child agent's run and its parent's, linked where one process recorded both (`service_link`): the format's
`parent_link_in_process` in the child's first receipt and `calls_in_process` on the parent's step.

The runs in `tests/format_06_child` are hand-built (its PROVENANCE.md): onetrace's Recorder called with the steps its
Hermes plugin writes.

1. The child's page names its parent and the very step that started it; the parent's step names the child.
2. onetrace-verify checks the pair from both sides, once, and its rows are quoted, with its own words on what such a link
   does not show.
3. A run not held says so, and a pair whose records disagree is not drawn as a link.
4. The runs of one turn are found together, as a tree from the parent.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from onetrace_console import held
from tests.test_format_05_agents_runs import _verify
from tests.test_service_link import _drawn, _section, _store
from tests.test_step_kinds import _text

#: Held in this build, switched off and unreachable (`held.CHILD_LINKS`): these tests read a child run's link to its parent, which is not read. tests/test_held_features.py holds that.
pytestmark = pytest.mark.skipif(not held.CHILD_LINKS, reason="held in this build: held.CHILD_LINKS is off")

HERE = Path(__file__).resolve().parent / "format_06_child"
#: In the order they were called, as the tree draws them.
RUNS = ("child-parent", "child-research", "child-pricing")


@pytest.fixture(scope="module", autouse=True)
def _installed():
    from tests.test_checks import _require_installed

    _require_installed()


@pytest.fixture
def held(tmp_path):
    from onetrace_console.service_link import keep_linked_checks

    store, keys = _store(tmp_path, {n: HERE / n for n in RUNS})
    keep_linked_checks(store)
    return store, keys


def test_the_runs_are_the_hand_built_ones_and_each_verifies(examined):
    made = json.loads((HERE / "MADE.json").read_text(encoding="utf-8"))
    examined(len(RUNS), "hand-built runs")
    assert made["runs"] == sorted(RUNS) and made["versions"]["onetrace"] == "0.11.0"
    assert "Hand-built fixtures" in (HERE / "PROVENANCE.md").read_text(encoding="utf-8")
    assert all(_verify(HERE / n) == (0, "PASS", []) for n in RUNS)


def test_a_child_s_page_names_its_parent_and_the_step_that_started_it(held, examined):
    store, keys = held
    examined(2, "children")
    for child, step, index in (
        ("child-research", "hermes.subagent#1", "2"),
        ("child-pricing", "hermes.subagent#2", "3"),
    ):
        section = _section(_drawn(store, keys[child])["case.html"], "started-by")
        assert f'data-link-run="{keys["child-parent"]}"' in section, (child, section[:300])
        assert f'data-link-step="{step}"' in section, (child, section[:600])
        assert re.search(rf'runs/{keys["child-parent"]}/[^"]*\b0?{index}\b[^"]*\.html', section), section[:900]
        assert "[PASS" in section and f"names child-parent at {step}, in process" in _text(section)


def test_the_parent_s_step_names_the_child_it_started(held, examined):
    store, keys = held
    pages = _drawn(store, keys["child-parent"])
    found = [s for p in pages.values() if (s := _section(p, "child-runs"))]
    examined(len(found), "steps that started a child")
    assert any(f'data-link-run="{keys["child-research"]}"' in s for s in found)
    assert any(f'data-link-run="{keys["child-pricing"]}"' in s for s in found)
    for s in found:
        assert "head read in process" in _text(s) and "other services" not in _text(s)


def test_it_says_what_such_a_link_does_not_show_in_the_verifier_s_words(held, examined):
    from onetrace_verify.inprocess_link import NON_CLAIMS

    from onetrace_console import service_link

    store, keys = held
    section = _text(_section(_drawn(store, keys["child-research"])["case.html"], "started-by"))
    examined(len(NON_CLAIMS), "sentences on what it does not show")
    assert service_link.IN_PROCESS_NON_CLAIMS == NON_CLAIMS
    for words in NON_CLAIMS:
        assert words[1:] in section, words
    assert "cross-service" not in section


def test_a_parent_not_held_is_said_and_not_linked(tmp_path, examined):
    from onetrace_console.service_link import NOT_HELD

    store, keys = _store(tmp_path, {"child-research": HERE / "child-research"})
    section = _section(_drawn(store, keys["child-research"])["case.html"], "started-by")
    examined(1, "child whose parent is not held")
    assert "child-parent" in section and NOT_HELD in section and "data-link-run" not in section


def test_a_pair_that_does_not_match_is_not_drawn_as_a_link(tmp_path, examined):
    """The child beside another run with its parent's id, which holds no call to it."""
    from onetrace_console.service_link import WITHHELD_PAIR, keep_linked_checks
    from tests.child_twin import parent_without_calls

    twin = parent_without_calls(HERE / "child-parent", tmp_path / "twin")
    store, keys = _store(tmp_path, {"child-research": HERE / "child-research", "child-parent": twin})
    examined(keep_linked_checks(store), "pairs checked")
    section = _section(_drawn(store, keys["child-research"])["case.html"], "started-by")
    assert WITHHELD_PAIR in section and "data-link-run" not in section and "[FAIL" in section


def test_the_runs_of_one_turn_are_one_tree_from_the_parent(held, examined):
    from onetrace_console import run_index, service_link

    store, keys = held
    index = run_index.build(store)
    examined(len(index["runs"]), "runs in the index")
    assert {r["origin"] for r in index["runs"]} == {"child-parent"}
    page = service_link.origin_pages(index, "2026-12-08T00:00:00+00:00", store=store)["origin-child-parent.html"]
    tree = re.search(r'<section data-section="call-tree".*?<!--call-tree-->', page, re.S).group(0)
    assert [k for k in re.findall(r'data-node="([^"]+)"', tree)] == [keys[n] for n in RUNS]
    assert "data-gap" not in tree and 'data-section="unreached"' not in tree
    assert service_link.TURN_TREE in tree and "another service" not in tree
    said = _text(page.split('data-section="origin-non-claims"', 1)[1].split("</p>", 1)[0])
    assert "in-process link" in said and "cross-service" not in said


def test_started_by_is_labelled_as_at_sealing_as_called_by_is(examined):
    """Both name runs this store may come to hold later, so a sealed page says each is as at its sealing."""
    from onetrace_console import sealed

    tables = [v for v in vars(sealed).values() if isinstance(v, (tuple, frozenset, set, dict)) and "called-by" in v]
    examined(len(tables), "tables of sections that change with the store")
    assert tables and all("started-by" in t for t in tables)
