"""A run's memory page draws each listed run's flags as the step panel draws them (`memory_graph`, `step_panel`): a
short chip in its tone, the flag's whole words kept as the chip's title, never run-on text.

On pzz-66's memory page, upstream: pzz-65's write carries "written by a run that didn't hold up" (a red chip) and
"memory written after untrusted input" (an amber one).
"""

from __future__ import annotations

import html
import re

import pytest


@pytest.fixture(scope="module")
def page(shared_demo):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    run = next(r for r in store.runs() if r.run_id == "pzz-66-invoice-agent-good")
    return (folder / "store" / "pages" / "runs" / run.key / "memory.html").read_text(encoding="utf-8")


def test_each_flag_is_a_chip_with_its_whole_words_as_its_title(page, examined):
    from onetrace_console import memory_lineage as ml
    from onetrace_console import step_panel as sp

    section = re.search(r'<section data-section="memory-graph".*?</section>', page, re.S).group(0)
    assert "<span data-flag>" not in section
    chips = re.findall(r'<span class="pill ([a-z]+)" data-flag="flag" title="([^"]*)"[^>]*>([^<]*)</span>', section)
    examined(len(chips), "flag chips")
    by = {html.unescape(t): (tone, html.unescape(w)) for tone, t, w in chips}
    assert by[ml.WRITTEN_BY_UNHELD] == ("bad", sp.FLAG_CHIPS[ml.WRITTEN_BY_UNHELD])
    assert by[ml.AFTER_UNTRUSTED] == ("cc", sp.FLAG_CHIPS[ml.AFTER_UNTRUSTED])
