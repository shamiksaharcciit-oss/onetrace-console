"""A request drawn across services (`service_link.across_services`, on its `origin-<run id>.html`): a lane a service,
each its runs in the order they arrived, and each link from a caller's step to the run it called, said as checked
where onetrace-verify, given both runs' folders, finds them match, as stated where the caller isn't held or the pair
isn't checked, and not drawn where the check FAILs. Only what the records hold."""

from __future__ import annotations

import re

from tests.test_service_link import HERE, RAN_AT, TWO_HOPS, _store
from tests.test_step_kinds import _text


def _page(store) -> str:
    from onetrace_console import run_index, service_link

    pages = service_link.origin_pages(run_index.build(store), RAN_AT, store=store)
    (page,) = pages.values()
    return page


def test_two_services_each_a_lane_and_their_link_checked(tmp_path, examined):
    from onetrace_console import service_link

    store, keys = _store(tmp_path, {n: HERE / n for n in ("link-desk", "link-billing")})
    service_link.keep_linked_checks(store)
    page = _page(store)
    lanes = re.findall(r'<div class="lane" data-lane="([^"]+)">', page)
    examined(len(lanes), "lanes")
    assert len(lanes) == 2
    rows = re.findall(r'<tr data-link-said="([^"]+)">(.*?)</tr>', page, re.S)
    assert len(rows) == 1
    said, row = rows[0]
    assert said == "checked" and service_link.LINK_CHECKED in _text(row)
    assert f"runs/{keys['link-desk']}/case.html" in row and f"runs/{keys['link-billing']}/case.html" in row
    assert "billing_call" in _text(row)


def test_two_hops_each_link_said_and_a_caller_not_held_as_stated(tmp_path, examined):
    from onetrace_console import run_index, service_link

    folders = {"c": TWO_HOPS, **{p.name: p for p in sorted((TWO_HOPS / "linked").iterdir())}}
    store, keys = _store(tmp_path, folders)
    page = _page(store)
    said = re.findall(r'<tr data-link-said="([^"]+)">', page)
    examined(len(said), "links")
    assert len(said) == len(keys) - 1 and set(said) <= {"checked", "as stated"}

    #: The callee alone: its link names a caller this store does not hold.
    alone, _ = _store(tmp_path / "alone", {"billing": HERE / "link-billing"})
    pages = service_link.origin_pages(run_index.build(alone), RAN_AT, store=alone)
    assert list(pages) == ["origin-link-desk.html"]
    assert service_link.LINK_NOT_HELD in _text(pages["origin-link-desk.html"])


def test_without_the_store_the_origin_page_is_as_before(tmp_path):
    from onetrace_console import run_index, service_link

    store, _ = _store(tmp_path, {n: HERE / n for n in ("link-desk", "link-billing")})
    (page,) = service_link.origin_pages(run_index.build(store), RAN_AT).values()
    assert 'data-section="across-services"' not in page


def test_a_link_s_cells_break_a_word_only_where_it_can_t_fit():
    """A step's name, `price_quote`, broke in the middle at 1280 px: the links' cells break a word only where the word
    can't fit its cell."""
    from onetrace_console.service_link import ACROSS_CSS

    (rule,) = [ln for ln in ACROSS_CSS.splitlines() if " td{" in ln]
    assert "overflow-wrap:break-word" in rule and "anywhere" not in rule
