"""The pipeline's Memory tab as its screen draws it (`memory_tab`): its head, each key's finding, its lineage heading,
the flags' key and its notes.

1. The stores in the eyebrow, "Memory across runs" as the title, and one short grey line.
2. Each key's finding, read from its rows alone: how many values were written, whether the first writer held up, how
   many later runs read an equal value; the first writer named; the value's digest and the flagged readers as tiles.
   On P12: "One value. Its first writer didn't hold up, and 3 later runs read the same value.", pzz-65 first, 3
   flagged.
3. The graph under "Lineage"; the flags' key, each flag with what it means; the store note and the truth line at the
   foot.
"""

from __future__ import annotations

import html
import re

import pytest


@pytest.fixture(scope="module")
def page(shared_demo):
    return (shared_demo["folder"] / "store" / "pages" / "pipeline-p12-memory.html").read_text(encoding="utf-8")


def _text(part: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", part))).strip()


def test_the_head(page, examined):
    from onetrace_console import memory_tab as mt

    examined(1, "P12's memory page")
    head = re.search(r'<p class="eyebrow" data-eyebrow="pipelines">([^<]*)</p><h1>([^<]*)</h1>', page)
    assert head and head.groups() == ("agent-memory.vendor-notes", mt.H1)
    assert f'<p class="sub" data-section="what">{mt.SUBTITLE}</p>' in page


def test_p12_s_finding_from_its_rows(page, examined):
    from onetrace_console import memory_tab as mt
    from onetrace_console.finding_card import TAG

    card = re.search(r'<section class="memory-finding" data-section="memory-finding">(.*?)</section>', page, re.S)
    assert card
    examined(1, "finding")
    body = card.group(1)
    assert html.unescape(re.search(r'<p class="finding-tag">([^<]*)</p>', body).group(1)) == TAG
    assert _text(re.search(r"<h2>(.*?)</h2>", body).group(1)) == (
        "One value. Its first writer didn't hold up, and 3 later runs read the same value."
    )
    assert _text(body).startswith(TAG + " One value.")
    assert "pzz-65-invoice-agent-permit-other-amount didn't hold up and wrote the value first." in _text(body)
    assert re.search(r'data-tile="value"><span>Value</span>.*?sha256:8395718b0c73', body, re.S)
    assert re.search(r'data-tile="readers"><span>Readers</span><strong class="bad">3 flagged</strong>', body)
    assert mt.A_FLAG in html.unescape(body)


def test_lineage_heading_flags_key_and_notes(page, examined):
    from onetrace_console import memory_tab as mt
    from onetrace_console.page_head import TRUTH

    examined(1, "P12's memory page")
    assert f'<h3 class="lineage-head">{mt.LINEAGE_HEAD}</h3><p class="sub">{html.escape(mt.LINEAGE_LINE)}</p>' in page
    assert page.index('class="lineage-head"') < page.index('data-section="lineage-graph"')
    key = re.search(r'<section class="flags-key" data-section="flags-key">(.*?)</section>', page, re.S)
    assert key and [k for k, _t, _w in mt.FLAGS_KEY] == re.findall(r'data-flag-key="([a-z]+)"', key.group(1))
    assert html.escape(mt.STORE_NOTE, quote=True) in page and html.escape(TRUTH, quote=True) in page
