"""P12's step detail, Spans (screen 07): the demo's invoice agent gets app spans as P10 and P3 have them.

The prototype's Spans tab on pzz-67's recall_vendor draws the run's span, invoice-agent.run, with recall_vendor under
it and the store's get and the cache's miss under that; propose_payment holds the hosted model's HTTP call. They are
example data, from the demo's trace file, which says so, and onetrace checks none of them.
1. The build writes an app export for every P12 run, labelled, its run span named invoice-agent.run.
2. pzz-67's recall_vendor page shows the tree joined by the recorded trace context: recall_vendor, then
   kv.get vendor-notes and cache.miss under it, with the file's label and the lines on what onetrace does not check.
3. Its propose_payment page shows POST /v1/chat/completions under propose_payment, as an HTTP call.
"""

from __future__ import annotations

import html
import json
import re

import pytest

from onetrace_console.demo_store import app_traces


def _text(page: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", page)).split())


@pytest.fixture(scope="module")
def demo(shared_demo):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    return folder, {r.run_id: r for r in store.runs()}


def _app_spans(doc: dict) -> list[dict]:
    service = {"key": "service.name", "value": {"stringValue": app_traces.SERVICE}}
    found = [rs for rs in doc["resourceSpans"] if service in rs["resource"]["attributes"]]
    return [sp for rs in found for ss in rs["scopeSpans"] for sp in ss["spans"]], found


def _step_section(folder, run, stage: str) -> str:
    for p in sorted((folder / "store" / "pages" / "runs" / run.key).glob("stage-*.html")):
        page = p.read_text(encoding="utf-8")
        if re.search(rf'<span class="mono">{re.escape(stage)}</span>', page):
            return re.search(r'<section data-section="span-tree".*?</section>', page, re.S).group(0)
    raise AssertionError(f"no step page for {stage}")


def _rows(section: str) -> list[tuple[int, str, str]]:
    """Each span row: its depth, what it is, and the span's name."""
    return [
        (int(d), what, html.unescape(name))
        for d, what, name in re.findall(
            r'<tr data-span="[0-9a-f]{16}" data-depth="([0-9]+)" data-what="([^"]*)"[^>]*><td[^>]*>'
            r"(?:<span class=\"indent\"[^>]*>[^<]*</span>)?<code>([^<]*)</code>",
            section,
        )
    ]


def test_the_build_bundles_labelled_app_traces_for_p12(demo, examined):
    folder, _runs = demo
    docs = {
        p.stem: json.loads(p.read_bytes())
        for p in sorted((folder / "runs" / "traces").glob("pzz-*.json"))
        if "invoice-agent" in p.stem
    }
    examined(len(docs), "P12 trace files")
    assert docs
    for name, doc in docs.items():
        spans, found = _app_spans(doc)
        assert len(found) == 1, name
        assert {"key": "demo.note", "value": {"stringValue": app_traces.NOTE}} in found[0]["resource"]["attributes"]
        assert [sp["name"] for sp in spans if not sp["parentSpanId"]] == ["invoice-agent.run"], name


def test_pzz_67_s_recall_vendor_shows_the_store_s_get_and_the_cache_s_miss(demo, examined):
    from onetrace_console import span_tree

    folder, runs = demo
    section = _step_section(folder, runs["pzz-67-invoice-agent-misread"], "recall_vendor")
    rows = _rows(section)
    examined(len(rows), "span rows on pzz-67's recall_vendor")
    assert 'data-span-tree="joined"' in section
    names = [(d, n) for d, _w, n in rows]
    assert (1, "recall_vendor") in names, names
    assert names.index((2, "kv.get vendor-notes")) < names.index((2, "cache.miss")), names
    assert span_tree.LABELLED.format(note=app_traces.NOTE) in _text(section)
    for line in span_tree.NON_CLAIMS:
        assert line in _text(section)
    assert "<a " not in section


def test_pzz_67_s_propose_payment_holds_the_model_s_http_call(demo, examined):
    folder, runs = demo
    section = _step_section(folder, runs["pzz-67-invoice-agent-misread"], "propose_payment")
    rows = _rows(section)
    examined(len(rows), "span rows on pzz-67's propose_payment")
    assert (1, "span", "propose_payment") in rows, rows
    assert (2, "HTTP call", "POST /v1/chat/completions") in rows, rows
