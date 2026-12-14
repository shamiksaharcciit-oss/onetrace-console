"""A step's page opens as the step detail's design draws it: an eyebrow naming the run and the step's place, a line
saying what the page holds, the parts as tabs, and the step's facts as one table.

1. The eyebrow: the run as every page names it (its id, then its short key), then "step N of M"; the sub line names
   the parts.
2. The tabs, in their order: Inputs and outputs · Store data · Spans · Model call · Steps inside · In other runs, each only
   where the page holds that part, each a link to it on the page.
3. The facts above the tabs, one table, one row each: Instrument · Configuration fingerprint · Kind of step · Agent · Against the
   baseline, the last a chip from the chip glossary's table (Same or Differs) with the run compared beside it, never
   inside it.
4. Each section the step draws is in one part, whole (`step_parts.split`).
5. In a browser, with no script: one part shows at a time, the first where the address names none, and every address into a
   part or an output shows what it points at (Playwright's Chromium, named by ONETRACE_BROWSER_PYTHON; skipped elsewhere).
"""

from __future__ import annotations

import json
import os
import re
import subprocess

import pytest

from onetrace_console import chips, stage_pages, step_parts
from onetrace_console.words import escape

RUN = "pzz-67-invoice-agent-misread"


@pytest.fixture(scope="module")
def page(shared_demo):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    key = next(r.key for r in store.runs() if r.run_id == RUN)
    return (folder / "store" / "pages" / "runs" / key / "stage-2.html").read_text(encoding="utf-8")


def _text(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


def tab_problems(page: str) -> list[str]:
    nav = re.search(r'<nav class="step-tabs" data-section="step-tabs"[^>]*>(.*?)</nav>', page, re.S)
    if not nav:
        return ["no tabs"]
    links = re.findall(r'<a href="#([^"]+)"[^>]*>([^<]+)</a>', nav.group(1))
    out = []
    order = [label for _, label in stage_pages.STEP_TABS]
    labels = [label for _, label in links]
    if labels != [x for x in order if x in labels]:
        out.append(f"the tabs are not in their order: {labels}")
    for target, label in links:
        if f'id="{target}"' not in page:
            out.append(f"{label}: no part on the page")
    return out


def facts_problems(page: str) -> list[str]:
    table = re.search(r'<table data-section="step-facts">(.*?)</table>', page, re.S)
    if not table:
        return ["no table of the step's facts"]
    rows = re.findall(r"<tr[^>]*><th[^>]*>([^<]+)</th><td>(.*?)</td></tr>", table.group(1), re.S)
    out = []
    if [r[0] for r in rows] != list(stage_pages.FACTS):
        out.append(f"the rows are not the table's: {[r[0] for r in rows]}")
    glossary = {chips.chip(c) for c in chips.CHIPS}
    for label, cell in rows:
        for drawn in re.findall(r'<span class="chip".*?</span>', cell, re.S):
            if drawn not in glossary:
                out.append(f"{label}: a chip that is no row of the glossary")
    return out


def test_the_eyebrow_names_the_run_and_the_step_s_place_and_the_sub_line_the_parts(page, examined):
    examined(1, "step page")
    eyebrow = re.search(r'<p class="eyebrow" data-section="step-eyebrow">(.*?)</p>', page, re.S)
    assert eyebrow and re.fullmatch(rf"{RUN} · [0-9a-f]{{12}} · step 2 of \d+", _text(eyebrow.group(1))), eyebrow
    assert f'<p class="sub" data-section="step-sub">{escape(stage_pages.STEP_SUB)}</p>' in page


def test_the_tabs_are_the_parts_the_page_holds_in_their_order(page, examined):
    examined(1, "step page")
    assert tab_problems(page) == []
    labels = re.findall(
        r'<a href="#[^"]+"[^>]*>([^<]+)</a>', page.split('data-section="step-tabs"')[1].split("</nav>")[0]
    )
    assert labels == ["Inputs and outputs", "Store data", "Spans", "In other runs"], labels


def test_the_step_s_facts_are_one_table_its_baseline_a_glossary_chip(page, examined):
    examined(1, "step page")
    assert facts_problems(page) == []
    row = re.search(r"<tr[^>]*><th[^>]*>Against the baseline</th><td>(.*?)</td></tr>", page, re.S).group(1)
    same = next(c for c in chips.CHIPS if c.slug == "same")
    assert row.startswith(chips.chip(same)), row
    assert "pzz-66-invoice-agent-good" in _text(row)


def test_sabotage_a_tab_to_a_part_not_on_the_page_is_named(page):
    broken = page.replace('id="step-store"', 'id="step-gone"', 1)
    assert "Store data: no part on the page" in tab_problems(broken)


def test_sabotage_a_chip_of_the_page_s_own_in_the_table_is_named(page):
    own = '<span class="chip" data-colour="held">Same here</span>'
    broken = re.sub(r"(<th[^>]*>Against the baseline</th><td>)", r"\1" + own, page, count=1)
    assert "Against the baseline: a chip that is no row of the glossary" in facts_problems(broken)


def test_every_section_goes_to_one_part_whole(examined):
    names = (
        "onedoor",
        "span-context",
        "span-tree",
        "nesting",
        "model-call",
        "store-state",
        "usage",
        "other-runs",
        "calls",
    )
    drawn = [f'<section data-section="{n}"><section><p>{n}</p></section></section>' for n in names]
    parts = step_parts.split("".join(drawn))
    examined(len(names), "sections")
    assert sorted("".join(parts.values())) == sorted("".join(drawn))
    for name, one in zip(names, drawn, strict=True):
        assert [p for p, held in parts.items() if one in held] == [step_parts.PART_OF.get(name, step_parts.IO)], name
    assert set(step_parts.PART_OF.values()) | {step_parts.IO} == {i for i, _label in stage_pages.STEP_TABS}


BROWSER_PYTHON = os.environ.get("ONETRACE_BROWSER_PYTHON", "")
SCRIPT = r"""
import json, sys
from playwright.sync_api import sync_playwright
out = []
with sync_playwright() as p:
    b = p.chromium.launch()
    page = b.new_context(java_script_enabled=True, viewport={"width": 1280, "height": 900}).new_page()
    for path in json.loads(sys.argv[1]):
        page.goto("file://" + path)
        ids = page.evaluate("() => [...document.querySelectorAll('.step-parts [id]')].map(e => e.id)")
        tabs = page.evaluate("() => [...document.querySelectorAll('nav.step-tabs a')].map(a => a.getAttribute('href'))")
        for at in ["", *ids]:
            page.goto("file://" + path + ("#" + at if at else ""))
            out.append([path, at, tabs, page.evaluate('''(at) => {
              const seen = e => { for (let q = e; q; q = q.parentElement)
                if (getComputedStyle(q).display === "none") return false; return true };
              const t = at && document.getElementById(at);
              return {parts: [...document.querySelectorAll(".step-part")].filter(seen).map(e => e.id),
                      target: t ? seen(t) : null, holds: t ? t.closest(".step-part").id : null} }''', at)])
            page.goto("about:blank")
    b.close()
print(json.dumps(out))
"""


@pytest.mark.browser
@pytest.mark.skipif(not BROWSER_PYTHON, reason="ONETRACE_BROWSER_PYTHON names no Python with Playwright's Chromium")
def test_in_a_browser_each_address_into_the_page_shows_what_it_points_at(shared_demo, tmp_path, examined):
    from onetrace_console import frame

    css = frame.stylesheet().decode("utf-8")
    folder = shared_demo["folder"] / "store" / "pages" / "runs"
    found = sorted(p for p in folder.glob("*/stage-*.html") if 'id="step-model"' in p.read_text(encoding="utf-8"))[:2]
    files = []
    for n, src in enumerate(found):
        f = tmp_path / f"{n}.html"
        html = src.read_text(encoding="utf-8")
        f.write_text(
            html.replace('<link rel="stylesheet" href="/static/console.css">', f"<style>{css}</style>"), "utf-8"
        )
        files.append(str(f))
    script = tmp_path / "tabs.py"
    script.write_text(SCRIPT, encoding="utf-8")
    done = subprocess.run([BROWSER_PYTHON, str(script), json.dumps(files)], capture_output=True, text=True, timeout=600)
    assert done.returncode == 0, done.stderr[-3000:]
    got = json.loads(done.stdout)
    examined(len(got), "addresses into two step pages")
    assert len(files) == 2 and len(got) > 10
    for path, at, tabs, r in got:
        want = r["holds"] or step_parts.IO
        assert r["parts"] == [want] and r["target"] in (None, True), (path, at, r)
        assert f"#{want}" in tabs, (path, at)
