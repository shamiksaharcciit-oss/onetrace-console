"""Every page the console can draw is served to a signed-in viewer, investigator and admin, or refused for that role by
name: none is answered "no such route" (`roles`, `serve._enforce_role`).

The route table is a closed list of page shapes. A page drawn with no pattern in it was answered "no such route" to
everyone signed in, while a console with sign-in off served it. So, on a console signed in through Entra ID (a fake
tenant), serving the shared demo's store with every page drawn, a session of each role asks for:
1. every page the console drew, under its pages folder;
2. every link found on every one of those pages, resolved from the page it is on (this console's own paths only);
3. every route `serve.py` registers for a GET (`test_entra_routes.route_literals`, those with a GET row or served
   before the role check).
A drawn page and a link are each served (200, or a redirect for a link) or refused for the role in the refusal's own
words (403). A registered route may answer as its own parameters say (a 400, a 404 of its own), but never "no such
route" and never a 5xx. Anything else fails the test, naming the page, the role and the answer.
"""

from __future__ import annotations

import re
import shutil
import threading
import time
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import pytest

from onetrace_console import roles
from tests.fake_entra import CLIENT, TENANT

ROLES = ("viewer", "investigator", "admin")
REFUSED = b"this credential does not grant the required role"
NO_ROUTE = b"no such route"
SERVE = Path(roles.__file__).with_name("serve.py")
#: Registered routes a signed-in console does not serve, by design, each with its reason. A public console has no
#: sign-in, so its routes are not a signed-in console's.
NOT_A_SIGNED_IN_CONSOLE_S = {
    "/robots.txt": "served by a public console only (roles.SERVED_BEFORE_ROLES's note): what search engines may crawl",
}


@pytest.fixture(scope="module")
def demo_console(shared_demo, tmp_path_factory):
    """The shared demo's store, its pages drawn, served with sign-in through a fake Entra tenant."""
    from http.server import ThreadingHTTPServer

    from onetrace_console.access_log import AccessLog
    from onetrace_console.config import Config
    from onetrace_console.serve import Handler
    from onetrace_console.sessions import SessionStore
    from onetrace_console.store import Store

    #: The demo build's own store root, its pages as the build drew them (every run's pages among them), copied whole.
    root = tmp_path_factory.mktemp("routed") / "data"
    shutil.copytree(shared_demo["folder"] / "store", root)
    names = ("store_root", "store", "config", "access_log", "session_store")
    saved = {n: getattr(Handler, n, None) for n in names}
    Handler.store_root, Handler.store = root, Store(root / "store")
    Handler.config = Config(sign_in={**Config().sign_in, "enabled": False})
    Handler.access_log = AccessLog(root / "access_log", max_segment_bytes=Handler.config.access_log_max_segment_bytes)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    Handler.config = Config(
        sign_in={
            "enabled": True,
            "method": "oidc",
            "public_url": base,
            "insecure_cookie_for_local_dev": True,
            "oidc": {"tenant_id": TENANT, "client_id": CLIENT, "client_secret_env": "X", "session_max_hours": 8},
        }
    )
    Handler.session_store = SessionStore(idle_timeout_seconds=1800, absolute_timeout_seconds=43200)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield base, root / "pages"
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)
        for n, v in saved.items():
            setattr(Handler, n, v)


def _session(role: str) -> dict[str, str]:
    from onetrace_console.serve import Handler

    oid = {"viewer": "1", "investigator": "2", "admin": "3"}[role] * 8 + "-0000-0000-0000-000000000000"
    s = Handler.session_store.create(f"{TENANT}/{oid}", role=role, display_name=role, expires_at=time.time() + 600)
    return {"Cookie": f"onetrace_session={s.session_id}; onetrace_csrf={s.csrf_token}"}


def drawn_pages(pages: Path) -> list[str]:
    return sorted("/" + p.relative_to(pages).as_posix() for p in pages.rglob("*.html"))


def links_on(pages: Path, drawn: list[str]) -> list[str]:
    """Every link on every drawn page to one of this console's own paths, resolved from its page, without its
    fragment."""
    found: set[str] = set()
    for url in drawn:
        text = (pages / url.lstrip("/")).read_text(encoding="utf-8", errors="replace")
        for href in re.findall(r'<a\b[^>]*\bhref="([^"]+)"', text):
            href = href.replace("&amp;", "&")
            if href.startswith(("#", "mailto:", "tel:")) or re.match(r"[a-z][a-z0-9+.-]*:|//", href, re.I):
                continue
            parts = urlsplit(urljoin(url, href))
            found.add(parts.path + (f"?{parts.query}" if parts.query else ""))
    return sorted(found - set(drawn))


def registered_routes() -> list[str]:
    """Every path `serve.py` compares a GET with that has a GET row, or is served before the role check."""
    from tests.test_entra_routes import route_literals

    out = []
    for lit in sorted(route_literals(SERVE.read_text(encoding="utf-8"))):
        url = lit if lit.startswith("/") else "/" + lit
        rel = None if lit.startswith("/") else lit
        if url in NOT_A_SIGNED_IN_CONSOLE_S:
            continue
        if lit in roles.SERVED_BEFORE_ROLES:
            out.append(url)
            continue
        try:
            roles.required_role("GET", url, rel_for_get=rel, oidc=True)
        except roles.NoRouteTableEntry:
            continue
        out.append(url)
    return out


def problems(base: str, role: str, paths: list[str], *, kind: str) -> list[str]:
    """Each path, asked as a GET by a session of `role`, that is neither served nor refused for the role by name."""
    from tests.test_signin_flow import _get

    headers = _session(role)
    out = []
    for path in paths:
        status, body, _h, _ = _get(base, path, headers=headers)
        if NO_ROUTE in body[:200] or status >= 500:
            out.append(f"{kind} {path} as {role}: {status} {body[:60]!r}")
        elif kind == "route":
            continue
        elif status == 403 and REFUSED in body:
            continue
        elif status == 200 or (kind == "link" and status in (301, 302, 303, 307, 308)):
            continue
        else:
            out.append(f"{kind} {path} as {role}: {status} {body[:60]!r}")
    return out


def _kind(path: str) -> str:
    k = re.sub(r"[0-9a-f]{64}", "<key>", path)
    return re.sub(r"call-[0-9]+(-[0-9]+)*", "call-<n>", re.sub(r"[0-9a-f]{16}\.html", "<id>.html", k))


@pytest.mark.parametrize("role", ROLES)
def test_every_page_the_console_can_draw_is_served_or_refused_by_name_for_each_role(demo_console, role, examined):
    base, pages = demo_console
    drawn = drawn_pages(pages)
    links = links_on(pages, drawn)
    routes = registered_routes()
    found = problems(base, role, drawn, kind="drawn")
    found += problems(base, role, links, kind="link")
    found += problems(base, role, routes, kind="route")
    examined(len(drawn) + len(links) + len(routes), f"pages, links and routes asked as {role}")
    assert drawn and links and len(routes) >= 15, (len(drawn), len(links), len(routes))
    kinds: dict[str, int] = {}
    for f in found:
        kinds[_kind(f.split(" as ")[0])] = kinds.get(_kind(f.split(" as ")[0]), 0) + 1
    assert not found, (
        f"{len(found)} not served nor refused by name, by kind: {sorted(kinds.items())}; first: {found[:3]}"
    )


def test_the_five_kinds_once_unrouted_are_among_the_pages_asked(demo_console, examined):
    """The pages a signed-in viewer was refused as no route: each kind is drawn in the demo, so the test above asks it."""
    _base, pages = demo_console
    drawn = drawn_pages(pages)
    shapes = {
        "a run's Memory page": r"^/runs/[0-9a-f]{64}/memory\.html$",
        "a run's model-call page": r"^/runs/[0-9a-f]{64}/call-[0-9]+",
        "an incident's own page": r"^/incidents/i-",
        "a pipeline's Memory tab": r"^/pipeline-p[0-9]+-memory\.html$",
        "a request's origin page": r"^/origin-",
    }
    examined(len(shapes), "kinds")
    for what, shape in shapes.items():
        assert any(re.search(shape, p) for p in drawn), what


def test_sabotage_a_drawn_page_with_no_route_fails_by_name(demo_console, monkeypatch, examined):
    base, pages = demo_console
    memory = [p for p in drawn_pages(pages) if p.endswith("/memory.html")][:2]
    kept = tuple(p for p in roles._VIEWER_GET_PATTERNS if "memory" not in p.pattern)
    monkeypatch.setattr(roles, "_VIEWER_GET_PATTERNS", kept)
    found = problems(base, "viewer", memory, kind="drawn")
    examined(len(memory), "Memory pages with their pattern taken out")
    assert memory and len(found) == len(memory) and all("no such route" in f for f in found), found
