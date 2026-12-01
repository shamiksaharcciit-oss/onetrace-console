"""The local demo's benchmarks and references, as the public demo's (`folder_load.mark_demo`).

1. The local demo, as `onetrace-console demo` loads it (`folder_load.prepare_demo`), holds a benchmark mark for each
   compared pipeline's baseline (`demo_store.BENCHMARKS`), 12 of them, and 12 references; P12's benchmark is pzz-66.
2. The local and the public builds mark the same 12 runs.
3. Screen 22, P12's page: pzz-66's row carries the "benchmark" badge beside its "Records agree" chip. Screen 24, P12's
   first run to leave the reference: a reference is drawn, made from pzz-66, and "no reference yet" is not.
4. A folder of the user's own, loaded as `onetrace-console <folder>` loads it, gains no mark and no reference.
5. A later start of the local demo marks nothing again, so a mark the user removed stays removed.
"""

from __future__ import annotations

import html
import re
import shutil

import pytest

PZZ_66 = "pzz-66-invoice-agent-good"
P12_RUNS = (
    "pzz-65-invoice-agent-permit-other-amount",
    PZZ_66,
    "pzz-67-invoice-agent-misread",
    "pzz-68-invoice-agent-fingerprint-changed",
)


def _config(folder):
    from onetrace_console import demo_store
    from onetrace_console.config import Config

    return Config(
        store_root=str(folder / "store"),
        trust_file=str(folder / demo_store.TRUST_NAME),
        sign_in={**Config().sign_in, "enabled": False},
    )


def _marked(store) -> set[str]:
    from onetrace_console.benchmarks import mark_of

    return {r.run_id for r in store.runs() if mark_of(store, r.key) is not None}


def _text(part: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", part)).split())


@pytest.fixture(scope="module")
def local_demo(tmp_path_factory):
    """The local demo's folder as its first start leaves it: built, loaded and drawn as a local console draws it."""
    from onetrace_console import demo_store
    from onetrace_console.folder_load import prepare_demo
    from onetrace_console.serve import _render_startup_pages
    from onetrace_console.store import Store
    from tests.test_checks import _require_installed

    _require_installed()
    folder = tmp_path_factory.mktemp("local-demo") / "demo"
    demo_store.build(folder)
    config = _config(folder)
    store = Store(folder / "store" / "store")
    with demo_store.allowing_examples(folder), store.reading():
        prepare_demo(folder, store, config)
    _render_startup_pages(store, folder / "store", config)
    return folder, store


def test_the_local_demo_marks_each_compared_pipeline_s_baseline_and_makes_its_reference(local_demo, examined):
    from onetrace_console import demo_store
    from onetrace_console.overview import pipelines
    from onetrace_console.verdicts import reference_record

    folder, store = local_demo
    marked = _marked(store)
    examined(len(marked), "benchmark marks")
    by_folder = {r.run_id: r.folder for r in store.runs()}
    assert len(marked) == 12, sorted(marked)
    assert {by_folder[r].rsplit("/", 1)[-1] for r in marked} == set(demo_store.BENCHMARKS)
    refs = [p for p in pipelines(store) if reference_record(p, store, compute=False) is not None]
    assert len(refs) == 12, [p.label for p in refs]
    p12 = next(p for p in pipelines(store) if p.label == "P12")
    assert PZZ_66 in {r.run_id for r in p12.runs if r.run_id in marked}


def test_the_local_and_public_builds_mark_the_same_runs(local_demo, shared_demo, examined):
    from onetrace_console.store import Store

    _folder, store = local_demo
    public = Store(shared_demo["folder"] / "store" / "store")
    examined(2, "builds")
    assert _marked(store) == _marked(public)


def test_screens_22_and_24_draw_p12_s_benchmark_and_its_reference(local_demo, examined):
    folder, store = local_demo
    pages = folder / "store" / "pages"
    key = next(r.key for r in store.runs() if r.run_id == PZZ_66)
    p12 = (pages / "pipeline-p12.html").read_text(encoding="utf-8")
    row = re.search(rf'<tr data-run="{key}".*?</tr>', p12, re.S)
    assert row, "pzz-66 is not listed on P12's page"
    assert "data-benchmark" in row.group(0) and "Records agree" in _text(row.group(0)), _text(row.group(0))
    bisect = (pages / "bisect-p12.html").read_text(encoding="utf-8")
    examined(2, "screens")
    assert 'data-section="bisect-no-reference"' not in bisect
    m = re.search(r'<[a-z]+ [^>]*data-section="bisect-reference".*?</(?:section|p|div)>', bisect, re.S)
    assert m and PZZ_66 in _text(m.group(0)), m and _text(m.group(0))


def test_a_folder_of_the_user_s_gains_no_mark_and_no_reference(local_demo, tmp_path, examined):
    from onetrace_console import demo_store
    from onetrace_console.folder_load import load_folder
    from onetrace_console.store import Store

    folder, _store = local_demo
    mine = tmp_path / "mine"
    for name in P12_RUNS:
        shutil.copytree(folder / demo_store.RUNS_DIRNAME / name, mine / name)
    store = Store(tmp_path / "store" / "store")
    config = _config(tmp_path)
    with demo_store.allowing_examples(folder), store.reading():
        loaded = load_folder(mine, store, config)
    examined(len(loaded.runs), "runs of the user's folder")
    assert len(loaded.runs) == len(P12_RUNS)
    assert _marked(store) == set()
    assert not (store.root / "references").exists() or not any((store.root / "references").iterdir())


def test_a_later_start_marks_nothing_again(tmp_path, monkeypatch, examined):
    from onetrace_console import demo_store, folder_load
    from onetrace_console.benchmarks import FOLDER
    from onetrace_console.store import Store

    store = Store(tmp_path / "store" / "store")
    calls = []
    monkeypatch.setattr(demo_store, "deliver", lambda folder, store, config: "loaded")
    monkeypatch.setattr(folder_load, "mark_demo", lambda store, loaded: calls.append(loaded))
    folder_load.prepare_demo(tmp_path, store, None)
    (store.root / FOLDER).mkdir(parents=True, exist_ok=True)
    folder_load.prepare_demo(tmp_path, store, None)
    examined(2, "starts")
    assert calls == ["loaded"]
