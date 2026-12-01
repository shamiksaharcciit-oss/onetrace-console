"""Where a pipeline's stored comparisons first differ, as the Pipeline screen draws it: a card (`pipeline_pages`).

1. Its heading "Where comparisons first differ", a short grey lead counting the stored comparisons as each stored
   report reads, and a tile a declared step: the step's name in mono and its count bold.
2. On P12: of its 2 stored comparisons, read_invoice 2, recall_vendor 0, propose_payment 0, pay 0, remember_vendor 0.
3. The tiles are equal: one grid, each column the same width.
"""

from __future__ import annotations

import html
import re

import pytest


@pytest.fixture(scope="module")
def page(shared_demo):
    return (shared_demo["folder"] / "store" / "pages" / "pipeline-p12.html").read_text(encoding="utf-8")


def test_p12_s_card_and_its_tiles(page, examined):
    from onetrace_console import pipeline_pages as pp

    card = re.search(r'<section class="first-differ" data-section="first-differ">(.*?)</section>', page, re.S)
    assert card, "no card"
    body = card.group(1)
    assert re.search(r"<h2>([^<]*)</h2>", body).group(1) == pp.FIRST_HEAD
    lead = html.unescape(re.search(r'<p class="sub" data-section="first-differences">([^<]*)</p>', body).group(1))
    assert lead.startswith(pp.FIRST_LEAD.format(n=2, s="s")), lead
    tiles = re.findall(r'<li data-stage="\d+" data-first-differences="(\d+)"><span class="stage">([^<]*)</span>', body)
    examined(len(tiles), "tiles")
    assert [(html.unescape(s), int(n)) for n, s in tiles] == [
        ("read_invoice", 2),
        ("recall_vendor", 0),
        ("propose_payment", 0),
        ("pay", 0),
        ("remember_vendor", 0),
    ]


def test_the_tiles_are_one_grid_of_equal_columns(examined):
    from onetrace_console.frame import stylesheet

    sheet = stylesheet().decode("utf-8")
    examined(1, "stylesheet")
    assert (
        ".cp section.first-differ ol.chain{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr))"
        in sheet
    )
