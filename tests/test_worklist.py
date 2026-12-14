"""The Overview's worklist (`worklist`): the runs needing attention in the stated order, under filters that are links to the
page's own anchors, each showing exactly the runs its count says, by the stylesheet alone."""

from __future__ import annotations

import re
from collections import Counter

from onetrace_console import chips, run_href, tones, worklist
from onetrace_console.overview import ATTENTION_KINDS, ATTENTION_WORDS, needs_attention
from tests.test_benchmarks import demo  # noqa: F401 - the fixture

ROW = re.compile(r'<tr data-attention="([^"]+)" data-group="([^"]+)">(.*?)</tr>', re.S)
FILTER = re.compile(r'<a href="#([\w-]+)" data-filter="([\w-]+)">([^<]+) · (\d+)</a>')


def test_each_filter_counts_the_rows_it_shows(demo, examined):  # noqa: F811
    _folder, store, _runs = demo
    page = worklist.section(store)
    rows, filters = ROW.findall(page), FILTER.findall(page)
    examined(len(filters), "filters")
    groups = Counter(g for _k, g, _r in rows)
    assert [k for k, _g, _r in rows] == [k for k, _ in needs_attention(store)]
    for anchor, value, _words, n in filters:
        assert int(n) == (len(rows) if value == worklist.ALL else groups[value]), value
        assert f'id="{anchor}"' in page, anchor
        assert value == worklist.ALL or f"#{anchor}:target~" in worklist.CSS, value
    assert sum(groups.values()) == len(rows) and set(groups) == {v for _a, v, _w, _n in filters} - {worklist.ALL}


def test_every_reason_has_a_filter_and_its_rule(examined):
    examined(len(ATTENTION_KINDS), "reasons")
    for kind in ATTENTION_KINDS:
        assert f"tr:not([data-group={worklist.group(kind)}]){{display:none}}" in worklist.CSS, kind


def test_a_row_says_its_reason_and_opens_where_its_finding_is(demo, examined):  # noqa: F811
    _folder, store, _runs = demo
    rows = ROW.findall(worklist.section(store))
    examined(len(rows), "rows")
    for (kind, _g, row), (_k, run) in zip(rows, needs_attention(store)):
        page = run_href.page(store, run.key)
        said = worklist.INVESTIGATE if page == run_href.INVESTIGATE else worklist.RECORD
        assert row.count(f'href="runs/{run.key}/{page}"') == 2 and f">{said}</a>" in row, run.run_id
        assert chips.said(ATTENTION_WORDS[kind], tone=tones.tone(tones.ATTENTION, kind)) in row, run.run_id


def test_it_carries_no_field_and_no_script(demo, examined):  # noqa: F811
    _folder, store, _runs = demo
    page = worklist.section(store)
    examined(1, "the worklist")
    assert not re.search(r"<(input|select|form|button|script)\b", page)


def test_the_page_opens_with_the_first_ten_and_a_filter_shows_all_of_its_own(examined):
    examined(2, "rules")
    assert worklist.FIRST == 10
    assert f"table.worklist tbody tr:nth-child(n+{worklist.FIRST + 1}){{display:none}}" in worklist.CSS
    assert "tr[data-group=other]:nth-child(n){display:table-row}" in worklist.CSS
