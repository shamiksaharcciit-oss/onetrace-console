"""1.1's known issue, deciding with local accounts: the Decide page offered every choice to a viewer, then refused the
press. Local accounts are viewers, and only the admin role decides (`roles`: POST /decide is admin's). The page now
asks the console's own role table before it draws: a person who can't decide sees Close out and Benchmark as needing
the admin role, with no press, and a line saying so; Flag for follow-up, a viewer's own, stays. A console without
sign-in, and an admin, see the choices as before. The press itself is refused as it was.
"""

from __future__ import annotations

import http.client
from html import unescape
from types import SimpleNamespace
from urllib.parse import urlsplit

from onetrace_console.config import Config
from tests.test_decide import _page, _run, served  # noqa: F401 - a fixture, requested by name
from tests.test_roles_enforcement import _sign_in, roles_enabled  # noqa: F401 - a fixture, requested by name


def _get_as(base: str, path: str, cookie: str) -> tuple[int, str]:
    u = urlsplit(base)
    conn = http.client.HTTPConnection(u.hostname, u.port, timeout=60)
    conn.request("GET", path, headers={"Cookie": f"onetrace_session={cookie}"})
    r = conn.getresponse()
    body = r.read().decode("utf-8", "replace")
    conn.close()
    return r.status, body


def test_a_viewer_is_not_offered_what_only_an_admin_can_press(served, roles_enabled, examined):
    from onetrace_console import decisions

    base, store, _ = served
    run = _run(store, "pzz-67")
    cookie, _csrf = _sign_in(base)
    status, page = _get_as(base, f"/runs/{run.key}/decide", cookie)
    examined(1, "Decide page as a local viewer")
    assert status == 200, page[:300]
    assert 'data-decide="close-out"' not in page and 'data-decide="benchmark"' not in page, "a press is offered"
    assert 'data-decide-choice="close-out" data-state="admin-only"' in page
    assert 'data-decide-choice="flag"' in page and 'href="follow-up"' in page
    assert decisions.NOT_ADMIN in unescape(page)


def test_without_sign_in_the_choices_are_offered_as_before(served, examined):
    from onetrace_console import decisions

    base, store, _ = served
    run = _run(store, "pzz-66")
    status, page = _page(f"{base}/runs/{run.key}/decide")
    examined(1, "Decide page, no sign-in")
    assert status == 200
    assert 'data-decide="close-out"' in page and 'data-decide="benchmark"' in page
    assert 'data-state="admin-only"' not in page and decisions.NOT_ADMIN not in unescape(page)


def test_the_page_asks_the_same_role_table_the_press_does(examined):
    """The page's question is the press's: admin (Entra ID) may, viewer and investigator may not, no sign-in may."""
    from onetrace_console.serve import Handler

    def asked(enabled: bool, role: str | None, oidc: bool) -> bool:
        sign_in = {**Config().sign_in, "enabled": enabled, **({"method": "oidc"} if oidc else {})}
        return Handler._may(SimpleNamespace(config=Config(sign_in=sign_in), _request_role=role), "POST", "/decide")

    examined(6, "roles")
    assert asked(False, None, False) is True
    assert asked(True, "viewer", False) is False
    assert asked(True, None, False) is False
    assert asked(True, "admin", True) is True
    assert asked(True, "investigator", True) is False
    assert asked(True, "viewer", True) is False
