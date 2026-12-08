"""A request drawn as a call tree on its origin page (`service_link.call_tree`, `origin-<run id>.html`).

1. The origin's run at the root; under each step that called another service, the run it called, nested where it was
   called, each linked to its run's page, its stage named; each run's time by its own clock (never compared across
   services).
2. Each link's onetrace-verify check, quoted as written from both sides (NOT-RUN rows too), under the words that say
   when it ran; a pair with none kept says so.
3. The gaps the record shows, drawn as gaps in the tree: a call whose head was not returned (a service that does not
   record, or a proxy that strips the header), a called run this store does not hold, an origin run it does not hold;
   and the request's runs no call here reaches, named apart.
4. The page still says what a link does not show (`service_link.NON_CLAIMS`).
"""

from __future__ import annotations

import html
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

from tests.test_format_03 import _tar

HERE = Path(__file__).resolve().parent / "format_05_link"
TWO_HOPS = HERE / "accept" / "A222-link-origin-two-hops"
RAN_AT = "2026-11-20T00:00:00+00:00"


@pytest.fixture(scope="module", autouse=True)
def _installed():
    from tests.test_checks import _require_installed

    _require_installed()


def _store(tmp_path, folders: dict[str, Path]):
    from onetrace_console.checks import run_and_record
    from onetrace_console.ingest import accept
    from onetrace_console.store import Store

    store = Store(tmp_path / "store")
    keys = {n: run_and_record(accept(_tar(f), store).run, store, ran_at=RAN_AT).key for n, f in folders.items()}
    return store, keys


def _page(store, origin: str) -> str:
    from onetrace_console import run_index, service_link

    service_link.keep_linked_checks(store)
    pages = service_link.origin_pages(run_index.build(store), RAN_AT, store=store)
    return pages[service_link.origin_href(origin)]


def _tree(page: str) -> str:
    m = re.search(r'<section data-section="call-tree".*?</section><!--call-tree-->', page, re.S)
    assert m, "the page has a call tree"
    return m.group(0)


def _text(fragment: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


class _Nodes(HTMLParser):
    """Each node's key and its parent node's key, from the nested lists."""

    def __init__(self):
        super().__init__()
        self.stack: list[str | None] = []
        self.edges: list[tuple[str | None, str]] = []

    def handle_starttag(self, tag, attrs):
        if tag != "li":
            return
        key = dict(attrs).get("data-node")
        if key:
            parent = next((k for k in reversed(self.stack) if k), None)
            self.edges.append((parent, key))
        self.stack.append(key)

    def handle_endtag(self, tag):
        if tag == "li" and self.stack:
            self.stack.pop()


def _edges(tree: str) -> list[tuple[str | None, str]]:
    p = _Nodes()
    p.feed(tree)
    return p.edges


def test_two_hops_nest_each_run_where_it_was_called(tmp_path, examined):
    folders = {"c": TWO_HOPS, **{p.name: p for p in sorted((TWO_HOPS / "linked").iterdir())}}
    store, keys = _store(tmp_path, folders)
    tree = _tree(_page(store, "vector-origin-a"))
    a, b, c = keys["vector-origin-a"], keys["vector-origin-b"], keys["c"]
    examined(3, "runs of one request")
    assert _edges(tree) == [(None, a), (a, b), (b, c)]
    for key in (a, b, c):
        assert f'href="runs/{key}/case.html"' in tree
    said = _text(tree)
    assert "at step approve_payment" in said and "at step ask" in said
    assert len(re.findall(r'data-took="[0-9]+"', tree)) == 3, "each run's time, by its own clock"


def test_each_link_s_check_is_quoted_from_both_sides_and_a_head_not_returned_is_a_gap(tmp_path, examined):
    from onetrace_console import service_link

    store, keys = _store(tmp_path, {n: HERE / n for n in ("link-desk", "link-billing")})
    page = _page(store, "link-desk")
    tree = _tree(page)
    desk, billing = keys["link-desk"], keys["link-billing"]
    assert _edges(tree) == [(None, desk), (desk, billing)]
    quoted = [html.unescape(q) for q in re.findall(r'data-check-row="quoted">([^<]*)<', tree)]
    want = [
        *(service_link.kept_rows(store, desk, billing, "from_caller") or []),
        *(service_link.kept_rows(store, desk, billing, "from_callee") or []),
    ]
    examined(len(want), "rows of the link's check")
    assert want and quoted == want
    gaps = re.findall(r'<li data-gap="([a-z-]+)">(.*?)</li>', tree, re.S)
    assert [g for g, _ in gaps] == ["head-not-returned"]
    assert "called, head not returned" in _text(gaps[0][1]) and "at step billing_call" in _text(gaps[0][1])
    assert "a gap" in _text(gaps[0][1])
    assert _text(service_link.prose(service_link.NON_CLAIMS)) in _text(page)


def test_an_origin_run_not_held_is_a_gap_and_a_run_no_call_reaches_is_named_apart(tmp_path, examined):
    store, keys = _store(tmp_path, {"link-billing": HERE / "link-billing"})
    tree = _tree(_page(store, "link-desk"))
    examined(1, "a request whose origin run is not held")
    assert _edges(tree) == []
    assert re.search(r'<li data-gap="origin-not-held">', tree)
    apart = tree.split('data-section="unreached"', 1)
    assert len(apart) == 2 and f'href="runs/{keys["link-billing"]}/case.html"' in apart[1]


def test_a_called_run_not_held_is_a_gap(tmp_path, examined):
    store, keys = _store(tmp_path, {"link-desk": HERE / "link-desk"})
    examined(1, "a caller whose callee is not held")
    from onetrace_console import run_index, service_link

    pages = service_link.origin_pages(run_index.build(store), RAN_AT, store=store)
    #: A store holding the caller alone draws no origin page (no linked run names it): the tree is drawn from its run.
    tree = service_link.call_tree(store, "link-desk")
    assert _edges(tree) == [(None, keys["link-desk"])]
    kinds = re.findall(r'<li data-gap="([a-z-]+)">', tree)
    assert kinds == ["not-held", "head-not-returned"]
    assert "link-billing" in tree and "not held in this store" in _text(tree)
    assert pages == {} or all("call-tree" in p for p in pages.values())
