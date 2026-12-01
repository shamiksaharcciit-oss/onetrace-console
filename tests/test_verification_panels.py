"""Proof's "What was checked and what was not" as screen 10 draws it (`verification_panels`): "What verification does,
and does not, establish", two panels from the page's own rows.

1. Where every checked row holds: the section's heading is `HEAD`; a "Supports" panel holds the checked rows and a
   "Does not" panel the not-checked rows, each row as the page drew it, in its order; the check's own words stay in
   their closed fold under the panels.
2. Where a checked row does not hold (p7-41, which contradicts its record), a row that failed can't be listed as
   what verification supports: the section stays as it was drawn.
3. The page's closing line about what the record can show is set small and grey, with the info mark.
"""

from __future__ import annotations

import re

import pytest

PZZ_67 = "pzz-67-invoice-agent-misread"
P7_41 = "p7-41-cold-chain-decision-tampered"


@pytest.fixture(scope="module")
def proofs(shared_demo):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    out = {}
    for run_id in (PZZ_67, P7_41):
        run = next(r for r in store.runs() if r.run_id == run_id)
        out[run_id] = (folder / "store" / "pages" / "runs" / run.key / "proof.html").read_text(encoding="utf-8")
    return out


def _section(page: str) -> str:
    from onetrace_console.sealed import _element

    m = re.search(r'<section data-section="checked">', page)
    assert m
    return page[m.start() : _element(page, m.start(), "section")]


def _rows(part: str) -> list[str]:
    return re.findall(r'<li data-state="[^"]+"[^>]*>.*?</li>', part, re.S)


def test_a_record_whose_checks_hold_reads_supports_and_does_not(proofs, examined):
    from onetrace_console import verification_panels as vp

    section = _section(proofs[PZZ_67])
    assert re.match(r'<section data-section="checked"><h2>' + re.escape(vp.HEAD), section)
    panels = re.findall(r'<div class="vpanel" data-panel="([a-z-]+)"><h3>([^<]+)</h3>(.*?)</div>', section, re.S)
    examined(len(panels), "panels")
    assert [(k, h) for k, h, _b in panels] == [("supports", vp.SUPPORTS), ("does-not", vp.DOES_NOT)]
    supports, does_not = _rows(panels[0][2]), _rows(panels[1][2])
    assert supports and all('data-state="pass"' in r for r in supports)
    assert does_not and all('data-state="pass"' not in r for r in does_not)
    assert len(supports) == 6 and len(does_not) == 2
    assert section.index('data-panel="does-not"') < section.index("<details data-layer=")


def test_a_record_that_does_not_hold_keeps_its_section_as_drawn(proofs, examined):
    section = _section(proofs[P7_41])
    examined(1, "red record's Proof")
    assert 'class="vpanel"' not in section
    assert "<h3>Checked</h3>" in section


def test_the_closing_line_is_small_and_grey_with_the_info_mark(examined):
    from onetrace_console.verification_panels import CSS

    examined(1, "stylesheet")
    assert ".shell .page p.limit[data-section=limit]{" in CSS
    assert "font-size:var(--fs-small)" in CSS and "color:var(--ink-muted)" in CSS
    assert '.shell .page p.limit[data-section=limit]::before{content:"i"' in CSS
