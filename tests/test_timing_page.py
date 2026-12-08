"""A run's tracing and timing page (`timing_page`, `runs/<key>/timing.html`), and the comparison's duration rule stated
where a comparison uses it.

1. Each step on one time line from the run's first recorded start, in the chain's order (the close receipt is not a
   step): its offset and how long it took, in ms, from the receipt's own `time` and nothing else; each a link to its
   step page; a step with no readable times, or one that ends before it starts, says so and draws no bar. The line's
   two ends are named.
2. Under each step, the app's spans exactly as its step page shows them (`span_tree.step_section`): on the demo's
   traced runs, the same block on both pages.
3. The comparison's duration rule (`span_tree.TIMES`) is stated in words on every comparison page that compares the
   app's spans, never only applied.
4. A page of the run's own, unsealed, linked from its receipt page, routed for a signed-in viewer scoped by run, and
   drawn for every run with a receipt page; no sealed page links it.
5. In a browser (ONETRACE_BROWSER_PYTHON; skipped elsewhere), at 390-1280 px in both themes, the page is never wider
   than the window.
"""

from __future__ import annotations

import html
import json
import os
import re
import subprocess

import pytest

BROWSER_PYTHON = os.environ.get("ONETRACE_BROWSER_PYTHON")


def _step(n: int, stage: str, started: str | None, ended: str | None) -> dict:
    time = {k: v for k, v in (("started", started), ("ended", ended)) if v is not None}
    return {"index": str(n), "file": f"receipts/0{n}-{stage}.json", "receipt": {"stage": {"name": stage}, "time": time}}


STEPS = [
    _step(1, "read", "2026-11-01T00:00:00.000+00:00", "2026-11-01T00:00:00.120+00:00"),
    _step(2, "recall", "2026-11-01T00:00:00.120+00:00", "2026-11-01T00:00:00.760+00:00"),
    _step(3, "propose", "2026-11-01T00:00:00.760Z", "2026-11-01T00:00:02.240Z"),
    _step(4, "pay", None, None),
    _step(5, "remember", "2026-11-01T00:00:03.000+00:00", "2026-11-01T00:00:02.000+00:00"),
]


def _text(page: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", page)).split())


def test_each_step_on_one_line_from_the_first_start_from_its_receipt_s_clock(examined):
    from onetrace_console.timing_page import timing_body

    page = timing_body(STEPS, spans_of=lambda s: "")
    rows = re.findall(r'<li id="time-([0-9]+)" data-step>(.*?)</li>', page, re.S)
    examined(len(rows), "steps")
    assert [i for i, _ in rows] == ["1", "2", "3", "4", "5"]
    said = {i: _text(r) for i, r in rows}
    assert "120 ms" in said["1"] and "from 0 ms" in said["1"]
    assert "640 ms" in said["2"] and "from 120 ms" in said["2"]
    assert "1480 ms" in said["3"] and "from 760 ms" in said["3"]
    assert "no recorded times" in said["4"] and 'class="bar"' not in rows[3][1]
    assert "ends before it starts" in said["5"] and 'class="bar"' not in rows[4][1]
    for i, row in rows[:3]:
        assert f'href="stage-{i}.html"' in row
    assert "0 ms" in _text(page.split('class="axis"', 1)[1]) and "2240 ms" in _text(page.split('class="axis"', 1)[1])


def test_under_each_step_its_spans_as_its_step_page_draws_them(examined):
    from onetrace_console.timing_page import timing_body

    page = timing_body(STEPS[:2], spans_of=lambda s: f'<section data-section="spans">{s["file"]}</section>')
    examined(2, "steps")
    for s in STEPS[:2]:
        block = page.split(f'id="time-{s["index"]}"', 1)[1].split("</li>", 1)[0]
        assert f'<section data-section="spans">{s["file"]}</section>' in block


def test_on_the_demo_s_traced_runs_a_step_s_spans_are_the_block_its_step_page_shows(shared_demo, examined):
    from onetrace_console.store import Store
    from onetrace_console.timing_page import render_timing

    folder = shared_demo["folder"] / "store"
    store = Store(folder / "store")
    seen = 0
    for run in store.runs():
        stage_pages = sorted(folder.rglob(f"runs/{run.key}/stage-*.html"))
        blocks = [
            m.group(0)
            for p in stage_pages
            for m in re.finditer(
                r'<section data-section="span-tree" class="span-tree">.*?</section>', p.read_text("utf-8"), re.S
            )
        ]
        if not blocks:
            continue
        page = render_timing(run, store, generated_at="2026-11-26T00:00:00+00:00")
        for b in blocks:
            assert b in page, run.run_id
            seen += 1
    examined(seen, "span blocks on step pages, each found on the timing page")
    assert seen


def test_the_comparison_s_duration_rule_is_stated_where_it_is_used(shared_demo, examined):
    from onetrace_console import span_tree
    from onetrace_console.render import render_diff
    from onetrace_console.store import Store

    rule = span_tree.TIMES_RULE.format(times=span_tree.TIMES)
    assert str(span_tree.TIMES) in rule
    store = Store(shared_demo["folder"] / "store" / "store")
    seen = 0
    for c in store.comparisons():
        page = render_diff(c, store, generated_at="2026-11-26T00:00:00+00:00", public=False)
        page = page.decode("utf-8") if isinstance(page, bytes) else page
        if span_tree.DIFF_HEADING not in html.unescape(page):
            continue
        seen += 1
        assert rule in _text(page), c.key
    examined(seen, "comparison pages comparing the app's spans")
    assert seen


def test_a_page_of_the_run_s_own_unsealed_linked_from_its_receipt_page_and_routed(shared_demo, examined):
    from onetrace_console import receipt_page, roles, sealed, timing_page

    k = "0123456789abcdef" * 4
    rel = f"runs/{k}/{timing_page.PAGE}"
    assert timing_page.PAGE == "timing.html" and timing_page.PAGE not in sealed.RUN_PAGES
    assert roles.required_role("GET", "/" + rel, rel_for_get=rel) == roles.VIEWER
    assert roles.team_rule("GET", "/" + rel, rel_for_get=rel) == roles.SCOPED_BY_RUN
    folder = shared_demo["folder"] / "store"
    receipts = sorted(folder.rglob("runs/*/receipt.html"))
    timings = sorted(folder.rglob("runs/*/timing.html"))
    examined(len(timings), "timing pages drawn")
    assert timings and len(timings) == len(receipts)
    for r in receipts:
        assert f'href="{timing_page.PAGE}"' in r.read_text(encoding="utf-8"), r
    assert receipt_page.TIMING_LINK.count(f'href="{timing_page.PAGE}"') == 1
    for name in sealed.RUN_PAGES:
        for p in sorted(folder.rglob(f"runs/*/{name}"))[:20]:
            assert f'href="{timing_page.PAGE}"' not in p.read_text(encoding="utf-8"), p


LAYOUT = r"""
import json, sys
from playwright.sync_api import sync_playwright
html = open(sys.argv[1], encoding="utf-8").read()
out = {}
with sync_playwright() as p:
    b = p.chromium.launch()
    for theme in ("light", "dark"):
        for width in (390, 768, 1024, 1280):
            page = b.new_page(viewport={"width": width, "height": 800})
            page.set_content(html.replace('<html lang="en">', f'<html lang="en" data-theme="{theme}">', 1))
            out[f"{theme} {width}"] = page.evaluate('''() => ({width: document.documentElement.clientWidth,
              scroll_width: document.documentElement.scrollWidth,
              bars: document.querySelectorAll("[data-view=timing] .bar i").length})''')
            page.close()
    b.close()
print(json.dumps(out))
"""


@pytest.mark.browser
@pytest.mark.skipif(
    not BROWSER_PYTHON, reason="ONETRACE_BROWSER_PYTHON names no Python with Playwright's Chromium (the gate sets it)"
)
def test_in_a_browser_the_page_fits_at_every_width(tmp_path, examined):
    from onetrace_console import frame
    from onetrace_console.render import _document
    from onetrace_console.timing_page import timing_body

    long = [_step(1, "a_stage_with_a_long_name_" * 6, "2026-11-01T00:00:00Z", "2026-11-01T00:00:01Z"), *STEPS[1:3]]
    body = timing_body(long, spans_of=lambda s: "")
    page = frame.fill(
        _document("Timing", f'<div class="cp" data-view="timing">{body}</div>').encode(), "x", onedoor=False, user=None
    ).decode()
    page = page.replace(
        '<link rel="stylesheet" href="/static/console.css">', f"<style>{frame.stylesheet().decode()}</style>"
    )
    f = tmp_path / "timing.html"
    f.write_text(page, encoding="utf-8")
    script = tmp_path / "layout.py"
    script.write_text(LAYOUT, encoding="utf-8")
    done = subprocess.run([BROWSER_PYTHON, str(script), str(f)], capture_output=True, text=True, timeout=600)
    assert done.returncode == 0, done.stderr[-3000:]
    got = json.loads(done.stdout)
    examined(len(got), "widths and themes")
    for key, r in got.items():
        assert r["scroll_width"] <= r["width"] and r["bars"] == 3, (key, r)
