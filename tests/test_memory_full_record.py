"""A pipeline's Memory tab, its cards the screen doesn't draw folded under one heading (`full_record`), as the run's
pages fold theirs: "Trust classes" and "Each store's own ids and versions", each in its own closed fold, its heading
the summary, after what the screen draws and before the page's footer. Nothing is removed: every word still on the
page."""

from __future__ import annotations

import html
import re


def _text(part: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", part)).split())


def test_the_memory_tab_folds_its_undrawn_cards(shared_demo, examined):
    from onetrace_console import full_record
    from onetrace_console.sealed import _element

    page = (shared_demo["folder"] / "store" / "pages" / "pipeline-p12-memory.html").read_text(encoding="utf-8")
    m = re.search(r'<section class="full-record" data-section="full-record">', page)
    assert m
    record = page[m.start() : _element(page, m.start(), "section")]
    assert _text(re.search(r"<h2>(.*?)</h2>", record, re.S).group(1)) == full_record.PIPELINE_HEAD
    parts = re.findall(r'<details class="record-part" data-part="([a-z-]+)"><summary>(.*?)</summary>', record, re.S)
    examined(len(parts), "folded cards")
    assert [(k, _text(s)) for k, s in parts] == [
        ("memory-coverage", "Trust classes"),
        ("memory-stores", "Each store's own ids and versions"),
    ]
    rest = page.replace(record, "")
    assert 'data-section="memory-coverage"' not in rest and 'data-section="memory-stores"' not in rest
    assert page.index('data-section="memory-readers"') < m.start() < page.index("<footer>")
    assert "Inputs with a recorded trust class: 26 of 26." in _text(record)
