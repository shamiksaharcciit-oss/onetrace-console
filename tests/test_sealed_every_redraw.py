"""Every path that draws a run's pages again leaves each sealed page byte-identical (`sealed`): its change reaches only
the run's pages that aren't sealed, and its sealed pages say "As at sealing" and link to them.

The paths, as `serve` takes them: start-up; a run delivered while neighbours are on (every run drawn again, as the
folder watch does too); a comparison stored (its candidate's pages); neighbours turned on and turned off (every run);
a benchmark marked (every run of the pipeline); an expectations file checked (the run); a tokenizer added or removed
(every run). Each is driven here by the state change its handler makes and the drawing it then asks for.
"""

from __future__ import annotations

import pytest

PATHS = (
    "start-up",
    "run delivered with neighbours on",
    "comparison stored",
    "neighbours turned on",
    "neighbours turned off",
    "benchmark marked",
    "expectations checked",
    "tokenizer added",
)


#: A run's sealed pages (`sealed.RUN_PAGES`).
RUN_PAGES = ("answer.html", "case.html", "proof.html")


def _sealed(root) -> dict[str, bytes]:
    pages = root / "pages"
    return {
        p.relative_to(pages).as_posix(): p.read_bytes()
        for p in sorted((pages / "runs").glob("*/*.html"))
        if p.name in RUN_PAGES
    }


@pytest.mark.parametrize("path", PATHS)
def test_each_path_that_draws_run_pages_again_leaves_sealed_pages_as_they_were(path, tmp_path, examined):
    from onetrace_console import benchmarks, expectations_after, serve
    from onetrace_console.compare import compare
    from onetrace_console.config import Config
    from onetrace_console.serve import _local_config
    from onetrace_console.store import Store
    from tests.test_checks import FIXED_RAN_AT, _require_installed
    from tests.test_expectations_after import FILE, _stored

    _require_installed()
    store = Store(tmp_path / "store")
    config = _local_config(Config())
    holds, fails = _stored(store, "calibrate-holds"), _stored(store, "calibrate-fails")
    serve._render_startup_pages(store, tmp_path, config)
    before = _sealed(tmp_path)
    examined(len(before), "sealed pages")
    assert len(before) == 6, sorted(before)
    runs = list(store.runs())
    if path == "start-up":
        serve._render_startup_pages(store, tmp_path, config)
    elif path in ("run delivered with neighbours on", "neighbours turned on", "neighbours turned off"):
        serve._render_neighbour_pages(store, tmp_path, config)
    elif path == "comparison stored":
        compare(holds, fails, store, ran_at=FIXED_RAN_AT)
        serve._render_run_pages(store.get_run(fails.key), store, tmp_path, config)
        serve._render_all_pages(store, tmp_path, config)
    elif path == "benchmark marked":
        benchmarks.mark(store, store.get_run(holds.key), who="a person")
        for run in runs:
            serve._render_run_pages(run, store, tmp_path, config)
    elif path == "expectations checked":
        expectations_after.check(store, store.get_run(holds.key), str(FILE), folder=str(FILE.parent))
        serve._render_run_pages(store.get_run(holds.key), store, tmp_path, config)
    elif path == "tokenizer added":
        for run in runs:
            serve._render_run_pages(run, store, tmp_path, config)
    after = _sealed(tmp_path)
    assert {rel: after[rel] == data for rel, data in before.items()} == dict.fromkeys(before, True), path
    #: The change reaches the run's unsealed page.
    for run in runs:
        assert (tmp_path / "pages" / "runs" / run.key / "compared.html").is_file()
    if path == "benchmark marked":
        now = (tmp_path / "pages" / "runs" / holds.key / "compared.html").read_text(encoding="utf-8")
        assert 'data-as-at-now="benchmark"' in now and "data-benchmark-post" in now
