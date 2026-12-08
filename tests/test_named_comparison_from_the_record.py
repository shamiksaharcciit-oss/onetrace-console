"""The comparison a page names is chosen from the record, never by when the comparisons were made.

Each stored comparison keeps `ran_at`, the moment it was made, to the second. A page that names one comparison of a
run (the model-call page's "first output-token divergence against", the graph's marks and the header's chip, the
Overview's "Vs baseline", the trail's first step) once took the newest by that moment, a tie going to the lower
comparison key: a hash of the runs as recorded, timestamps included. Two builds of the same store could then name
different runs, by the build machine's speed alone.

Here the capture store's two comparisons (pz-59 with pz-61, and with pz-63) are planted in four ways: each made
first, a second before the other, and both in the same second, listed either way round. Every page that names a
comparison names the same run in all four; pz-59's model-call pages are the same, but for the times they show.
"""

from __future__ import annotations

import re
from dataclasses import replace

import pytest

from onetrace_console.demo_store import captures

RUNS = ("pz-59-agent-capture-baseline", "pz-61-agent-capture-row-changed", "pz-63-agent-capture-batch-off")
EARLY, LATE = "2026-12-03T01:57:15+00:00", "2026-12-03T01:57:16+00:00"
GENERATED = "2026-12-03T02:00:00+00:00"
#: (the run the first listed comparison is made with, its ran_at, the other's ran_at)
PLANTED = {
    "pz-61 made first": ("pz-61", EARLY, LATE),
    "pz-63 made first": ("pz-63", EARLY, LATE),
    "same second, pz-61 listed first": ("pz-61", EARLY, EARLY),
    "same second, pz-63 listed first": ("pz-63", EARLY, EARLY),
}
_TIME = re.compile(r"<time\b[^>]*>.*?</time>", re.S)


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    from onetrace_console.folder_load import build_public
    from onetrace_console.store import Store

    folder = tmp_path_factory.mktemp("named-comparison") / "built"
    build_public(folder, builder=captures)
    return Store(folder / "store" / "store")


def _runs(store) -> dict:
    by_id = {r.run_id: r for r in store.runs()}
    return {name: by_id[name] for name in RUNS}


def _planted(store, first: str, first_at: str, other_at: str) -> tuple:
    held = store.__class__.comparisons(store)
    assert len(held) == 2, [(c.run_a, c.run_b) for c in held]
    ids = {r.key: r.run_id for r in store.runs()}
    one = next(c for c in held if ids[c.run_b].startswith(first + "-"))
    two = next(c for c in held if c is not one)
    return (replace(one, ran_at=first_at), replace(two, ran_at=other_at))


def _named(store, monkeypatch) -> dict:
    """What every page that names one comparison names, for each planting: {planting: {what: the run it names}}."""
    from onetrace_console import what_changed
    from onetrace_console.overview import vs_baseline
    from onetrace_console.pages import latest_as_candidate, render_execution

    runs = _runs(store)
    ids = {r.key: r.run_id for r in store.runs()}
    seen = {}
    for label, (first, first_at, other_at) in PLANTED.items():
        planted = _planted(store, first, first_at, other_at)
        monkeypatch.setattr(store, "comparisons", lambda planted=planted: planted)
        got = {}
        for name, run in runs.items():
            n = what_changed.named(run, store, public=True)
            got[f"{name}: the comparison its pages name"] = n and (ids[n.run_a], ids[n.run_b])
            d = latest_as_candidate(run, store)
            got[f"{name}: the comparison its graph and header are marked from"] = d and (ids[d.run_a], ids[d.run_b])
            got[f"{name}: Vs baseline"] = vs_baseline(run, store)
        pages = render_execution(runs[RUNS[0]], store, generated_at=GENERATED).pages
        calls = {k: _TIME.sub("<time/>", v) for k, v in pages.items() if k.startswith("call-")}
        assert calls, sorted(pages)
        for k, v in calls.items():
            m = re.search(r"first output-token divergence against\s*(?:<[^>]+>\s*)*([^<]+)", v)
            got[f"pz-59's {k}: divergence against"] = m.group(1).strip() if m else None
        got["pz-59's model-call pages, times aside"] = calls
        seen[label] = got
        monkeypatch.undo()
    return seen


def test_every_page_names_the_same_comparison_however_the_comparisons_were_made(store, monkeypatch, examined):
    seen = _named(store, monkeypatch)
    first = next(iter(seen.values()))
    examined(len(seen) * len(first), "a comparison a page names, under one planting")
    #: pz-59's call page names a run at all, so the check below compares something.
    assert any(v for k, v in first.items() if k.endswith("divergence against")), first
    for label, got in seen.items():
        differs = sorted(k for k in got if got[k] != first[k])
        assert not differs, (label, {k: (first[k], got[k]) for k in differs if "times aside" not in k}, differs)


def test_sabotage_a_choice_by_when_the_comparison_was_made_is_seen(store, monkeypatch, examined):
    """The check above, on a picker that takes the newest comparison as it once did: it is told apart."""
    from onetrace_console import model_call_pages

    real = model_call_pages.pairs

    def by_time(run, store, *args):
        got = real(run, store, *args)
        return sorted(got, key=lambda p: p.comparison.ran_at, reverse=True)

    monkeypatch.setattr(model_call_pages, "pairs", by_time)
    seen = _named(store, monkeypatch.__class__())
    examined(len(seen), "plantings, with the picker by time")
    first = next(iter(seen.values()))
    assert any(got != first for got in seen.values()), "a choice by when the comparison was made went unseen"
