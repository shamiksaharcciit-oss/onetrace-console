"""15c: the Settings page and menu item, and a pipeline's tabs (`settings_page`, `pipeline_pages.tabs`).

1. The menu ends with Settings, linking `/settings.html`; the gear's menu links it at its foot.
2. On a local console the page lists the gear's four rows with their states, each linking its own page; on a public
   console each row says it isn't offered there, with no link and no "off".
3. A pipeline's page, its drift, its first run to leave the reference and its Memory tab carry the pipeline's tabs, in
   order, the page's own marked; each tab's page is one the demo holds.
"""

from __future__ import annotations

import html
import re

import pytest

P15 = "p15"


@pytest.fixture(scope="module")
def demo(shared_demo):
    return shared_demo["folder"] / "store" / "pages"


def test_the_menu_ends_with_settings_then_the_chip_glossary(examined):
    from onetrace_console import frame

    examined(1, "menu")
    assert frame.ITEMS[-2:] == (
        ("Settings", "/settings.html", "settings.html"),
        ("Chip glossary", "/glossary.html", "glossary.html"),
    )
    page = frame.nav("settings.html", onedoor=False, foot="")
    assert '<a href="/settings.html" aria-current="page">Settings</a>' in page


def test_the_gear_menu_s_foot_links_settings(store, examined):
    from onetrace_console import settings_menu

    drawn = settings_menu.menu(store)
    examined(1, "gear menu")
    assert f'<a href="/settings.html" data-setting="page">{settings_menu.ALL_SETTINGS}</a>' in drawn


def test_the_local_page_lists_the_gear_s_rows_and_the_public_one_offers_none(store, examined):
    from onetrace_console import settings_menu, settings_page

    local = settings_page.body(store, public=False)
    public = settings_page.body(store, public=True)
    rows = settings_menu.rows(store)
    examined(len(rows), "rows")
    for r in rows:
        card = re.search(
            rf'<li class="setting-card" data-setting="{r.feature}" data-state="{r.state}">.*?</li>', local, re.S
        )
        assert card and f'href="{html.escape(r.href)}"' in card.group(0)
    said = re.findall(r'<li data-setting="([a-z]+)" data-state="not-offered">([^<]*)</li>', public)
    assert [f for f, _ in said] == ["explain", "neighbours", "tokenizers", "forwarding"]
    assert all(text.endswith(": not offered on a public console") for _f, text in said)
    rows_drawn = re.search(r'<section data-section="settings">(.*?)</section>', public, re.S).group(1)
    assert "<a " not in rows_drawn and 'data-state="off"' not in rows_drawn and ": off" not in html.unescape(rows_drawn)


def test_a_pipeline_s_pages_carry_its_tabs(demo, examined):
    from onetrace_console import pipeline_pages

    want = list(pipeline_pages.TABS)
    pages = {
        "Runs": f"pipeline-{P15}.html",
        "Drift": f"drift-{P15}.html",
        "First to leave the reference": f"bisect-{P15}.html",
        "Memory": f"pipeline-{P15}-memory.html",
    }
    examined(len(pages), "pages of one pipeline")
    for current, name in pages.items():
        page = (demo / name).read_text(encoding="utf-8")
        nav = re.search(r'<nav class="pipeline-tabs" data-section="pipeline-tabs"[^>]*>(.*?)</nav>', page, re.S)
        assert nav, name
        tabs = re.findall(r'<a href="([^"]+)" data-pipeline-tab="([^"]+)"( aria-current="page")?>', nav.group(1))
        assert [t for _h, t, _c in tabs] == want, (name, tabs)
        assert [t for _h, t, c in tabs if c] == [current], name
        for href, tab, _c in tabs:
            if tab != "Noise fields":
                assert (demo / href).is_file(), (name, href)
