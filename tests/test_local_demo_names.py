"""The local demo names its pipelines as the public build does, from the one source (`demo_store.PIPELINE_NAMES`).

1. The local demo, as `onetrace-console demo` loads and draws it, names each of its pipelines by its builder's name:
   P12's page is "P12 · invoice agent", and a run's page reads "P12 · invoice agent" in its breadcrumb.
2. The local and the public builds name the same pipelines alike, page for page.
3. A folder of the user's own, holding the same runs, is not the demo's build: its pipelines keep "P12" alone.
"""

from __future__ import annotations

import html
import re
import shutil

import pytest

PZZ_67 = "pzz-67-invoice-agent-misread"
P12_RUNS = (
    "pzz-65-invoice-agent-permit-other-amount",
    "pzz-66-invoice-agent-good",
    PZZ_67,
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


def _text(part: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", part)).split())


def _h1(page: str) -> str:
    m = re.search(r"<h1>(.*?)</h1>", page, re.S)
    assert m, page[:200]
    return _text(m.group(1))


@pytest.fixture(scope="module")
def local_demo(tmp_path_factory):
    """The local demo's folder as its first start leaves it: built, loaded and drawn as a local console draws it."""
    from onetrace_console import demo_store
    from onetrace_console.folder_load import prepare_demo
    from onetrace_console.serve import _render_startup_pages
    from onetrace_console.store import Store
    from tests.test_checks import _require_installed

    _require_installed()
    folder = tmp_path_factory.mktemp("local-demo-names") / "demo"
    demo_store.build(folder)
    config = _config(folder)
    store = Store(folder / "store" / "store")
    with demo_store.allowing_examples(folder), store.reading():
        prepare_demo(folder, store, config)
    _render_startup_pages(store, folder / "store", config)
    return folder, store


def test_the_local_demo_names_p12_as_the_builder_does(local_demo, examined):
    from onetrace_console import demo_store

    folder, store = local_demo
    pages = folder / "store" / "pages"
    p12 = (pages / "pipeline-p12.html").read_text(encoding="utf-8")
    key = next(r.key for r in store.runs() if r.run_id == PZZ_67)
    case = (pages / "runs" / key / "case.html").read_text(encoding="utf-8")
    examined(2, "pages of P12")
    name = demo_store.PIPELINE_NAMES["p12"]
    assert _h1(p12) == f"P12 · {name}" == "P12 · invoice agent", _h1(p12)
    assert "P12 · invoice agent" in _text(case), "the run's breadcrumb names its pipeline alone"


def test_the_local_and_public_builds_name_the_same_pipelines_alike(local_demo, shared_demo, examined):
    folder, _store = local_demo
    local, public = folder / "store" / "pages", shared_demo["folder"] / "store" / "pages"
    names = sorted(p.name for p in public.glob("pipeline-p*.html") if re.fullmatch(r"pipeline-p\d+\.html", p.name))
    examined(len(names), "pipeline pages")
    assert len(names) >= 12, names
    for name in names:
        theirs = _h1((public / name).read_text(encoding="utf-8"))
        ours = _h1((local / name).read_text(encoding="utf-8"))
        assert ours == theirs, (name, ours, theirs)
    assert any(" · " in _h1((local / n).read_text(encoding="utf-8")) for n in names)


def test_a_folder_of_the_user_s_keeps_p12_alone(local_demo, tmp_path, examined):
    from onetrace_console import demo_store
    from onetrace_console.folder_load import load_folder
    from onetrace_console.serve import _render_startup_pages
    from onetrace_console.store import Store

    folder, _store = local_demo
    mine = tmp_path / "mine"
    for name in P12_RUNS:
        shutil.copytree(folder / demo_store.RUNS_DIRNAME / name, mine / name)
    store = Store(tmp_path / "store" / "store")
    config = _config(tmp_path)
    with demo_store.allowing_examples(folder), store.reading():
        load_folder(mine, store, config)
    _render_startup_pages(store, tmp_path / "store", config)
    pages = sorted((tmp_path / "store" / "pages").glob("pipeline-p*.html"))
    pages = [p for p in pages if re.fullmatch(r"pipeline-p\d+\.html", p.name)]
    examined(len(pages), "the user's pipeline pages")
    assert pages
    for p in pages:
        assert re.fullmatch(r"P\d+", _h1(p.read_text(encoding="utf-8"))), (p.name, _h1(p.read_text(encoding="utf-8")))
