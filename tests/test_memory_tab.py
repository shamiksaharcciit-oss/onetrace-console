"""A pipeline's Memory tab (`memory_tab`), drawn from the run index the pages are drawn with.

1. Only the pipelines whose runs read or write a store have one (P12 and P15 in the demo), each linked from its own
   pipeline page and from no other.
2. One table per store and key; each run's read or write a row, in recorded time order, linked to its step's page.
   P15's memory-changed run's read sits under the same key as the good run's write, with an equal digest.
3. The flags read from the record: P12's later runs read a value written by a run that didn't hold up; P15's writes
   follow input of unknown trust. No page says "came from", "caused" or "poisoned".
4. Coverage: inputs with a recorded, declared trust class (P12 26 of 26, P15 0 of 12), store reads apart, and the note
   on 0.9.x's Recorder writes; each store's own ids and versions said.
5. A key with more rows than `ROWS` shows the most recent and says how many it leaves out.
"""

from __future__ import annotations

import html
import re
from types import SimpleNamespace

import pytest


@pytest.fixture(scope="module")
def pages(shared_demo):
    root = shared_demo["folder"] / "store" / "pages"
    return {p.name: p.read_text(encoding="utf-8") for p in root.glob("pipeline-*.html")}


def _text(page: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page)))


def test_only_pipelines_with_store_state_have_a_tab_linked_from_their_own_page(pages, examined):
    tabs = sorted(n for n in pages if n.endswith("-memory.html"))
    examined(len(pages), "pipeline pages")
    assert tabs == ["pipeline-p12-memory.html", "pipeline-p15-memory.html"], tabs
    linking = sorted(n for n, p in pages.items() if 'data-link="memory"' in p and not n.endswith("-memory.html"))
    assert {n.split("-")[1].split(".")[0] for n in linking} == {"p12", "p15"}, linking


def _sections(page: str) -> list[tuple[str, str]]:
    """(key, its whole section) for each key's section, cards nested in it included."""
    from onetrace_console.sealed import _element

    return [
        (m.group(1), page[m.start() : _element(page, m.start(), "section")])
        for m in re.finditer(r'<section data-memory-key="([^"]+)">', page)
    ]


def _rows(page: str) -> list[tuple[str, str, str]]:
    """(the key's section, read or write, value digest) for each row, in page order."""
    out = []
    for key, body in _sections(page):
        for side, row in re.findall(r'<tr data-memory-row="(read|write)"[^>]*>(.*?)</tr>', body, re.S):
            digest = re.search(r"sha256:[0-9a-f]{64}", row)
            out.append((key, side, digest.group(0) if digest else ""))
    return out


def test_one_table_per_key_rows_in_recorded_order_the_memory_read_equal_to_the_good_write(pages, examined):
    page = pages["pipeline-p15-memory.html"]
    rows = _rows(page)
    examined(len(rows), "rows")
    assert page.count('data-section="memory-key"') == len({k for k, _s, _d in rows}) == 2
    times = re.findall(r'<tr data-memory-row="(?:read|write)"[^>]*><td[^>]*><time datetime="([^"]+)"', page)
    for key in {k for k, _s, _d in rows}:
        section = dict(_sections(page))[key]
        stamps = re.findall(r'<tr data-memory-row="(?:read|write)"[^>]*><td[^>]*><time datetime="([^"]+)"', section)
        assert stamps == sorted(stamps), key
    assert times
    #: The policy's key: the good run's write and the memory-changed run's read hold an equal digest.
    policy = [r for r in rows if r[1] == "write"]
    reads = [r for r in rows if r[1] == "read"]
    assert {d for _k, _s, d in policy} & {d for _k, _s, d in reads}
    assert all('href="runs/' in row for row in re.findall(r"<tr data-memory-row.*?</tr>", page, re.S))


def test_the_flags_from_the_record_and_never_a_cause(pages, examined):
    from onetrace_console import memory_lineage as ml

    p12, p15 = _text(pages["pipeline-p12-memory.html"]), _text(pages["pipeline-p15-memory.html"])
    examined(2, "Memory tabs")
    assert ml.READ_FROM_UNHELD in p12
    assert ml.AFTER_UNKNOWN in p15
    for text in (p12, p15):
        assert not re.search(r"\bcame from\b|\bcaused\b|\bpoison", text, re.I)


def test_coverage_store_reads_apart_and_each_store_s_own_ids(pages, examined):
    from onetrace_console import memory_tab

    p12, p15 = _text(pages["pipeline-p12-memory.html"]), _text(pages["pipeline-p15-memory.html"])
    examined(2, "Memory tabs")
    assert "Inputs with a recorded trust class: 26 of 26." in p12
    assert "Inputs with a recorded trust class: 0 of 12 (12 of unknown trust" in p15
    assert re.search(r"Store reads: \d+\. A store read carries no trust class", p15)
    assert memory_tab.RECORDER_09 in p15
    said = re.search(
        r'<li data-store-ids="langgraph:InMemoryStore">(.*?)</li>', pages["pipeline-p15-memory.html"], re.S
    )
    assert said and "its id is the namespace and key" in _text(said.group(1)), said


def test_a_key_with_more_rows_than_the_table_shows_says_how_many_it_leaves_out(examined):
    from onetrace_console import memory_tab, run_index

    runs = [
        {
            "key": f"{i:064x}",
            "run_id": f"run-{i}",
            "steps": [
                {
                    "index": "1",
                    "name": "s",
                    "state_writes": [
                        {
                            "store": "kv",
                            "key_digest": "k",
                            "digest": f"sha256:{i:064x}",
                            "recorded": f"2026-01-01T{i // 60:02d}:{i % 60:02d}:00Z",
                        }
                    ],
                }
            ],
        }
        for i in range(memory_tab.ROWS + 5)
    ]
    index = {"runs": runs, run_index.LINEAGE: "state_writes"}
    pipeline = SimpleNamespace(label="P9", runs=[SimpleNamespace(key=r["key"], run_id=r["run_id"]) for r in runs])
    with run_index.drawing(index, "2026-01-01T00:00:00Z"):
        page = memory_tab.render(pipeline, None, generated_at="2026-01-01T00:00:00+00:00", unheld=set())
    examined(1, "planted tab")
    assert page.count('data-memory-row="write"') == memory_tab.ROWS
    assert 'data-memory-left="5"' in page and "The 5 earliest not shown." in page
    #: The table leaves the earliest out; the key's finding still names its first writer, from all its rows.
    table = page[page.index('data-section="event-log"') :]
    assert f"run-{memory_tab.ROWS + 4}" in table and "run-0<" not in table
    assert "run-0</span> wrote the value first." in page
