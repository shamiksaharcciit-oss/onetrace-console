"""Compare with, on the run's page, in place: the run's baseline list is fetched when "Choose another run" is pressed,
as the run's page is sealed and can't hold a list that changes.

1. The console serves the list on its own (`runs/<key>/compare-with.part`): the run's "Choose a baseline" section,
   read as asked, never written.
2. The What changed card's "Choose another run" carries the list's address and an empty, hidden place for it; the
   link still opens the run's compared page at its list where nothing is fetched (a static export, a public console,
   no script).
3. A local console's content policy names the script, by its hash.
"""

from __future__ import annotations

import urllib.error
import urllib.request
from pathlib import Path

import pytest

from tests.http_limits import limit

RUNS = Path(__file__).resolve().parent / "fixtures" / "agent_framework"
NAMES = ("afwf-good", "afwf-rate-changed", "afwf-ceiling-changed")


def _get(url: str) -> tuple[int, str]:
    try:
        with urllib.request.urlopen(url, timeout=limit(30)) as r:
            return r.status, r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8")


@pytest.fixture
def served(server, tmp_path, monkeypatch):
    """A local console holding the three Agent Framework runs of one pipeline, its pages drawn."""
    from tests.test_checks import _require_installed

    _require_installed()
    from onetrace_console.checks import run_and_record
    from onetrace_console.folder_load import delivery
    from onetrace_console.ingest import accept
    from onetrace_console.serve import Handler, _render_all_pages
    from onetrace_console.store import Store

    base, root = server
    store = Store(tmp_path / "store")
    runs = [run_and_record(accept(delivery(RUNS / n), store).run, store) for n in NAMES]
    monkeypatch.setattr(Handler, "store", store)
    _render_all_pages(store, root, Handler.config)
    return base, store, runs, root


def test_the_console_serves_a_run_s_baseline_list_on_its_own(served, examined):
    base, _store, runs, _root = served
    status, body = _get(f"{base}/runs/{runs[-1].key}/compare-with.part")
    examined(1, "the list")
    assert status == 200, body[:300]
    assert 'data-section="baseline-picker"' in body and "<html" not in body.lower()
    assert _get(f"{base}/runs/{'0' * 64}/compare-with.part")[0] == 404


def test_the_run_s_page_carries_the_list_s_address_and_keeps_its_link():
    """The What changed card's "Choose another run", as the run's sealed page draws it where a run is suggested."""
    from onetrace_console.what_changed import _choose_another

    link = _choose_another()
    assert 'data-compare-with="compare-with.part"' in link
    assert 'href="compared.html#choose-baseline"' in link
    assert "data-compare-with-list hidden" in link


def test_a_local_console_s_policy_names_the_script():
    from onetrace_console.compare_with_script import COMPARE_WITH_SCRIPT
    from onetrace_console.public import _script_hash, content_security_policy

    assert _script_hash(COMPARE_WITH_SCRIPT) in content_security_policy(local=True)
    assert _script_hash(COMPARE_WITH_SCRIPT) not in content_security_policy(local=False)


def test_the_list_s_compare_buttons_get_the_compare_press():
    """The list arrives after the page's own Compare script ran: its buttons are shown and get the same request, with
    the session's CSRF token, as `compare_script` gives the page's own."""
    from onetrace_console.compare_with_script import COMPARE_WITH_SCRIPT

    assert "button[data-compare-post]" in COMPARE_WITH_SCRIPT and "bind(box)" in COMPARE_WITH_SCRIPT
    assert "X-CSRF-Token" in COMPARE_WITH_SCRIPT and "method:'POST'" in COMPARE_WITH_SCRIPT


BROWSER_PYTHON = __import__("os").environ.get("ONETRACE_BROWSER_PYTHON", "")
_PRESS = r"""
import json, sys
from playwright.sync_api import sync_playwright
url, link, script = sys.argv[1], json.loads(sys.argv[2]), json.loads(sys.argv[3])
with sync_playwright() as p:
    b = p.chromium.launch(channel="chromium")
    page = b.new_page()
    page.goto(url)
    page.evaluate("h => { const d = document.createElement('div'); d.className = 'cp'; d.innerHTML = h; document.body.prepend(d); }", link)
    #: Inline, by its exact text: the console's content policy lets it run only if it names that text's hash.
    page.add_script_tag(content=script)
    page.click("a[data-compare-with]")
    page.wait_for_selector("[data-compare-with-list]:not([hidden]) [data-section=baseline-picker]", timeout=20000)
    print("opened in place:", page.url == url)
    b.close()
"""


@pytest.mark.browser
@pytest.mark.skipif(not BROWSER_PYTHON, reason="ONETRACE_BROWSER_PYTHON names no Python with Playwright's Chromium")
def test_in_a_browser_a_press_opens_the_list_in_place(served, tmp_path, examined):
    """A press on "Choose another run" opens the run's list beside it, on the same page, under the console's own
    content policy."""
    import json
    import subprocess

    from onetrace_console.compare_with_script import COMPARE_WITH_SCRIPT
    from onetrace_console.what_changed import _choose_another

    base, _store, runs, _root = served
    link = _choose_another().split("<script>", 1)[0]
    body = COMPARE_WITH_SCRIPT.removeprefix("<script>").removesuffix("</script>")
    script = tmp_path / "press.py"
    script.write_text(_PRESS, encoding="utf-8")
    done = subprocess.run(
        [BROWSER_PYTHON, str(script), f"{base}/runs/{runs[-1].key}/compared.html", json.dumps(link), json.dumps(body)],
        capture_output=True,
        text=True,
        timeout=limit(300),
    )
    examined(1, "a press in a browser")
    assert done.returncode == 0, done.stderr[-1500:]
    assert "opened in place: True" in done.stdout


# ------------------------------------------------------------------ on Comparisons: pick a run, then its list
_PICK = r"""
import sys
from playwright.sync_api import sync_playwright
url = sys.argv[1]
with sync_playwright() as p:
    b = p.chromium.launch(channel="chromium")
    page = b.new_page()
    page.goto(url)
    sel = page.locator(".compare-row form[data-local-compare] select[name=b]").first
    values = sel.evaluate("s => [...s.options].map(o => o.value)")
    sel.select_option(values[0])
    page.wait_for_selector(".compare-row [data-compare-with-row-list]:not([hidden]) [data-section=baseline-picker]", timeout=20000)
    print("list shown for the run picked")
    b.close()
"""


def test_the_comparisons_row_carries_a_place_for_the_picked_run_s_list(served, examined):
    from onetrace_console import compare_row
    from onetrace_console.compare_with_script import COMPARE_WITH_SCRIPT

    _base, store, _runs, _root = served
    row = compare_row.section(store)
    examined(1, "the row")
    assert "data-compare-with-row-list hidden" in row and COMPARE_WITH_SCRIPT in row
    exported = compare_row.as_links(f"<main>{row}</main>")
    assert "data-compare-with-row-list" not in exported and COMPARE_WITH_SCRIPT not in exported


@pytest.mark.browser
@pytest.mark.skipif(not BROWSER_PYTHON, reason="ONETRACE_BROWSER_PYTHON names no Python with Playwright's Chromium")
def test_in_a_browser_picking_a_run_shows_its_list_under_the_row(served, tmp_path, examined):
    import subprocess

    base, _store, _runs, _root = served
    script = tmp_path / "pick.py"
    script.write_text(_PICK, encoding="utf-8")
    done = subprocess.run(
        [BROWSER_PYTHON, str(script), f"{base}/comparisons.html"], capture_output=True, text=True, timeout=limit(300)
    )
    examined(1, "a pick in a browser")
    assert done.returncode == 0, done.stderr[-1500:]
    assert "list shown for the run picked" in done.stdout
