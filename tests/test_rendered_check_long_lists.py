"""Every page the demo built is one list of views, however long, and the browser script is handed it whole.

`layout_check.py --every` judges every page the demo built, at each width: some thousands of views. Their list went
to the browser script as one argument, and one argument past the system's own limit (128 KiB on Linux) stopped the
check before any view was judged, with "Argument list too long". `layout_check.run_browser`, which the Explain look
check uses too, now hands the script its arguments on its standard input, so a list's length is never the
system's to refuse.

Held with the stand-in for playwright that `test_rendered_check_stall.py` uses; no browser is started.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from tests.test_rendered_check_stall import STUB, TOOLS, _check, _script

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="the stand-in runs the scripts as on the gates")

#: Views enough that their list is well past Linux's limit on one argument (MAX_ARG_STRLEN, 128 KiB).
VIEWS = 4000


@pytest.fixture
def stand_in(tmp_path) -> Path:
    (tmp_path / "playwright").mkdir()
    (tmp_path / "playwright" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "playwright" / "sync_api.py").write_text(STUB, encoding="utf-8")
    return tmp_path


@TOOLS
def test_a_list_of_views_past_the_systems_limit_on_one_argument_is_judged_whole(stand_in, tool, monkeypatch, examined):
    jobs = [[f"http://127.0.0.1:9/runs/{i:064d}/case.html", f"p{i}", 390, ""] for i in range(VIEWS)]
    script = _script(tool, jobs, "30")
    assert len(script[1].encode("utf-8")) > 128 * 1024
    check = _check(tool)
    lc = check if tool == "layout_check" else check.layout_check
    monkeypatch.setenv("PYTHONPATH", str(stand_in))
    monkeypatch.setenv("STUB_STALL_AT", "0")
    got = lc.run_browser([sys.executable, "-c", *script], lc.Limit(600))
    examined(len(got), f"views judged by {tool}'s browser script, from one list of {VIEWS}")
    assert [r["page"] for r in got] == [f"p{i}" for i in range(VIEWS)]
