"""A run's baseline picker (`baseline_picker`), on its unsealed page (`compared.html`).

1. Suggestions in a fixed order: the pipeline's benchmark, then runs with the same recorded inputs (by fingerprint,
   at the first step), then, where neighbours by input are on, runs with near inputs, then earlier runs of the
   pipeline; each run once, never the run itself.
2. A run whose records don't agree is never offered; how many were left out is said.
3. Each suggestion says why it is offered, from the record.
4. On the run's unsealed page alone: no sealed page changes.
5. Each suggestion opens its comparison where one is held; on a local console a Compare press makes it, the
   suggestion as run A; a public console offers its plain form instead, the visitor's Compare by run id, with no
   script.
"""

from __future__ import annotations

import html
import re

import pytest

ORDER = ("benchmark", "same-inputs", "near-inputs", "earlier")


@pytest.fixture(scope="module")
def demo(shared_demo):
    from onetrace_console.store import Store

    return Store(shared_demo["folder"] / "store" / "store")


def _text(fragment: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def test_the_order_is_fixed_each_run_once_never_the_run_itself(demo, examined):
    from onetrace_console import baseline_picker

    seen = {k: 0 for k in ORDER}
    runs = list(demo.runs())
    for run in runs:
        found, _left = baseline_picker.suggestions(run, demo)
        kinds = [s.kind for s in found]
        assert kinds == sorted(kinds, key=ORDER.index), (run.run_id, kinds)
        keys = [s.run.key for s in found]
        assert len(keys) == len(set(keys)) and run.key not in keys, run.run_id
        for k in set(kinds):
            seen[k] += 1
    examined(len(runs), "demo runs")
    assert seen["benchmark"] and seen["same-inputs"] and seen["earlier"], seen


def test_a_run_whose_records_don_t_agree_is_never_offered_and_the_left_out_are_counted(demo, monkeypatch, examined):
    from onetrace_console import baseline_picker, records

    offered = left_total = 0
    for run in demo.runs():
        found, left = baseline_picker.suggestions(run, demo)
        for s in found:
            assert records.state(s.run, demo) == "yes", (run.run_id, s.run.run_id)
        offered += len(found)
        left_total += left
    examined(offered, "runs offered")
    assert left_total, "the demo holds runs whose records don't agree"
    run = next(r for r in demo.runs() if baseline_picker.suggestions(r, demo)[1])
    said = _text(baseline_picker.section(run, demo, public=False))
    assert f"{baseline_picker.suggestions(run, demo)[1]} " in said and baseline_picker.LEFT_WORDS in said


def test_each_suggestion_says_why_from_the_record(demo, examined):
    from onetrace_console import baseline_picker
    from onetrace_console.benchmarks import mark_of

    seen = 0
    for run in demo.runs():
        for s in baseline_picker.suggestions(run, demo)[0]:
            assert s.reason, (run.run_id, s.kind)
            if s.kind == "benchmark":
                assert mark_of(demo, s.run.key) is not None
            seen += 1
    examined(seen, "suggestions")
    run = next(r for r in demo.runs() if any(s.kind == "benchmark" for s in baseline_picker.suggestions(r, demo)[0]))
    said = _text(baseline_picker.section(run, demo, public=False))
    assert baseline_picker.WHY["benchmark"] in said and baseline_picker.ORDER_NOTE in said


def test_near_inputs_only_where_neighbours_give_them_after_the_same_inputs(demo, monkeypatch, examined):
    from onetrace_console import baseline_picker

    run = next(r for r in demo.runs() if baseline_picker.suggestions(r, demo)[0])
    others = [r for r in demo.runs() if r.key != run.key and baseline_picker._holds(r, demo)]
    near = others[-1]
    monkeypatch.setattr(baseline_picker, "_near", lambda r, store: [(near, "load", "doc.txt")])
    kinds = [(s.kind, s.run.key) for s in baseline_picker.suggestions(run, demo)[0]]
    examined(1, "a run with neighbours on")
    assert any(k == "near-inputs" for k, _ in kinds) or any(key == near.key for _, key in kinds)
    monkeypatch.setattr(baseline_picker, "_near", lambda r, store: [])
    assert "near-inputs" not in [s.kind for s in baseline_picker.suggestions(run, demo)[0]]


def test_on_the_run_s_unsealed_page_alone(shared_demo, examined):
    from onetrace_console import sealed

    folder = shared_demo["folder"] / "store"
    compared = sorted(folder.rglob(f"runs/*/{sealed.COMPARED}"))
    examined(len(compared), "unsealed run pages")
    assert compared and all('data-section="baseline-picker"' in p.read_text("utf-8") for p in compared)
    for name in sealed.RUN_PAGES:
        for p in sorted(folder.rglob(f"runs/*/{name}"))[:30]:
            assert 'data-section="baseline-picker"' not in p.read_text("utf-8"), p


def test_a_held_comparison_opens_a_local_console_presses_a_public_one_offers_its_plain_form(demo, examined):
    from onetrace_console import baseline_picker

    run = next(r for r in demo.runs() if baseline_picker.suggestions(r, demo)[0])
    local = baseline_picker.section(run, demo, public=False)
    public = baseline_picker.section(run, demo, public=True)
    examined(2, "consoles")
    for s in baseline_picker.suggestions(run, demo)[0]:
        held = baseline_picker._held(demo, s.run.key, run.key)
        if held is not None:
            assert f'href="../../diff/{held.key}.html"' in local and f'href="../../diff/{held.key}.html"' in public
        else:
            assert f'data-compare-post="/compare?a={s.run.key}&amp;b={run.key}"' in local
            assert f'<input type="hidden" name="a" value="{html.escape(s.run.run_id)}">' in public
    assert "data-compare-post" not in public and "<script" not in public
