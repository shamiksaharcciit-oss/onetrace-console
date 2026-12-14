"""Graph comparisons show their whole frontier. A graph `diff` names where the runs first differ as a frontier: the
nodes that differ with nothing upstream of them differing, in no order in time. The finding card, the trail's step 1
and the comparison page read the frontier first. One node: it is named. Several: every one is listed, in onetrace's
order, as "first differs in the record at these N steps, in no order in time", never one alone. A linear comparison is
unchanged.

The shapes are onetrace 0.10's: a linear `first_difference` is `{index, stage}`; a graph's is `{stage}`, beside the
frontier, with `instance` only where the node has one (onetrace 0.10's `report._first_node`). They are read with
0.9.1's too, where the frontier is present and `first_difference` is null, as the demo's P15 pair is. On real SDK
comparisons of the exam's dag-r37 runs.
"""

from __future__ import annotations

import json

import pytest

from onetrace_console import finding_card, render, trail
from onetrace_console.compare import DIFF, compare
from onetrace_console.pages import _strict_diff_report
from tests.test_checks import FIXED_RAN_AT
from tests.test_run_page_marks import runs  # noqa: F401  P, Q and R, delivered and checked

SEVERAL = "First differs in the record at these {n} steps, in no order in time: "


@pytest.fixture
def pair(runs):  # noqa: F811
    found, store = runs
    c = compare(found["P"], found["R"], store, ran_at=FIXED_RAN_AT)
    report = _strict_diff_report(c, store)
    assert report.envelope == "diverged" and list(report.first_difference_frontier) == ["zeta", "alpha"]
    return found, store, c


def _listed(names) -> str:
    return ", ".join(f"`{n}`" for n in names) + "."


def test_the_comparison_page_lists_every_frontier_node_in_onetrace_s_order(pair, examined):
    _found, store, c = pair
    headline = render.short_headline(c, store)
    examined(1, "a diverged graph comparison with two frontier nodes")
    assert headline == SEVERAL.format(n=2) + _listed(["zeta", "alpha"])


def test_the_finding_card_names_the_frontier_never_no_recorded_change(pair, examined):
    _found, store, c = pair
    card = finding_card.render(c, store, on_page=True, up="../")
    examined(1, "the card")
    assert finding_card.NO_RECORDED_CHANGE not in card
    first = card[card.index('data-finding="first"') :]
    first = first[: first.index("</p>")]
    assert "First differs in the record at these 2 steps, in no order in time" in first
    assert first.index("<code>zeta</code>") < first.index("<code>alpha</code>")


def test_the_headline_the_trail_leads_to_reads_the_frontier_first(pair, examined):
    found, store, c = pair
    line = trail.step_1(found["R"], store)
    said = render.short_headline(c, store)
    examined(2, "R's trail, and its comparison's headline")
    assert line == f'<a href="compared.html#comparisons">{trail.ONE}</a>'
    assert "these 2 steps, in no order in time" in said and said.index("zeta") < said.index("alpha")


def _read(report_data: dict, tmp_path):
    from onetrace_console.viewer.verbs import read_report

    path = tmp_path / "diff.json"
    path.write_bytes(json.dumps(report_data).encode("utf-8"))
    return read_report(path, two_run_dag=True)


def _as(report_data: dict, c, store, monkeypatch, tmp_path):
    """The pair's page and card read from `report_data` in place of its stored report, through the strict reader."""
    real = render.read_diff

    def read_diff(comparison, s):
        got = real(comparison, s)
        if got is None or comparison.key != c.key:
            return got
        return _read(report_data, tmp_path), got[1]

    monkeypatch.setattr(render, "read_diff", read_diff)


def _stored(c, store) -> dict:
    run = c.verb(DIFF)
    return json.loads(store.get(dict(run.reports)["diff.json"]).decode("utf-8"))


@pytest.mark.parametrize(
    "first",
    [
        None,  #: 0.9.1: the frontier, and no first difference.
        {"stage": "zeta", "instance": "0"},  #: 0.10: the first frontier node, beside it, where it has an instance.
        {"stage": "zeta"},  #: 0.10: the same, where it has none: no `instance` at all.
    ],
)
def test_onetrace_0_9_1_and_0_10_graph_shapes_read_the_frontier_first(pair, monkeypatch, tmp_path, first, examined):
    _found, store, c = pair
    data = _stored(c, store)
    assert "first_difference_frontier" in data
    data["first_difference"] = first
    _as(data, c, store, monkeypatch, tmp_path)
    examined(1, f"first_difference {first!r}")
    assert render.short_headline(c, store) == SEVERAL.format(n=2) + _listed(["zeta", "alpha"])
    assert "these 2 steps" in finding_card.render(c, store, on_page=True, up="../")


@pytest.mark.parametrize("instance", [None, 0, ""])
def test_a_0_10_graph_first_difference_whose_instance_is_not_a_name_is_refused(pair, tmp_path, instance, examined):
    """0.10 writes `instance` only where the node has one, as a name; one written as null, a number or nothing is not
    0.10's shape, and is refused."""
    from onetrace_console.viewer.verbs import VerbReportUnreadable

    _found, store, c = pair
    data = _stored(c, store)
    data["first_difference"] = {"stage": "zeta", "instance": instance}
    examined(1, f"a graph first_difference with instance {instance!r}")
    with pytest.raises(VerbReportUnreadable, match="first_difference"):
        _read(data, tmp_path)
