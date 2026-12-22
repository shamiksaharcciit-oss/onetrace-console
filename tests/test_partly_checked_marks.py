"""A partly checked run's pages say Records agree only as the rung's name, its state Partly checked: read from the
pages' marks, not from their lines.

`tests/test_partly_checked.py` refuses "Records agree" as a whole line of the page's words; words inside a longer line,
or the chip itself, would pass it. Here: no Records agree chip on any page, and every place the rung is drawn (the
head's seals, the timeline, the pills) holds the partly checked state.
"""

from __future__ import annotations

import re

from tests.test_format_08_notice import _pages, _stored, _with_08_members


def test_a_partly_checked_run_draws_no_records_agree_chip_and_each_rung_is_partly_checked(tmp_path, store, examined):
    run = _stored(store, _with_08_members(tmp_path / "run08"))
    pages = _pages(run, store)
    rungs = re.findall(r'data-(?:head-)?rung="records-agree" data-state="([^"]*)"', pages)
    examined(len(rungs), "places the Records agree rung is drawn on a partly checked run")
    assert re.findall(r'data-chip="records-agree"', pages) == []
    assert sorted(set(rungs)) == ["partly-checked"]
    pills = re.findall(
        r'<span class="plain-label">Records agree:</span> <span class="pill[^"]*" data-chip="([^"]*)"', pages
    )
    assert sorted(set(pills)) == ["partly-checked"]
