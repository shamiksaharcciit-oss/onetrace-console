"""Follow-ups: the sidebar's item and count, and the page that lists the open flags (`followups_page`).

1. The sidebar holds "Follow-ups" between Incidents and Authorization, with a line icon of a flag.
2. Its count, the open flags, sits in a dark round badge, "0" when none; drawn only where a store is read, as
   Incidents' is, and never on a sealed page.
3. The page (`/followups.html`, a viewer's route) has the eyebrow with the item's icon, the title and its lead, and
   with no flag open says so; with flags, one row each: the flag, the run, its priority, the baseline, the key that
   signed it, who and when.
4. The flags are read in one place (`followups_page.open_flags`): the Flag for follow-up page's reader, so a closed
   flag, or one that does not read sound, is not listed or counted.
5. An export carries the page, so the sidebar's link resolves in a file.
"""

from __future__ import annotations

import re
import urllib.request
from html import unescape

import pytest

from tests.conftest import serving


def _served(store=None, rel="home.html") -> str:
    from onetrace_console import frame
    from onetrace_console.viewer.page import FRAME_NAV

    return frame.fill(FRAME_NAV.encode(), rel, onedoor=False, user=None, setup_link=True, store=store).decode()


def _own_key(store) -> str:
    from tests.test_follow_up import _own_key

    return _own_key(store)


def _flag(store, run, title: str, *, at: str, priority: str = "medium", against=None, monkeypatch=None):
    """A flag made as the Flag for follow-up page makes it: signed with the Settings card's key."""
    from onetrace_console import follow_up

    monkeypatch.setattr(follow_up, "_now", lambda: at)
    monkeypatch.setattr(follow_up, "against_of", lambda r, s: against)
    return follow_up.add(store, run, {"title": title, "priority": priority, "note": ""}, by="ana")


@pytest.mark.parametrize("onedoor", [False, True])
def test_follow_ups_sits_between_incidents_and_authorization_with_a_flag_icon(onedoor, examined):
    from onetrace_console import frame
    from onetrace_console.serve import STATIC_FILES

    labels = [label for label, _h, _p in frame.items(onedoor)]
    examined(len(labels), "menu items")
    at = labels.index("Follow-ups")
    assert labels[at - 1 : at + 2] == ["Incidents", "Follow-ups", "Authorization"]
    assert ("Follow-ups", "/followups.html", "followups.html") in frame.items(onedoor)
    assert frame.ICONS["Follow-ups"] == "followups"
    svg = STATIC_FILES["/static/icons/followups.svg"].read_text(encoding="utf-8")
    #: A line icon, drawn as the others are: a pole and its pennant, stroked, not filled.
    assert 'fill="none"' in svg and 'stroke="#000"' in svg and "<path" in svg


def test_the_count_is_a_dark_round_badge_zero_when_none(store, examined):
    from onetrace_console.frame import stylesheet

    nav = _served(store)
    examined(1, "served frame")
    assert (
        '<a href="/followups.html">Follow-ups</a><span class="nav-count" data-frame="count" data-badge="">0</span>'
        in nav
    )
    sheet = stylesheet().decode("utf-8")
    rule = re.search(r"nav\.frame \.nav-count\[data-badge\]\{([^}]*)\}", sheet)
    assert rule, "the badge's rule"
    assert "border-radius:" in rule.group(1) and "background:var(--nav-on-bg)" in rule.group(1)
    #: On the current item's fill, the badge takes the navigation's own ground, so it stays a badge.
    assert re.search(r"nav\.frame a\[aria-current\]\+\.nav-count\[data-badge\]\{[^}]*background:var\(--nav-bg\)", sheet)


def _two_runs(store):
    """Two runs stored as a console stores them: the demo's day 1 and day 2."""
    from tests.test_stage_pages import DEMO, _stored

    return _stored(DEMO / "day-1", store), _stored(DEMO / "day-2", store)


def test_the_count_is_the_open_flags_and_drawn_only_where_a_store_is_read(store, monkeypatch, examined):
    from onetrace_console import follow_up, followups_page

    a, b = _two_runs(store)
    _own_key(store)
    one = _flag(store, a, "one", at="2026-12-04T21:30:00Z", monkeypatch=monkeypatch)
    _flag(store, a, "two", at="2026-12-04T21:31:00Z", monkeypatch=monkeypatch)
    _flag(store, b, "three", at="2026-12-04T21:32:00Z", monkeypatch=monkeypatch)
    follow_up.close(store, a, one.n, "", by="ana")
    examined(3, "flags made, one closed")
    #: "two" on the first run ("one" is closed) and "three" on the second, newest first.
    assert [f.title for f in followups_page.open_flags(store)] == ["three", "two"]
    assert 'data-frame="count" data-badge="">2</span>' in _served(store)
    #: No store to read: no count, rather than a guess.
    assert "data-badge" not in _served(None)


def test_a_sealed_page_draws_the_item_and_no_count(store, examined):
    from onetrace_console import frame
    from onetrace_console.viewer.page import FRAME_NAV

    page = f'<html><body><nav class="frame" data-frame>{FRAME_NAV}</nav></body></html>'
    with frame.rendering(onedoor=False, sign_in=False):
        sealed = frame.fill_sealed(page, "runs/x/case.html", sealed_at="2026-12-04T21:00:00Z", store=None)
    examined(1, "sealed frame")
    assert '<a href="/followups.html">Follow-ups</a>' in sealed
    assert "nav-count" not in sealed


def test_the_page_says_no_flag_is_open_and_is_a_viewer_s_route(tmp_path, examined):
    from onetrace_console import followups_page, roles

    with serving(tmp_path) as (base, _root):
        page = urllib.request.urlopen(f"{base}/followups.html").read().decode("utf-8")
    examined(1, "served page")
    assert '<a href="/followups.html" aria-current="page">Follow-ups</a>' in page
    assert '<p class="eyebrow" data-eyebrow="followups">Follow-ups</p>' in page
    assert "<h1>Follow-ups</h1>" in page
    text = unescape(page)
    assert followups_page.LEAD in text
    assert followups_page.NONE_TITLE == "No run is flagged" and followups_page.NONE_TITLE in text
    assert followups_page.NONE_LINE in text
    assert followups_page.APART in text
    assert 'data-section="truth"' in page
    assert roles.required_role("GET", "/followups.html", rel_for_get="followups.html") == "viewer"
    assert roles.team_rule("GET", "/followups.html", rel_for_get="followups.html") == roles.SCOPED_BY_RUN


def test_the_page_lists_each_open_flag_newest_first_with_the_key_that_signed_it(store, monkeypatch, examined):
    import json

    from onetrace_console import follow_up, followups_page

    a, b = _two_runs(store)
    key_id = _own_key(store)
    title = "Invoice agent proposed 4,000.00 EUR for a 40.00 EUR invoice"
    _flag(store, a, title, at="2026-12-04T21:30:00Z", priority="high", against=b, monkeypatch=monkeypatch)
    _flag(store, a, "<b>later</b>", at="2026-12-04T21:40:00Z", monkeypatch=monkeypatch)
    _flag(store, b, "edited after signing", at="2026-12-04T21:50:00Z", monkeypatch=monkeypatch)
    #: An entry edited after it was signed doesn't read sound: not listed.
    path = store.root / follow_up.FOLDER / f"{b.key}.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["entries"][0]["title"] = "changed"
    path.write_text(json.dumps(doc), encoding="utf-8")
    body = followups_page.body(store)
    rows = re.findall(r"<tr data-flag=[^>]*>.*?</tr>", body, re.S)
    examined(len(rows), "rows")
    assert len(rows) == 2
    assert "&lt;b&gt;later&lt;/b&gt;" in rows[0], "newest first, its title escaped"
    first = unescape(rows[1])
    assert title in first
    assert a.run_id in first and b.run_id in first
    assert "High" in first and "ana" in first
    #: The key that signed it, as the Settings card names it, its key id beside.
    assert re.search(rf'<span class="plain-label" data-signed-key="{key_id}"[^>]*>Your key</span>', rows[1])
    assert f'href="runs/{a.key}/follow-up"' in rows[1]
    assert f'href="runs/{a.key}/compared.html"' in rows[1] and ">Open the run</a>" in rows[1]
    assert "No baseline" in unescape(rows[0])
    assert followups_page.NONE_TITLE not in body
    heads = re.findall(r'<th scope="col">([^<]*)</th>', body)
    assert heads == ["Flag", "Run", "Priority", "Baseline", "Signed", "By", "When", "Open"]
    #: The page's own words, as the screen says them: each flag a signed record.
    assert followups_page.LEAD == (
        "Runs a person flagged at the Decide step. Each flag is a signed record, appended next to its run."
    )


def test_an_export_carries_the_page(exported, examined):
    out, files, _source = exported
    examined(1, "export")
    assert "followups.html" in files
    page = (out / "followups.html").read_text(encoding="utf-8")
    assert "<h1>Follow-ups</h1>" in page


from tests.test_export_static import exported, source  # noqa: E402,F401 - fixtures, requested by name
