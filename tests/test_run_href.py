"""A run's link leads to its Investigate page where it is the candidate of a stored comparison, and to its record page
otherwise (`run_href`): on the Overview, the lists, the pipeline's page, the Runs page and Jump to alike. Both addresses
answer for every run, and no sealed page's links follow what is stored after it."""

from __future__ import annotations

import re

import pytest

from onetrace_console import run_href
from tests.test_benchmarks import demo  # noqa: F401 - the fixture

LINK = re.compile(r'href="(?:\.\./)*runs/([0-9a-f]{64})/(case|compared)\.html"')


def _pages(folder):
    return folder / "store" / "pages"


@pytest.mark.parametrize(
    "name", ["home.html", "executions-all.html", "executions-needs-attention.html", "pipeline-p1.html"]
)
def test_each_list_opens_each_run_where_its_finding_is(demo, name, examined):  # noqa: F811
    folder, store, _runs = demo
    candidates = {c.run_b for c in store.comparisons()}
    got = LINK.findall((_pages(folder) / name).read_text(encoding="utf-8"))
    examined(len(got), f"run links on {name}")
    assert got and {page for key, page in got if key in candidates} <= {"compared"}
    assert {page for key, page in got if key not in candidates} <= {"case"}


def test_a_run_that_is_only_a_baseline_opens_its_record(demo, examined):  # noqa: F811
    _folder, store, _runs = demo
    made = store.comparisons()
    only = {c.run_a for c in made} - {c.run_b for c in made}
    examined(len(only), "baselines")
    assert only and {run_href.page(store, key) for key in only} == {run_href.RECORD}


def test_the_index_and_the_store_agree(demo, examined):  # noqa: F811
    _folder, store, _runs = demo
    opens = run_href.indexed({"comparisons": [{"a": c.run_a, "b": c.run_b, "key": c.key} for c in store.comparisons()]})
    examined(len(store.runs()), "runs")
    assert all(opens.get(r.key, run_href.RECORD) == run_href.page(store, r.key) for r in store.runs())
    assert run_href.indexed(None) == {}


def test_both_addresses_are_there_for_every_run(demo, examined):  # noqa: F811
    folder, store, _runs = demo
    examined(len(store.runs()), "runs")
    for r in store.runs():
        at = _pages(folder) / "runs" / r.key
        assert (at / run_href.RECORD).is_file() and (at / run_href.INVESTIGATE).is_file(), r.run_id
