"""Settings, the page, as its screen draws it (`settings_page`).

1. "Settings" in small capitals with the sidebar's icon over the title, a short grey lead, and the line that says the
   record shows what was verified at the time at its foot.
2. On a local console, a card a setting, in the gear's order: its title ("Explain", "Neighbours by input",
   "Tokenizers", "Forwarding traces"), its state as a chip in its tone (the gear's words for it), one line on what it
   does, and a way to its page: a button where the screen draws one, else a quiet link.
3. On a public console or an export, no card and no link: each setting says it isn't offered here.
"""

from __future__ import annotations

import html
import re


def test_a_local_console_draws_a_card_a_setting(tmp_path, examined):
    from onetrace_console import settings_menu, settings_page
    from onetrace_console.page_head import TRUTH
    from onetrace_console.store import Store

    store = Store(tmp_path / "store")
    page = settings_page.body(store, public=False)
    rows = settings_menu.rows(store)
    cards = re.findall(
        r'<li class="setting-card" data-setting="([a-z]+)" data-state="([a-z]+)"><div class="card-top"><h2>([^<]*)</h2>'
        r'<span class="plain-label" data-setting-state>([^<]*)</span></div><p>([^<]*)</p><p class="action">'
        r'<a class="(btn-primary|btn-secondary)" href="([^"]*)">([^<]*)</a></p></li>',
        page,
    )
    examined(len(cards), "cards")
    assert [c[0] for c in cards] == [r.feature for r in rows] == ["explain", "neighbours", "tokenizers", "forwarding"]
    #: A setting's state is not a verdict: a plain label, in ink.
    for (feature, state, title, chip, line, kind, href, _words), r in zip(cards, rows):
        want_title, want_line, buttons = settings_page.CARDS[feature]
        assert (state, html.unescape(title), html.unescape(line)) == (r.state, want_title, want_line)
        assert html.unescape(chip).lower() == r.words.split(": ", 1)[1].lower()
        assert html.unescape(href) == r.href
        assert kind == ("btn-secondary" if buttons is None else "btn-primary")
    assert re.search(r'<p class="eyebrow" data-eyebrow="settings">Settings</p><h1>Settings</h1>', page)
    assert f'<p class="sub" data-section="settings-lead">{settings_page.LEAD}</p>' in page
    assert html.escape(TRUTH, quote=True) in page


def test_a_public_console_and_an_export_draw_no_card(tmp_path, examined):
    from onetrace_console import settings_page
    from onetrace_console.store import Store

    store = Store(tmp_path / "store")
    examined(2, "pages")
    for page in (settings_page.body(store, public=True), settings_page.body(store, public=False, export=True)):
        assert "setting-card" not in page and "<a " not in page.split('data-section="settings"')[1]
