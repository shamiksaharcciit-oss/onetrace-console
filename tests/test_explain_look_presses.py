"""The explain look check presses Mark as benchmark on a page whose Benchmark section the press updates in place.

A run's sealed What changed page is never drawn again (`sealed`): a press there opens the run's unsealed page
(`benchmark_script`), so a status line waited for on the sealed page is never said. The check presses on the run's
unsealed page, `compared.html`, which carries the section, its button and its script.
"""

from __future__ import annotations

import os
import re

import pytest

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


def test_the_check_opens_the_folds_around_what_it_presses(tmp_path, examined):
    """The Benchmark section sits, closed, under "The run's full record" on the run's unsealed page (`full_record`): a
    press waited for a button no one could see. The check opens every fold around what it presses, then presses."""
    from onetrace_console import serve
    from onetrace_console.config import Config
    from onetrace_console.serve import _local_config
    from onetrace_console.store import Store
    from tests.test_checks import _require_installed
    from tests.test_expectations_after import _stored

    source = tool("explain_look_check.py").read_text(encoding="utf-8")
    presses = re.findall(r"page\.click\(", source)
    opens = re.findall(r"page\.evaluate\(OPEN_FOLDS, ", source)
    examined(len(presses), "presses in the check")
    assert presses and len(opens) == len(presses), (len(presses), len(opens))
    for m in re.finditer(r"page\.click\(", source):
        before = source[max(0, m.start() - 300) : m.start()]
        assert "page.evaluate(OPEN_FOLDS, " in before, source[m.start() - 120 : m.start() + 60]

    _require_installed()
    store = Store(tmp_path / "store")
    holds = _stored(store, "calibrate-holds")
    serve._render_startup_pages(store, tmp_path, _local_config(Config()))
    drawn = (tmp_path / "pages" / "runs" / holds.key / _pressed_page()).read_text(encoding="utf-8")
    at = drawn.index('<section data-section="benchmark"')
    #: The fold around it, as the page draws it: an open <details> before the section, not closed before it.
    assert drawn.rfind("<details", 0, at) > drawn.rfind("</details>", 0, at), "the section is not inside a fold"


BROWSER = r"""
import json, sys
from playwright.sync_api import sync_playwright
open_folds, html = sys.argv[1], sys.argv[2]
out = {}
with sync_playwright() as p:
    b = p.chromium.launch()
    for with_open in (False, True):
        page = b.new_page()
        page.set_content(html)
        sel = "section[data-section=benchmark] button[data-benchmark-post]"
        if with_open:
            page.evaluate(open_folds, sel)
        try:
            page.click(sel, timeout=3000)
            out[str(with_open)] = page.evaluate("document.body.dataset.pressed || ''")
        except Exception as e:
            out[str(with_open)] = "not pressed: " + type(e).__name__
    b.close()
print(json.dumps(out))
"""


@pytest.mark.browser
@pytest.mark.skipif(
    not os.environ.get("ONETRACE_BROWSER_PYTHON"),
    reason="ONETRACE_BROWSER_PYTHON names no Python with Playwright's Chromium (the gate sets it)",
)
def test_a_button_in_a_closed_fold_is_pressed_once_its_folds_are_open(tmp_path, examined):
    import importlib.util
    import json
    import subprocess

    spec = importlib.util.spec_from_file_location("elc", tool("explain_look_check.py"))
    elc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(elc)
    html = (
        "<body><details><summary>The run's full record</summary><details><summary>The benchmark mark</summary>"
        '<section data-section="benchmark"><button type="button" data-benchmark-post="/x" '
        "onclick=\"document.body.dataset.pressed='yes'\">Mark</button></section></details></details></body>"
    )
    script = tmp_path / "press.py"
    script.write_text(BROWSER, encoding="utf-8")
    done = subprocess.run(
        [os.environ["ONETRACE_BROWSER_PYTHON"], str(script), elc.OPEN_FOLDS, html],
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert done.returncode == 0, done.stderr[-2000:]
    got = json.loads(done.stdout)
    examined(2, "presses, closed and opened")
    #: Closed, the press can't reach the button (the gate's failure); opened by the check's own script, it can.
    assert got["False"].startswith("not pressed"), got
    assert got["True"] == "yes", got
