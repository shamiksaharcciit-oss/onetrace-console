"""The record's chip beside a run's title, as the run screens draw it: the record's own consistency, "Records agree"
or "Contradicts its record", in its tone, read from the same function as the top bar's record pill
(`record_pills.record_chip`), so the two can't disagree. It is not onetrace's verdict on the run.

1. A run whose records agree (pzz-66) and a run that contradicts its record (p7-41): on its case and its Proof, the
   pages that draw the run's head (screens 29 to 31), the chip beside the title says what the top bar's pill says, in
   the same tone.
"""

from __future__ import annotations

import html
import re

import pytest

RUNS = ("pzz-66-invoice-agent-good", "p7-41-cold-chain-decision-tampered")


def _words(part: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", part)).split())


def _title_chip(page: str) -> tuple[str, str]:
    """The record chip in the run head's title line: (its tone class, its words)."""
    head = re.search(r'<section data-section="run-head">.*?</section>', page, re.S)
    assert head, "no run head"
    m = re.search(
        r'<div class="title">.*?<span class="pill ([a-z-]+)" data-title-chip="record"[^>]*>(.*?)</span>',
        head.group(0),
        re.S,
    )
    assert m, "no record chip beside the title"
    return m.group(1), _words(m.group(2))


@pytest.mark.parametrize("run_id", RUNS)
def test_the_chip_beside_the_title_says_what_the_top_bar_s_pill_says(shared_demo, run_id, examined):
    from onetrace_console import record_pills, records
    from onetrace_console.store import Store

    store = Store(shared_demo["folder"] / "store" / "store")
    run = next(r for r in store.runs() if r.run_id == run_id)
    pill = re.search(
        r'<span class="pill ([a-z-]+)" data-pill="record"[^>]*>(.*?)</span>', record_pills.html(run, store)
    )
    want = (pill.group(1), _words(pill.group(2)))
    assert want[1] == records.CHIP_WORD[records.state(run, store)]
    pages = shared_demo["folder"] / "store" / "pages" / "runs" / run.key
    drawn = {rel: _title_chip((pages / rel).read_text(encoding="utf-8")) for rel in ("case.html", "proof.html")}
    examined(len(drawn), "run pages")
    assert drawn == {rel: want for rel in drawn}, (want, drawn)
    if run_id == RUNS[1]:
        assert want[1] == records.CHIP_WORD[records.NO]
    else:
        assert want[1] == records.LABEL[records.YES]
