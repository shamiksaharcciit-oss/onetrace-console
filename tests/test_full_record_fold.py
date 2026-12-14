"""A run page's sections the run screens don't draw, folded under one heading (`full_record`): after what the screen
draws, "The run's full record", each section in its own closed `<details>`, its heading the summary.

1. On "What changed" and "Proof", each of `full_record.FOLDED` the page draws (span context, code, configuration,
   the verdict against the reference, search, what could be re-checked) is in one closed fold, in the order the page
   drew them, under the one heading; none is left outside it.
2. Each fold's summary is its section's own heading, and the section is moved as it was drawn: every link on the
   page to an id still finds it.
3. A section labelled "As at sealing" keeps its label, inside its fold, just before it.
4. The folds come after every section the screen draws, before the page's closing lines.
"""

from __future__ import annotations

import html
import re

import pytest

PZZ_67 = "pzz-67-invoice-agent-misread"
P7_41 = "p7-41-cold-chain-decision-tampered"


def _text(part: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", part)).split())


@pytest.fixture(scope="module")
def pages(shared_demo):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    out = {}
    for run_id in (PZZ_67, P7_41):
        run = next(r for r in store.runs() if r.run_id == run_id)
        for view in ("case.html", "proof.html"):
            out[(run_id, view)] = (folder / "store" / "pages" / "runs" / run.key / view).read_text(encoding="utf-8")
    return out


def _record(page: str) -> str:
    from onetrace_console.sealed import _element

    m = re.search(r'<section class="full-record" data-section="full-record">', page)
    assert m, "no full record"
    return page[m.start() : _element(page, m.start(), "section")]


def test_each_undrawn_section_is_in_one_closed_fold_under_one_heading(pages, examined):
    from onetrace_console import full_record, record_layout

    folded = 0
    for (run_id, view), page in pages.items():
        #: A record that does not hold up folds the blocks below its card too (`full_record.RED_FOLDED`); one that does
        #: folds what its lead already says (`record_layout.FOLDED`).
        names = full_record.FOLDED + (full_record.RED_FOLDED if 'data-section="red-finding"' in page else ())
        names += record_layout.FOLDED if 'class="record-lead"' in page else ()
        drawn = [n for n in re.findall(r'<section data-section="([a-z-]+)"', page) if n in names]
        if not drawn:
            assert 'data-section="full-record"' not in page, (run_id, view)
            continue
        record = _record(page)
        assert page.count('data-section="full-record"') == 1
        assert _text(re.search(r"<h2>(.*?)</h2>", record, re.S).group(1)) == full_record.HEAD
        parts = re.findall(r'<details class="record-part" data-part="([a-z-]+)">', record)
        assert parts == drawn, (run_id, view, parts, drawn)
        assert not re.search(r'<details class="record-part"[^>]* open', record)
        rest = page.replace(record, "")
        assert not [n for n in names if f'<section data-section="{n}"' in rest], (run_id, view)
        folded += len(parts)
    examined(folded, "folded sections")
    assert folded >= 8


def test_each_fold_s_summary_is_its_heading_and_every_link_still_lands(pages, examined):
    from onetrace_console.sealed import _element

    seen = 0
    for (run_id, view), page in pages.items():
        if 'data-section="full-record"' not in page:
            continue
        record = _record(page)
        for m in re.finditer(r'<details class="record-part" data-part="([a-z-]+)">', record):
            part = record[m.start() : _element(record, m.start(), "details")]
            summary = _text(re.search(r"<summary>(.*?)</summary>", part, re.S).group(1))
            section = re.search(r'<section data-section="' + m.group(1) + r'"[^>]*>', part)
            assert section, (run_id, view, m.group(1))
            heading = re.search(r"<h2>(.*?)</h2>", part[section.end() :], re.S)
            if heading:
                assert summary == _text(heading.group(1)), (run_id, view, m.group(1))
            seen += 1
        ids = set(re.findall(r'\bid="([^"]+)"', page))
        assert {h for h in re.findall(r'href="#([^"]+)"', page)} <= ids, (run_id, view)
    examined(seen, "folds")
    assert seen


def test_an_as_at_label_stays_with_its_section(pages, examined):
    seen = 0
    for (run_id, view), page in pages.items():
        if 'data-section="full-record"' not in page:
            continue
        record = _record(page)
        for label in re.findall(r'<p class="as-at" data-as-at="([a-z-]+)">', record):
            assert re.search(
                r'<details class="record-part" data-part="' + label + r'"><summary>.*?</summary><p class="as-at" '
                r'data-as-at="' + label + '">',
                record,
                re.S,
            ), (run_id, view, label)
            seen += 1
    examined(seen, "labels")
    assert seen


def test_the_folds_come_after_what_the_screen_draws(pages, examined):
    examined(len(pages), "run pages")
    for (run_id, view), page in pages.items():
        if 'data-section="full-record"' not in page:
            continue
        at = page.index('data-section="full-record"')
        red = 'data-section="red-finding"' in page
        for kept in ("run-head", "integrity", "what-changed", "ladder", "graph", "timeline", "checked", "policy"):
            if red and kept == "what-changed":
                continue
            i = page.find(f'data-section="{kept}"')
            assert i < at, (run_id, view, kept)
        assert at < page.index('data-section="limit"'), (run_id, view)


@pytest.fixture(scope="module")
def compared(shared_demo):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    run = next(r for r in store.runs() if r.run_id == PZZ_67)
    return (folder / "store" / "pages" / "runs" / run.key / "compared.html").read_text(encoding="utf-8")


def test_investigate_draws_its_screen_then_the_full_record(compared, examined):
    """5. On the run's Investigate page (`compared.html`), after the Next bar: the full record, its lead line first,
    then each part the sealed pages label (`sealed.compared_body`) and the run's comparisons, each in its own closed
    fold, its heading the summary; the anchors the sealed pages' labels link to (`#as-at-…`) are all still there,
    the second execution graph among them."""
    from onetrace_console.sealed import _element

    record = _record(compared)
    assert compared.index('data-section="next-bar"') < compared.index('data-section="full-record"')
    assert compared.index('data-section="full-record"') < compared.index('data-section="limit"')
    assert record.index('data-section="compared-lead"') < record.index('<details class="record-part"')
    parts = re.findall(r'<details class="record-part" data-part="([a-z-]+)">', record)
    examined(len(parts), "folded parts")
    anchors = re.findall(r'<div id="as-at-([a-z-]+)" data-as-at-now="', compared)
    assert anchors and parts == [*anchors, "comparisons"], (parts, anchors)
    assert "graph" in anchors
    rest = compared.replace(record, "")
    assert 'data-as-at-now="' not in rest and 'data-section="comparisons"' not in rest
    for m in re.finditer(r'<details class="record-part" data-part="([a-z-]+)">', record):
        part = record[m.start() : _element(record, m.start(), "details")]
        assert not re.match(r"<details[^>]* open", part)
        summary = _text(re.search(r"<summary>(.*?)</summary>", part, re.S).group(1))
        first = _text(re.search(r"<h2>(.*?)</h2>", part[part.index("</summary>") :], re.S).group(1))
        assert summary == first, (m.group(1), summary, first)
