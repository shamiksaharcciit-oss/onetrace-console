"""The explain look check presses Mark as benchmark on a page whose Benchmark section the press updates in place.

A run's sealed What changed page is never drawn again (`sealed`): a press there opens the run's unsealed page
(`benchmark_script`), so a status line waited for on the sealed page is never said. The check presses on the run's
unsealed page, `compared.html`, which carries the section, its button and its script.
"""

from __future__ import annotations

import re

from tests.export_tree import tool


def _pressed_page() -> str:
    source = tool("explain_look_check.py").read_text(encoding="utf-8")
    found = re.findall(r'/runs/\{[^}]*\}/([a-z]+\.html)", "benchmark-in-place"', source)
    assert len(found) == 1, found
    return found[0]


def test_the_check_presses_mark_as_benchmark_where_the_section_is_updated_in_place(tmp_path, examined):
    from onetrace_console import serve
    from onetrace_console.benchmark_script import BENCHMARK_SCRIPT
    from onetrace_console.config import Config
    from onetrace_console.serve import _local_config
    from onetrace_console.store import Store
    from tests.test_checks import _require_installed
    from tests.test_expectations_after import _stored

    page = _pressed_page()
    #: The script's own rule for a page it leaves on a press, instead of updating it.
    leaves = re.search(r"if\(/(.*?)/\.test\(location\.pathname\)\)\{location\.href=", BENCHMARK_SCRIPT)
    assert leaves, "the benchmark script names the page a press leaves"
    examined(1, "page the check presses on")
    assert not re.search(leaves.group(1), f"/runs/k/{page}"), page

    _require_installed()
    store = Store(tmp_path / "store")
    holds = _stored(store, "calibrate-holds")
    serve._render_startup_pages(store, tmp_path, _local_config(Config()))
    drawn = (tmp_path / "pages" / "runs" / holds.key / page).read_text(encoding="utf-8")
    section = re.search(r'<section data-section="benchmark"[^>]*>.*?</section>', drawn, re.S)
    assert section, page
    assert "data-benchmark-post" in section.group(0) and BENCHMARK_SCRIPT in section.group(0)
