"""A pipeline's runs as the Pipeline screen draws them: a table, oldest first, each run's verdict a chip (`pipeline_pages`).

1. The columns: "#", "Run, oldest first", "Verdict", and its comparison in one line, "Against its baseline".
2. Each run's verdict is its "Records agree" as its own page reads it (`records.said`), as a chip in its rung's tone
   (`tones.RUNG`): on P12, pzz-65 "Contradicts its record" red, the others green.
3. Where a run stopped at a step by its own rule, its chip says at which step ("· stopped at <step>"); no other chip
   says "stopped".
4. The state marks the Overview and the pipelines' cards draw keep their own look: the comparison page's text labels
   (`span.mark`) no longer reach them.
"""

from __future__ import annotations

import html
import re

import pytest


@pytest.fixture(scope="module")
def demo(shared_demo):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    return folder / "store" / "pages", Store(folder / "store" / "store")


def _rows(page: str) -> list[tuple[str, str, str, str]]:
    """(run key, chip tone, the chip's words and what stands beside it, run id) for each row of the runs table."""
    out = []
    for key, body in re.findall(r'<tr data-run="([0-9a-f]{64})" data-state="[\w-]+">(.*?)</tr>', page, re.S):
        chip = re.search(
            r'<span class="pill ([a-z]+)" data-verdict="[\w-]+"[^>]*>([^<]*)</span>(?: <span class="beside">([^<]*)</span>)?',
            body,
        )
        rid = re.search(r'data-words="record">([^<]+)</span>', body)
        assert chip and rid, body[:300]
        words = " ".join(html.unescape(f"{chip.group(2)} {chip.group(3) or ''}").split())
        out.append((key, chip.group(1), words, html.unescape(rid.group(1))))
    return out


def _read(state: str, said: str) -> str:
    """The record's reading as the row says it: the chip table's word for the state, then the rest of the words."""
    from onetrace_console import records

    return " ".join((records.CHIP_WORD[state] + said[len(records.LABEL[state]) :]).split())


def test_p12_s_runs_a_table_with_a_verdict_chip_each(demo, examined):
    from onetrace_console import pipeline_pages as pp

    pages, _store = demo
    page = (pages / "pipeline-p12.html").read_text(encoding="utf-8")
    table = re.search(r'<table class="board runs-list" data-section="runs">.*?</table>', page, re.S)
    assert table
    heads = [html.unescape(re.sub(r"<[^>]+>", "", h)) for h in re.findall(r"<th[^>]*>(.*?)</th>", table.group(0), re.S)]
    assert heads == list(pp.RUN_COLUMNS)
    rows = _rows(page)
    examined(len(rows), "P12's rows")
    by = {rid[:6]: (tone, words) for _k, tone, words, rid in rows}
    assert by["pzz-65"] == ("bad", "Contradicts its record"), by
    assert {by[k][0] for k in ("pzz-66", "pzz-67", "pzz-68")} == {"ok"}, by


def test_every_chip_is_its_run_s_own_reading_in_its_tone(demo, examined):
    from onetrace_console import records, tones
    from onetrace_console.overview import declined, pipelines

    pages, store = demo
    runs = {r.key: r for r in store.runs()}
    seen = stopped = 0
    for p in pipelines(store):
        for key, tone, words, _rid in _rows((pages / f"pipeline-{p.label.lower()}.html").read_text(encoding="utf-8")):
            run = runs[key]
            assert tone == tones.tone(tones.RUNG, records.state(run, store)), (p.label, key[:8])
            stop = declined(run)
            state, said = records.state(run, store), records.said(run, store)
            if stop is None:
                assert words == _read(state, said) and "stopped" not in words, (p.label, words)
            else:
                assert words == _read(state, f"{said} · stopped at {stop['stage']}"), words
                stopped += 1
            seen += 1
    examined(seen, "rows")
    assert stopped >= 1, "no run stopped at a step on the demo"


def test_the_comparison_labels_no_longer_reach_the_state_marks(examined):
    from onetrace_console.frame import stylesheet

    sheet = stylesheet().decode("utf-8")
    examined(1, "stylesheet")
    assert ".cp .mark{" not in sheet and ".cp span.mark{display:inline-block" in sheet
    assert ".cp svg.mark[data-tone=ok]{color:var(--ok-ink)}" in sheet
