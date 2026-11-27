"""Incidents' "Later runs that may be affected": an incident on a run lists the later runs that read a value equal to one it wrote, hop by
hop to the default (`incident_pages._may_be_affected`, `memory_lineage.downstream`).

1. P12's run broken on purpose (`pzz-65`, an incident: it contradicts its record) wrote the vendor's note that P12's
   three later runs read: its incident page lists each once, at hop 1, linked to the step that read it.
2. An incident on a run that wrote no store has no such section.
3. A run reached at more than one hop is listed once, at its nearest (a planted diamond).
"""

from __future__ import annotations

import html
import re

import pytest


@pytest.fixture(scope="module")
def demo(shared_demo):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    return folder / "store" / "pages", store, {r.run_id: r for r in store.runs()}


def _incident_page(pages, store, run_id: str) -> str:
    from onetrace_console import incidents
    from onetrace_console.incident_pages import incident_href

    runs = {r.key: r.run_id for r in store.runs()}
    [inc] = [i for i in incidents.derive(store) if i.subject_kind == "run" and runs.get(i.subject) == run_id]
    return (pages / incident_href(inc)).read_text(encoding="utf-8")


def test_the_run_broken_on_purpose_lists_the_three_later_runs_once(demo, examined):
    pages, store, runs = demo
    page = _incident_page(pages, store, "pzz-65-invoice-agent-permit-other-amount")
    section = re.search(r'<section data-section="may-be-affected">(.*?)</section>', page, re.S)
    assert section, "no Later runs that may be affected"
    items = re.findall(r'<li data-affected-run="([0-9a-f]{64})" data-hop="(\d)">(.*?)</li>', section.group(1), re.S)
    examined(len(items), "runs listed")
    want = {
        runs[r].key
        for r in (
            "pzz-66-invoice-agent-good",
            "pzz-67-invoice-agent-misread",
            "pzz-68-invoice-agent-fingerprint-changed",
        )
    }
    assert {k for k, hop, _ in items if hop == "1"} == want, items
    assert len([k for k, _h, _ in items]) == len({k for k, _h, _ in items}), "a run listed twice"
    for key, _hop, body in items:
        assert re.search(rf'href="\.\./runs/{key}/stage-\d+\.html"', body), body
    text = html.unescape(re.sub(r"<[^>]+>", " ", section.group(1)))
    assert "equality of recorded values, not a cause" in text and "poison" not in text.lower()


def test_an_incident_on_a_run_that_wrote_no_store_has_no_such_section(demo, examined):
    pages, store, _runs = demo
    page = _incident_page(pages, store, "p1-14-candidate-set3-byte-changed")
    examined(1, "incident page")
    assert 'data-section="may-be-affected"' not in page


def test_a_run_reached_at_two_hops_is_listed_once_at_its_nearest(examined):
    from onetrace_console import memory_lineage as ml

    def run(key: str, at: str, reads=(), writes=()) -> dict:
        step = {"index": "1", "name": "s"}
        step["state_reads"] = [{"store": "kv", "key_digest": k, "digest": d, "recorded": at} for k, d in reads]
        step["state_writes"] = [{"store": "kv", "key_digest": k, "digest": d, "recorded": at} for k, d in writes]
        return {"key": key, "run_id": key, "steps": [step]}

    #: a writes x; b reads x and writes y; c reads x and y: c is one hop from a, and two through b.
    index = {
        "runs": [
            run("a", "2026-01-01T00:00:00Z", writes=[("kx", "x")]),
            run("b", "2026-01-01T00:01:00Z", reads=[("kx", "x")], writes=[("ky", "y")]),
            run("c", "2026-01-01T00:02:00Z", reads=[("kx", "x"), ("ky", "y")]),
        ]
    }
    levels = ml.downstream(index, "a", 2)
    examined(len(levels), "hops")
    assert [sorted({f[2]["key"] for f in level}) for level in levels] == [["b", "c"]]
