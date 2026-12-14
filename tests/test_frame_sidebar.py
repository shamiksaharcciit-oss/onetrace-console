"""The frame's sidebar as the mockups draw it (`frame.nav`, `frame.SIDEBAR_CSS`).

1. The brand keeps its words, with the mark before them; three labels head the links, "Investigate", "Oversight" and "Reference", each link as it was.
2. Each item has its own line icon, a file the console ships and serves, drawn in the link's own colour.
3. Incidents carries its count: every incident the rules raise from the stored runs, as the Incidents page lists them.
4. The foot says "Local mode", and "example data" beside it only where the store is the demo's own build.
5. The list is compact and set off from the page by a rule in either theme.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _served(store=None, rel="home.html") -> str:
    from onetrace_console import frame
    from onetrace_console.viewer.page import FRAME_NAV

    return frame.fill(FRAME_NAV.encode(), rel, onedoor=False, user=None, setup_link=True, store=store).decode()


def test_a_label_heads_the_links_and_each_link_is_as_it_was(examined):
    from onetrace_console import frame

    nav = _served()
    examined(1, "served frame")
    assert '<div class="brand">onetrace</div>' in nav
    links = re.findall(r'<a href="([^"]+)"( aria-current="page")?>([^<]*)</a>', nav)
    assert [t for _h, _c, t in links][: len(frame.items(False))] == [label_ for label_, _h, _p in frame.items(False)]
    #: Three groups, each label straight before the first link it heads.
    heads = re.findall(r'<p class="nav-label" data-frame="label">([^<]*)</p><a href="[^"]*"[^>]*>([^<]*)</a>', nav)
    assert heads == [("Investigate", "Overview"), ("Oversight", "Incidents"), ("Reference", "Settings")]
    assert nav.count('class="nav-label"') == 3


@pytest.mark.parametrize("onedoor", [False, True])
def test_each_item_has_its_own_icon_shipped_and_served(onedoor, examined):
    from onetrace_console import frame
    from onetrace_console.serve import STATIC_FILES

    sheet = frame.stylesheet().decode("utf-8")
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    shipped = data["tool"]["setuptools"]["package-data"]["onetrace_console"]
    assert "static/icons/*.svg" in shipped
    names = set()
    for label, href, _page in frame.items(onedoor):
        icon = frame.ICONS[label]
        names.add(icon)
        url = f"/static/icons/{icon}.svg"
        assert url in STATIC_FILES and STATIC_FILES[url].is_file(), label
        rule = re.search(r"([^{}]+)\{[^{}]*mask:url\(" + re.escape(url) + r"\)", sheet)
        assert rule, label
        assert f'[href="{href}"]' in rule.group(1), (label, rule.group(1))
        svg = STATIC_FILES[url].read_text(encoding="utf-8")
        assert svg.startswith("<svg ") and "<script" not in svg and "href" not in svg, label
    examined(len(names), "icons")
    assert len(names) == len(frame.items(onedoor)), "an icon each"
    #: Drawn in the link's own colour, so the current item's icon turns with its text.
    #: In the menu's fold, or straight in the frame: the same rule.
    assert ":is(nav.frame>a,nav.frame [data-frame-fold=menu]>a)::before{" in sheet
    assert re.search(
        r":is\(nav\.frame>a,nav\.frame \[data-frame-fold=menu\]>a\)::before\{[^}]*background:currentColor", sheet
    )


def test_incidents_carries_the_count_its_page_lists(shared_demo, examined):
    from onetrace_console import incidents
    from onetrace_console.store import Store

    store = Store(shared_demo["folder"] / "store" / "store")
    nav = _served(store)
    n = len(incidents.derive(store))
    examined(1, "served frame on the demo")
    assert n > 0
    assert f'<a href="/incidents.html">Incidents</a><span class="nav-count" data-frame="count">{n}</span>' in nav
    #: Incidents' and Follow-ups' (`tests/test_followups_page.py`), and no other.
    assert nav.count('data-frame="count"') == 2
    #: With no store to read, no count is drawn rather than a guess.
    assert 'data-frame="count"' not in _served(None)


def test_the_foot_says_example_data_only_on_the_demo_s_own_build(shared_demo, tmp_path, examined):
    from onetrace_console import frame
    from onetrace_console.store import Store

    demo = Store(shared_demo["folder"] / "store" / "store")
    other = Store(tmp_path / "store" / "store")
    examined(2, "served feet")
    on_demo, plain = _served(demo), _served(other)
    assert f"<div>{frame.LOCAL_MODE} · {frame.EXAMPLE_DATA}</div>" in on_demo, on_demo[-800:]
    assert "<div>Local mode</div>" in plain and frame.EXAMPLE_DATA not in plain
    assert frame.EXAMPLE_DATA == "example data"


def test_the_list_is_compact_and_set_off_in_either_theme(examined):
    from onetrace_console.frame import stylesheet

    sheet = stylesheet().decode("utf-8")
    examined(1, "stylesheet")
    assert "nav.frame{border-right:1px solid var(--line)}" in sheet
    #: Each row as tall as the density pass's one setting (`viewer.tokens.DENSITY["nav-row"]`).
    assert re.search(
        r":is\(nav\.frame>a,nav\.frame \[data-frame-fold=menu\]>a\)\{[^}]*padding:0 12px;\s*box-sizing:border-box;"
        r"min-height:var\(--nav-row\)",
        sheet,
    )
    assert re.search(r"nav\.frame \.brand::before\{[^}]*mask:url\(/static/icons/mark\.svg\)", sheet)
    assert re.search(r"nav\.frame \.brand\{[^}]*font-family:var\(--font-mono\)", sheet)
