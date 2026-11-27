"""A comparison's "Model identity", where it reads "could not compare" (`compare_view.model_identity_html`): it says
why in one line, in the comparator's own words read from the two records each time, and links both runs' model calls
at that step to their Compare pages, so a model-call record is never named without a way to it. P10's pair,
pz-51-agent-baseline against pz-53-agent-amount-changed, from the demo.
"""

from __future__ import annotations

import re
from types import SimpleNamespace

import pytest

from tests.test_compare_view import _comparison, _demo_page

A, B = "pz-51-agent-baseline", "pz-53-agent-amount-changed"


@pytest.fixture(scope="module")
def demo(shared_demo):
    from onetrace_console.store import Store

    return shared_demo, Store(shared_demo["folder"] / "store" / "store")


def _model_row(page: str) -> str:
    here = re.search(r'<aside class="changed-here".*?</aside>', page, re.S)
    assert here, "no What changed here"
    row = re.search(r"<dt>Model identity</dt><dd>(.*?)</dd>", here.group(0), re.S)
    assert row, here.group(0)
    return row.group(1)


def _text(html: str) -> str:
    import html as h

    return re.sub(r"\s+", " ", h.unescape(re.sub(r"<[^>]+>", " ", html))).strip()


def test_could_not_compare_says_why_in_the_comparator_s_words_and_links_both_calls(demo, examined):
    from onetrace_console import model_call_compare

    shared, store = demo
    page = _demo_page(shared, A, B)
    row = _model_row(page)
    assert _text(row).startswith("could not compare"), row
    comparison = _comparison(store, A, B)
    stage = re.search(r'data-section="changed-here".*?<code>([^<]+)</code>', page, re.S)
    results = model_call_compare.compared(comparison, store, "agent_step")
    reasons = list(dict.fromkeys(str(r) for res in results for r in res.reasons)) or None
    said = re.search(r"<p data-model-reason>(.*?)</p>", row, re.S)
    examined(1, "the pair's Model identity row")
    assert said, row
    if reasons:
        assert all(r in _text(said.group(1)) for r in reasons), (reasons, said.group(1))
    links = re.findall(r'<a href="\.\./runs/([0-9a-f]{64})/(call-[0-9-]+)-compare\.html" data-model-call-compare', row)
    keys = {comparison.run_a, comparison.run_b}
    assert {k for k, _ in links} == keys, (links, keys)
    pages = shared["folder"] / "store" / "pages" / "runs"
    assert all((pages / k / f"{stem}-compare.html").is_file() for k, stem in links), links
    assert stage is not None


def test_the_reason_is_each_case_s_own_never_fixed_text(monkeypatch):
    from onetrace_console import compare_view, model_call_compare

    step = SimpleNamespace(stage="s", a={"index": "1", "receipt": {}}, b={"index": "1", "receipt": {}})
    monkeypatch.setattr(compare_view, "model_identity", lambda *a: compare_view.MODEL_NOT_COMPARED)
    comparison = SimpleNamespace(run_a="a" * 64, run_b="b" * 64)
    for reasons in (["fingerprint 'logits' not observed"], ["call.kind differs", "different inputs"]):
        monkeypatch.setattr(
            model_call_compare,
            "compared",
            lambda *a, r=reasons: [SimpleNamespace(result="could not compare", reasons=r)],
        )
        drawn = _text(compare_view.model_identity_html(step, comparison, None))
        assert all(r in drawn for r in reasons), (reasons, drawn)
