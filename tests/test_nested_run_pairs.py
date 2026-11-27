"""A step's nested-run inputs, paired by their place in the step (`nesting_view.pairs_at`), and the descent shown in
place of "Not shown for graph-shaped runs: where the change started" (P10's pair, pz-51 against pz-53).

A nested run's input is named after the child run (`run:pz-52-…`), so the same call in two runs read as one input
removed and another added. Where both runs' step has a nested-run input at the same place, the two are one row: the
step's nested run, its head changed, with a link to compare the two child runs; the SDK's own two lines stay, folded
under it. An input on one side alone is still read as added or removed. Where the comparison descended into the
nested run, the page shows that descent and no longer lists "where the change started" as not shown.
"""

from __future__ import annotations

import html
import re
from types import SimpleNamespace

import pytest

from tests.test_compare_view import _demo_page

A, B = "pz-51-agent-baseline", "pz-53-agent-amount-changed"


def _text(markup: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", markup))).strip()


@pytest.fixture(scope="module")
def page(shared_demo):
    return _demo_page(shared_demo, A, B)


def test_the_two_nested_run_inputs_are_one_row_with_a_link_to_compare_the_child_runs(page, shared_demo, examined):
    rows = re.findall(r"<p data-input data-nested-pair>(.*?)</p>", page, re.S)
    examined(len(rows), "nested-run rows")
    assert rows and all("its head changed" in _text(r) for r in rows), rows
    link = re.search(r'<a href="([^"]+)" data-nested-compare>', rows[0])
    assert link, rows[0]
    pages = shared_demo["folder"] / "store" / "pages"
    assert (pages / "diff" / link.group(1)).resolve().is_file(), link.group(1)
    #: The SDK's lines are kept, folded under the row, and nowhere else read as one removed and one added.
    outside = re.sub(r"<details data-nested-lines>.*?</details>", "", page, flags=re.S)
    assert not re.search(r"<p data-input>input run:pz-52-agent-baseline-subagent [^<]*removed", outside)
    assert not re.search(r"<p data-input>input run:pz-54-agent-amount-changed-subagent [^<]*added", outside)
    assert re.search(r"<details data-nested-lines>.*?input run:pz-52-agent-baseline-subagent", page, re.S)


def test_the_descent_is_shown_in_place_of_where_the_change_started_as_not_shown(page):
    assert 'data-section="descent"' in page
    assert "into run pz-52-agent-baseline-subagent at settle" in _text(page)
    closed = re.findall(r'<details data-section="not-shown"[^>]*><summary>([^<]*)</summary>', page)
    assert all("where the change started" not in c for c in closed), closed
    assert 'data-section="not-shown-localize"' not in page


def _receipt(*runs: str) -> dict:
    return {"inputs": [{"name": f"run:{r}", "digest": f"sha256:{r}"} for r in runs] + [{"name": "q", "digest": "d"}]}


def test_pairs_are_by_place_and_an_input_on_one_side_alone_is_not_paired():
    from onetrace_console.nesting_view import pair_nested

    assert pair_nested(_receipt("c1", "c2"), _receipt("d1")) == [("c1", "sha256:c1", "d1", "sha256:d1")]
    assert pair_nested(_receipt("c1"), _receipt("d1", "d2")) == [("c1", "sha256:c1", "d1", "sha256:d1")]
    assert pair_nested(_receipt(), _receipt("d1")) == []
    assert pair_nested(SimpleNamespace() and {}, _receipt("d1")) == []
