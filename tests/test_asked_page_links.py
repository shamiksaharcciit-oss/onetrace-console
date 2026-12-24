"""Every link on a page the console draws when it is asked for leads somewhere (`serve._do_get`, `roles`).

The pages drawn ahead are files, and `test_every_drawn_page_is_routed` follows the links on each. A page drawn as it is
asked for is never a file, so that sweep never read one: a run's Flag for follow-up page linked its "Runs" crumb to
`/runs.html`, a file only a static export writes, and a served console answered 404.

So a local console serving a copy of the shared demo is asked for one of each kind of page it draws as asked, in the
states that change its links: a run with a decision and an open flag and one with neither, the Runs page with filters
and without, a search with an answer and without, and so on. Each `href`, and each `GET` form sent with the fields the
page gives it, must be answered, and not with 404; a fragment must name an element of the page it leads to. The kinds
are read from the role table: a kind neither drawn ahead nor asked for here fails by name.
"""

from __future__ import annotations

import re
import time
from dataclasses import replace
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, unquote, urlencode, urljoin, urlsplit

import pytest

from onetrace_console import roles
from tests.conftest import demo_copy, serving

BROWSER = {"Accept": "text/html"}
#: The GET rows that answer something other than a page drawn as asked, each with what it answers.
NOT_PAGES = {
    r"^v1/folder$": "the watched folder's state, as JSON",
    r"^explain/state$": "a press's state, as JSON",
    r"^runs/[0-9a-f]{64}/record\.tar$": "a run's record, as a tar",
    r"^memory-flags/[0-9a-f]{64}\.json$": "a run's memory-flags file, the Memory tab's download, as JSON",
    #: Asked for one growth request, by a person holding its workflow's approver role: the demo holds no workflow, so
    #: it is asked for, drawn and answered in tests/test_screen_b.py (its one form posts to /growth/answer; it links nowhere).
    r"^growth/[a-z0-9][a-z0-9-]{0,63}/requests/[^/]+$": "screen B, a growth request's page (tests/test_screen_b.py)",
}
#: The authorization extension's pages, drawn ahead where it is on; a console of this release refuses to start with it.
EXTENSION = r"^policy"


class Page(HTMLParser):
    """A page's links, its `GET` forms as a browser sends them untouched, and its elements' names."""

    def __init__(self, text: str):
        super().__init__(convert_charrefs=True)
        self.links: list[str] = []
        self.names: set[str] = set()
        self._form: tuple[str, list[tuple[str, str]]] | None = None
        self._select: list | None = None
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        self.names |= {a[k] for k in ("id", "name") if a.get(k) and (k == "id" or tag == "a")}
        if "href" in a:
            self.links.append(a["href"])
        if tag == "form":
            self._form = (a.get("action", ""), []) if a.get("method", "get").lower() == "get" else None
        elif self._form is None or "disabled" in a:
            return
        elif tag == "input" and a.get("name"):
            if a.get("type") not in ("radio", "checkbox") or "checked" in a:
                self._form[1].append((a["name"], a.get("value", "")))
        elif tag == "select":
            self._select = [a.get("name", ""), None]
        elif tag == "option" and self._select is not None and (self._select[1] is None or "selected" in a):
            self._select[1] = a.get("value", "")

    def handle_endtag(self, tag):
        if tag == "select" and self._select is not None and self._form is not None:
            if self._select[0] and self._select[1] is not None:
                self._form[1].append((self._select[0], self._select[1]))
            self._select = None
        elif tag == "form" and self._form is not None:
            action, fields = self._form
            self.links.append(action.partition("?")[0] + "?" + urlencode(fields))
            self._form = None


class Asked:
    """A served console, each address asked of it once."""

    def __init__(self, base: str, headers: dict | None = None):
        self.base, self.headers = base, {**BROWSER, **(headers or {})}
        self.answers: dict[str, tuple[int, str, str]] = {}
        self.parsed: dict[str, Page] = {}

    def get(self, url: str) -> tuple[int, str, str]:
        from tests.test_signin_flow import _get

        if url not in self.answers:
            status, body, headers, _ = _get(self.base, url, headers=self.headers)
            kind = str(headers.get("Content-Type", ""))
            self.answers[url] = (
                status,
                body.decode("utf-8") if kind.startswith("text/html") else "",
                str(headers.get("Location", "")),
            )
        return self.answers[url]

    def page(self, url: str) -> Page:
        if url not in self.parsed:
            self.parsed[url] = Page(self.get(url)[1])
        return self.parsed[url]

    def dead(self, url: str, expect: int = 200) -> tuple[int, list[str]]:
        """How many links the page at `url` holds, and each that leads nowhere, named with the page and the answer."""
        status, text, _ = self.get(url)
        assert status == expect and text, f"{url} is answered {status}, not a page"
        followed, out = 0, []
        for link in dict.fromkeys(self.page(url).links):
            to = urlsplit(urljoin(self.base + url, link))
            if f"{to.scheme}://{to.netloc}" != self.base:
                continue  # another site's
            followed += 1
            at = quote(to.path, safe="/%:@!$&'()*+,;=~-._") + (f"?{to.query}" if to.query else "")
            #: A fragment alone is the page's own, as it was answered.
            got = self.get(url if link.startswith("#") else at)
            hops = 0
            while got[0] in (301, 302, 303, 307, 308) and hops < 5:
                at, hops = urljoin(at, got[2]), hops + 1
                got = self.get(at)
            if not link.startswith("#") and (got[0] == 404 or got[0] >= 500):
                out.append(f"{url}: the link {link!r} is answered {got[0]}")
            elif to.fragment and unquote(to.fragment) not in self.page(url if link.startswith("#") else at).names:
                out.append(f"{url}: the link {link!r} names no element of the page it leads to")
        return followed, out


@pytest.fixture(scope="module")
def demo(shared_demo, tmp_path_factory):
    """A local console over a copy of the shared demo: one run decided and flagged, one with neither."""
    from onetrace_console import decisions, follow_up
    from onetrace_console.serve import Handler, _render_all_pages, _render_diff_page
    from onetrace_console.store import Store

    root = tmp_path_factory.mktemp("asked")
    copy = demo_copy(shared_demo, root / "demo") / "store"
    names = ("store_root", "store", "config", "access_log")
    saved = {n: getattr(Handler, n, None) for n in names}
    try:
        with serving(root) as (base, _empty):
            Handler.store_root, Handler.store = copy, Store(copy / "store")
            store = Handler.store
            held = sorted((r for r in store.runs() if decisions.baseline(r, store)), key=lambda r: r.run_id)
            marked, plain = held[0], held[1]
            #: The shared demo is drawn for a public console: the pages over all runs and the comparisons, which the
            #: links name places on, are drawn again as a local console draws them.
            _render_all_pages(store, copy, Handler.config)
            for comparison in store.comparisons():
                _render_diff_page(comparison, store, copy, config=Handler.config)
            decisions.decide(store, marked, "close-out", decided_by="ana")
            for title in ("Read again", "Closed since"):
                follow_up.add(store, marked, {"title": title, "priority": "high", "note": "n"}, by="ana")
            follow_up.close(store, marked, 2, "read", by="ana")
            yield base, copy, marked, plain
    finally:
        for n, v in saved.items():
            setattr(Handler, n, v)


def asked_pages(root: Path, marked, plain) -> dict[str, list[str]]:
    """Each kind of page drawn as asked, by its row in the role table, and the addresses asked for it."""
    from onetrace_console import field_pages, noise_pages
    from onetrace_console.serve import Handler

    label = "P1"
    p = label.lower()
    pipeline = noise_pages.pipeline_by_label(Handler.store, label)
    step, output = field_pages.wheres(pipeline, Handler.store)[0]
    both = (marked.key, plain.key)
    a, b = (r.run_id for r in pipeline.runs[:2])
    #: A field a step's own page links to the runs with the same value.
    same = next(
        f"/runs/{f.parent.name}/{unescape(m.group(1))}"
        for r in sorted(Handler.store.runs(), key=lambda r: r.run_id)
        for f in sorted((root / "pages" / "runs" / r.key).glob("stage-*.html"))
        if (m := re.search(r'href="(same-value\?[^"]+)"', f.read_text(encoding="utf-8")))
    )
    field = {"where": f"{step}|{output}", "path": "a", "condition": "equals", "value": "1"}
    return {
        r"^runs/[0-9a-f]{64}/decide$": [f"/runs/{k}/decide" for k in both],
        r"^runs/[0-9a-f]{64}/follow-up$": [f"/runs/{k}/follow-up" for k in both],
        r"^runs/[0-9a-f]{64}/same-value$": [same, f"/runs/{plain.key}/same-value"],
        r"^pipelines/p[0-9]+/noise$": [f"/pipelines/{p}/noise"],
        r"^pipelines/p[0-9]+/fields$": [f"/pipelines/{p}/fields", f"/pipelines/{p}/fields?" + urlencode(field)],
        r"^runs$": [
            "/runs",
            "/runs?page=2",
            "/runs?verdict=FAIL",
            "/runs?q=nothing-named-so",
            f"/runs?pipeline={label}",
            "/runs?" + urlencode({"pipeline": label, "a": a, "b": b}),
        ],
        r"^search$": ["/search", "/search?q=verdict:FAIL", "/search?q=first_diff:any:setting", "/search?q=nothing-so"],
        r"^bisect$": [f"/bisect?p={label}", f"/bisect?p={label}&after=2020-01-01T00:00:00Z"],
        r"^settings\.html$": ["/settings.html"],
        r"^explain/setup$": ["/explain/setup"],
        r"^neighbours/setup$": ["/neighbours/setup"],
        r"^forwarding/setup$": ["/forwarding/setup"],
        r"^model-tokenizers$": ["/model-tokenizers"],
        r"^admin/people$": ["/admin/people"],
        r"^admin/teams$": ["/admin/teams"],
        r"^admin/tenants$": ["/admin/tenants"],
        r"^admin/audit$": ["/admin/audit"],
        r"^jump$": ["/jump", "/jump?q=p", "/jump?q=nothing-named-so"],
        r"^shortcuts$": ["/shortcuts"],
        r"^followups\.html$": ["/followups.html"],
    }


def withheld(root: Path, line: str) -> bool:
    """A known one: Explain's setup page links each comparison's `#explain`, and where a pair's step-by-step verdicts
    are withheld from What changed, the explanation panel is on its Proof page instead."""
    m = re.fullmatch(r"/explain/setup: the link '/diff/([0-9a-f]{64})\.html#explain' names no element .*", line)
    if m is None:
        return False
    what, proof = ((root / "pages" / "diff" / f"{m.group(1)}{x}.html").read_text("utf-8") for x in ("", "-proof"))
    return "step-by-step verdicts are not shown on this view" in what and "explain" in Page(proof).names


def test_every_link_on_a_page_drawn_as_asked_is_answered(demo, examined):
    base, root, marked, plain = demo
    console = Asked(base)
    followed, dead = 0, []
    for urls in asked_pages(root, marked, plain).values():
        for url in urls:
            n, out = console.dead(url)
            assert n, f"{url} holds no link"
            followed, dead = followed + n, dead + out
    examined(followed, "links on the pages drawn as asked")
    dead = [line for line in dead if not withheld(root, line)]
    assert not dead, f"{len(dead)} dead links:\n" + "\n".join(dead)


def test_every_link_on_an_error_page_and_the_sign_in_page_is_answered(demo, monkeypatch, examined):
    from onetrace_console import admin_pages
    from onetrace_console.serve import Handler
    from onetrace_console.sessions import SessionStore

    base, _root, _marked, _plain = demo

    def fails(*_a, **_k):
        raise RuntimeError("planted")

    got = [Asked(base).dead("/no-such-page.html", 404)]
    with monkeypatch.context() as m:
        m.setattr(admin_pages, "page", fails)
        got.append(Asked(base).dead("/admin/audit", 500))
    monkeypatch.setattr(Handler, "config", replace(Handler.config, sign_in={**Handler.config.sign_in, "enabled": True}))
    monkeypatch.setattr(
        Handler, "session_store", SessionStore(idle_timeout_seconds=1800, absolute_timeout_seconds=43200)
    )
    #: No request for a page is answered 401 or 405: with no session it is sent to the sign-in page.
    got.append(Asked(base).dead("/signin"))
    s = Handler.session_store.create("ana", role="viewer", display_name="ana", expires_at=time.time() + 600)
    got.append(Asked(base, {"Cookie": f"onetrace_session={s.session_id}"}).dead("/admin/audit", 403))
    examined(sum(n for n, _ in got), "links on the error pages and the sign-in page")
    assert all(n for n, _ in got), got
    dead = [line for _, out in got for line in out]
    assert not dead, "\n".join(dead)


def test_every_kind_of_page_the_role_table_names_is_drawn_ahead_or_asked_here(demo, examined):
    _base, root, marked, plain = demo
    pages = root / "pages"
    ahead = [p.relative_to(pages).as_posix() for p in pages.rglob("*.html")]
    asked = asked_pages(root, marked, plain)
    rows = [p for p in roles._VIEWER_GET_PATTERNS if not p.pattern.startswith(EXTENSION)]
    examined(len(rows), "kinds of page in the role table")
    missed = [
        p.pattern
        for p in rows
        if p.pattern not in asked and p.pattern not in NOT_PAGES and not any(p.match(rel) for rel in ahead)
    ]
    assert not missed, f"kinds of page neither drawn ahead nor asked for here: {missed}"
    for row, urls in asked.items():
        assert all(re.match(row, urlsplit(u).path.lstrip("/")) for u in urls), (row, urls)


def test_sabotage_a_dead_link_a_dead_form_and_a_dead_fragment_are_each_named(demo, monkeypatch, examined):
    from onetrace_console import jump_to

    base, _root, _marked, _plain = demo
    real = jump_to.shortcuts_page()
    planted = (
        '<a href="../runs.html">Runs</a><a href="/runs#no-such-place">Runs</a><a href="#nor-here">Here</a>'
        '<form method="get" action="/no-such-form"><input name="q" value="a b"></form>'
    )
    monkeypatch.setattr(jump_to, "shortcuts_page", lambda: real.replace("</main>", planted + "</main>", 1))
    _n, out = Asked(base).dead("/shortcuts")
    examined(len(out), "planted links")
    assert out == [
        "/shortcuts: the link '../runs.html' is answered 404",
        "/shortcuts: the link '/runs#no-such-place' names no element of the page it leads to",
        "/shortcuts: the link '#nor-here' names no element of the page it leads to",
        "/shortcuts: the link '/no-such-form?q=a+b' is answered 404",
    ]
