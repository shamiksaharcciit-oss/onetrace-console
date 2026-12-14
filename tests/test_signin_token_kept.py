"""The sign-in form on screen stays good whatever else the browser asks for.

A browser asks for a page's icon by itself, a person opens the sign-in page in a second tab, or types a wrong password
in one of them. None of that may replace the CSRF token of a form already shown, or of a session already open:

1. Loading the sign-in page again keeps a token this console made for a form; anything else the cookie holds, malformed
   or foreign (another console's, an altered one, an ended session's), is replaced. The check on the form's submission is unchanged: no cookie, no field, or two that differ, is refused.
2. Signed in, loading the sign-in page leaves the session's own token in place: actions and sign-out still work.
3. The icon addresses a browser asks for unprompted are answered 404, never with the way to the sign-in page, and the
   sign-in pages name the console's icon.
4. In a full Chromium (Playwright's Chromium, named by ONETRACE_BROWSER_PYTHON; skipped elsewhere): load, wait, sign in.
   Not the headless shell, which never asks for an icon; the test fails where the browser asked for none.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import subprocess

import pytest

from onetrace_console import device_cookie, signin
from onetrace_console.serve import Handler
from onetrace_console.sessions import SessionStore
from tests.test_roles_enforcement import roles_enabled  # noqa: F401 - the fixture
from tests.test_signin_flow import _cookie_value, _get, _post, signin_enabled  # noqa: F401 - the fixture

BROWSER_PYTHON = os.environ.get("ONETRACE_BROWSER_PYTHON", "")
RIGHT, WRONG = "correct+horse+battery+staple", "wrong"
ICONS = (
    "/favicon.ico",
    "/apple-touch-icon.png",
    "/apple-touch-icon-precomposed.png",
    "/apple-touch-icon-120x120.png",
    "/apple-touch-icon-120x120-precomposed.png",
)


class Browser:
    """The cookies of one browser, kept as its answers set them."""

    def __init__(self, base):
        self.base, self.jar = base, {}

    def _keep(self, answer):
        status, body, headers, _ = answer
        for name in ("onetrace_csrf", "onetrace_session"):
            value = _cookie_value(headers.get("Set-Cookie"), name)
            if value:
                self.jar[name] = value
        return status, body, headers

    def _cookies(self):
        return {"Cookie": "; ".join(f"{k}={v}" for k, v in self.jar.items())} if self.jar else {}

    def get(self, path):
        """As a browser does: an answer that leads to the sign-in page is followed there."""
        status, body, headers = self._keep(_get(self.base, path, headers=self._cookies()))
        if status == 303 and headers.get("Location") == "/signin":
            self._keep(_get(self.base, "/signin", headers=self._cookies()))
        return status, body, headers

    def form(self):
        status, body, _ = self.get("/signin")
        assert status == 200
        return _field(body)

    def send(self, token, password=RIGHT):
        sent = f"username=alice&password={password}&csrf_token={token}".encode()
        kind = {"Content-Type": "application/x-www-form-urlencoded"}
        return self._keep(_post(self.base, "/signin", sent, headers=self._cookies() | kind))

    def sign_out(self, token):
        return self._keep(_post(self.base, "/signout", b"", headers=self._cookies() | {"X-CSRF-Token": token}))


def _field(body: bytes) -> str:
    return re.search(rb'name="csrf_token" value="([^"]+)"', body).group(1).decode()


def test_the_first_of_two_loads_still_signs_in(signin_enabled, examined):  # noqa: F811
    b = Browser(signin_enabled)
    first, second = b.form(), b.form()
    examined(2, "loads of the sign-in page")
    assert first == second
    assert b.send(first)[0] == 303


def test_a_wrong_password_in_one_tab_leaves_the_other_tab_s_form_good(signin_enabled, examined):  # noqa: F811
    b = Browser(signin_enabled)
    here, there = b.form(), b.form()
    status, body, _ = b.send(here, WRONG)
    examined(3, "forms: two tabs, and the one shown again")
    assert status == 401 and _field(body) == b.jar["onetrace_csrf"]
    assert b.send(there)[0] == 303


def test_the_form_shown_at_the_limit_leaves_the_other_tab_s_form_good(signin_enabled, monkeypatch, examined):  # noqa: F811
    from onetrace_console import rate_limit

    b = Browser(signin_enabled)
    here, there = b.form(), b.form()
    with monkeypatch.context() as m:
        from onetrace_console.serve import SIGNIN_LIMIT_WORDS

        m.setattr(rate_limit, "account_refusal", lambda *a: next(iter(SIGNIN_LIMIT_WORDS)))
        status, body, _ = b.send(here)
    examined(2, "forms")
    assert status == 429 and _field(body) == b.jar["onetrace_csrf"]
    assert b.send(there)[0] == 303


def test_signed_in_the_sign_in_page_leaves_the_session_s_token(signin_enabled, examined):  # noqa: F811
    b = Browser(signin_enabled)
    assert b.send(b.form())[0] == 303
    token = b.jar["onetrace_csrf"]
    b.form()
    examined(1, "a sign-out after the sign-in page was opened again")
    assert b.jar["onetrace_csrf"] == token
    assert b.sign_out(token)[0] == 303


def test_signed_in_with_another_token_the_sign_in_page_gives_the_session_s_back(signin_enabled, examined):  # noqa: F811
    """A browser whose token an earlier version replaced: one load of the sign-in page puts it right."""
    b = Browser(signin_enabled)
    assert b.send(b.form())[0] == 303
    token, b.jar["onetrace_csrf"] = b.jar["onetrace_csrf"], secrets.token_urlsafe(32)
    assert b.sign_out(token)[0] == 403
    b.form()
    examined(1, "a session whose token was replaced")
    assert b.jar["onetrace_csrf"] == token and b.sign_out(token)[0] == 303


@pytest.mark.parametrize("held", ["x", "a" * 42, "a" * 44, "a" * 42 + "!", "a" * 400])
def test_a_value_that_is_no_token_of_ours_is_replaced(signin_enabled, held, examined):  # noqa: F811
    b = Browser(signin_enabled)
    b.jar["onetrace_csrf"] = held
    token = b.form()
    examined(1, "a cookie that is no token")
    assert token != held and b.jar["onetrace_csrf"] == token
    assert b.send(token)[0] == 303


def _altered(token: str, at: int) -> str:
    return token[:at] + ("A" if token[at] != "A" else "B") + token[at:][1:]


def _replaced(b: Browser, held: str) -> None:
    b.jar["onetrace_csrf"] = held
    token = b.form()
    assert token != held and b.jar["onetrace_csrf"] == token
    assert b.send(held)[0] == 403
    assert b.send(token)[0] == 303


def test_a_well_formed_token_this_console_never_made_is_replaced(signin_enabled, examined):  # noqa: F811
    b = Browser(signin_enabled)
    ours = b.form()
    examined(4, "foreign tokens")
    for held in (secrets.token_urlsafe(32), "A" * len(ours), _altered(ours, 0), _altered(ours, len(ours) // 2 + 4)):
        _replaced(Browser(signin_enabled), held)


def test_a_token_made_under_another_key_is_replaced(signin_enabled, examined):  # noqa: F811
    """Another console's token, or this one's from before its key was rotated."""
    accounts = Handler.account_store.root
    device_cookie.create_key(accounts)
    held = Browser(signin_enabled).form()
    device_cookie.rotate_key(accounts)
    examined(1, "a token of another key")
    _replaced(Browser(signin_enabled), held)


def test_an_ended_session_s_token_is_replaced(signin_enabled, examined):  # noqa: F811
    b = Browser(signin_enabled)
    assert b.send(b.form())[0] == 303
    held = b.jar["onetrace_csrf"]
    Handler.session_store = SessionStore(idle_timeout_seconds=1800, absolute_timeout_seconds=43200)
    examined(1, "an ended session's token")
    _replaced(b, held)


def test_a_token_another_replica_made_is_kept(signin_enabled, monkeypatch, examined):  # noqa: F811
    """Replicas share the accounts, and the key beside them; what a process holds by itself they don't."""
    device_cookie.create_key(Handler.account_store.root)
    b = Browser(signin_enabled)
    here = b.form()
    monkeypatch.setattr(signin, "_PROCESS_KEY", secrets.token_bytes(32), raising=False)
    examined(1, "a token of another process")
    assert b.form() == here and b.send(here)[0] == 303


def test_two_browsers_never_share_a_token_and_the_check_still_refuses(signin_enabled, examined):  # noqa: F811
    one, two = Browser(signin_enabled), Browser(signin_enabled)
    a, b = one.form(), two.form()
    examined(3, "refusals: another browser's token, no cookie, no field")
    assert a != b
    assert one.send(b)[0] == 403
    assert Browser(signin_enabled).send(a)[0] == 403
    assert one.send("")[0] == 403


def test_signing_in_gives_a_token_the_form_never_held(signin_enabled, examined):  # noqa: F811
    b = Browser(signin_enabled)
    before = b.form()
    assert b.send(before)[0] == 303
    examined(1, "the session's token")
    assert b.jar["onetrace_csrf"] != before


@pytest.mark.parametrize("path", ICONS)
def test_an_icon_asked_for_unprompted_is_not_the_sign_in_page(roles_enabled, path, examined):  # noqa: F811
    base, _token = roles_enabled
    b = Browser(base)
    token = b.form()
    status, _body, headers = b.get(path)
    examined(1, path)
    assert status == 404 and "Location" not in headers and "Set-Cookie" not in headers
    assert b.jar["onetrace_csrf"] == token


def test_every_sign_in_page_names_the_console_s_icon(examined):
    link = '<link rel="icon" href="/static/favicon.svg" type="image/svg+xml">'
    pages = (
        signin.render_signin_page(csrf_token="t"),
        signin.render_oidc_signin_page("/"),
        signin.render_oidc_refused_page("why"),
        signin.render_signed_in_page("/"),
        signin.render_signed_out_page(None),
    )
    examined(len(pages), "pages")
    assert all(p.split("</head>")[0].count(link) == 1 for p in pages)


#: `channel="chromium"` is the full browser in its new headless mode; without it Playwright starts the headless shell.
SCRIPT = r"""
import json, sys
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(channel="chromium")
    page = b.new_context().new_page()
    page.goto(sys.argv[1] + "/signin")
    page.wait_for_timeout(2500)
    page.fill("input[name=username]", "alice")
    page.fill("input[name=password]", "correct horse battery staple")
    with page.expect_response(lambda r: r.request.method == "POST") as got:
        page.keyboard.press("Enter")
    print(json.dumps({"status": got.value.status, "version": b.version}))
    b.close()
"""


@pytest.mark.browser
@pytest.mark.skipif(
    not BROWSER_PYTHON, reason="ONETRACE_BROWSER_PYTHON names no Python with Playwright's Chromium (the gate sets it)"
)
@pytest.mark.parametrize("icon", ["/static/favicon.svg", "/favicon.ico"])
def test_a_full_browser_signs_in_from_one_load(roles_enabled, icon, tmp_path, monkeypatch, examined):  # noqa: F811
    """With the page as it is, and with its icon link taken out, where the browser asks for /favicon.ico."""
    base, _token = roles_enabled
    if icon == "/favicon.ico":
        framed = signin._frame
        monkeypatch.setattr(signin, "_frame", lambda *a: re.sub(r'<link rel="icon"[^>]*>', "", framed(*a)))
    script = tmp_path / "signin.py"
    script.write_text(SCRIPT, encoding="utf-8")
    at = base.replace("127.0.0.1", "localhost")
    done = subprocess.run([BROWSER_PYTHON, str(script), at], capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stderr[-3000:]
    asked = [f"{e['method']} {e['path']} {e['status']}" for e in Handler.access_log.read_all_entries()]
    examined(len(asked), "requests")
    assert any(a.startswith(f"GET {icon} ") for a in asked), f"the browser asked for no icon: {asked}"
    assert json.loads(done.stdout)["status"] == 303, asked
