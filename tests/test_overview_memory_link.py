"""The Overview links each pipeline that has a Memory tab straight to it.

On the demo as built: every `pipeline-*-memory.html` drawn is linked from the Overview, named "Memory across runs", on
that pipeline's card; the Overview links no memory page that isn't drawn; and the demo holds one today (P12's), so
the check can't pass on an empty set.
"""

from __future__ import annotations

import re
from pathlib import Path

MEMORY_LINK = "Memory across runs"


def _cells(home: str) -> dict[str, str]:
    """Each pipeline card on the Overview, the card's whole cell, by its pipeline's label."""
    i = home.index('<div class="pcards">')
    found = re.findall(
        r'<div class="pcell[^"]*">(<a class="pcard" data-pipeline-card="(P\d+)".*?)</div>(?=<div class="pcell|</div>)',
        home[i:],
        re.S,
    )
    return {label: cell for cell, label in found}


def _memory_links(home: str) -> dict[str, str]:
    """Each card's link named "Memory across runs": the card's label -> its address."""
    out = {}
    for label, cell in _cells(home).items():
        found = re.findall(rf'<a href="([^"]+)"[^>]*>{re.escape(MEMORY_LINK)}</a>', cell)
        assert len(found) <= 1, f"{label}'s card links its memory {len(found)} times"
        if found:
            out[label] = found[0]
    return out


def problems(home: str, drawn: set[str]) -> list[str]:
    """What the Overview gets wrong about the memory pages drawn (`drawn`: their file names)."""
    out = []
    linked = _memory_links(home) if '<div class="pcards">' in home else {}
    for page in sorted(drawn):
        label = re.fullmatch(r"pipeline-(p\d+)-memory\.html", page).group(1).upper()
        if linked.get(label) != page:
            out.append(f"{page} is drawn, and {label}'s card does not link it as {MEMORY_LINK!r}")
    for label, href in sorted(linked.items()):
        if href not in drawn:
            out.append(f"{label}'s card links {href}, which is not drawn")
    every = set(re.findall(r'href="(pipeline-p\d+-memory\.html)"', home))
    for href in sorted(every - drawn):
        out.append(f"the Overview links {href}, which is not drawn")
    return out


def _drawn(folder: Path) -> set[str]:
    return {p.name for p in (folder / "store" / "pages").glob("pipeline-p*-memory.html")}


def _home(folder: Path) -> str:
    #: The one page it means, by its path: never the first a folder listing gives (tests/test_listing_order.py).
    return (folder / "store" / "pages" / "home.html").read_text(encoding="utf-8")


def test_the_overview_links_every_memory_page_drawn_and_no_other(shared_demo, examined):
    folder = Path(shared_demo["folder"])
    drawn = _drawn(folder)
    examined(len(drawn), "memory pages drawn, each looked for on the Overview's cards")
    assert "pipeline-p12-memory.html" in drawn, "the demo draws P12's memory page"
    assert problems(_home(folder), drawn) == []


def test_sabotage_a_dropped_link_or_one_to_no_page_is_named(shared_demo):
    folder = Path(shared_demo["folder"])
    home, drawn = _home(folder), _drawn(folder)
    dropped = re.sub(rf'<p data-line="memory">.*?{re.escape(MEMORY_LINK)}</a></p>', "", home, count=1, flags=re.S)
    assert dropped != home and any("does not link it" in p for p in problems(dropped, drawn))
    assert any("not drawn" in p for p in problems(home, drawn - {"pipeline-p12-memory.html"}))
