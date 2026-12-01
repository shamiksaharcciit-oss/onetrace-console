"""The pipeline's Memory tab folds each store and key's reads and writes into an event log under its graph
(`memory_tab`), the phone memory screen: the graph says what they show, and the page is short on a phone.

1. Each key's table sits in a closed `<details>`, its summary "Event log · N reads and writes" and the order they are
   in. On P12: one key, 7 reads and writes.
2. A row with no flag says "None" in its Flags cell, never an empty cell under a "Flags" label.
"""

from __future__ import annotations

import html
import re

import pytest


@pytest.fixture(scope="module")
def page(shared_demo):
    return (shared_demo["folder"] / "store" / "pages" / "pipeline-p12-memory.html").read_text(encoding="utf-8")


def test_each_key_s_reads_and_writes_are_a_closed_event_log(page, examined):
    from onetrace_console import memory_tab
    from onetrace_console.sealed import _element

    starts = [m.start() for m in re.finditer(r'<details class="event-log" data-section="event-log"', page)]
    examined(len(starts), "event logs")
    assert len(starts) == 1
    log = page[starts[0] : _element(page, starts[0], "details")]
    head = re.match(r"<details[^>]*>", log).group(0)
    assert " open" not in head
    summary = re.search(r"<summary>(.*?)</summary>", log, re.S).group(1)
    body = log[log.index("</summary>") :]
    rows = re.findall(r"<tr data-memory-row=", body)
    words = html.unescape(re.sub(r"<[^>]+>", " ", summary))
    assert memory_tab.EVENT_LOG.format(n=len(rows)) in words and memory_tab.EVENT_ORDER in words
    assert len(rows) == 7
    assert 'data-section="memory-key"' in body


def test_a_row_with_no_flag_says_none(page, examined):
    from onetrace_console import memory_tab

    rows = re.findall(r"<tr data-memory-row=.*?</tr>", page, re.S)
    last = [re.findall(r"<td[^>]*>(.*?)</td>", r, re.S)[-1] for r in rows]
    examined(len(last), "rows' flag cells")
    assert all(cell.strip() for cell in last)
    assert memory_tab.NO_FLAG in last
