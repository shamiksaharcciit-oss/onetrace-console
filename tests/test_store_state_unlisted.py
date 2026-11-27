"""A step whose record holds no list of writes, or of reads, says so in one line (`store_state._side`).

The page said a bare "not recorded" where a step's receipt held no `state_writes` (or `state_reads`), which reads as if
the step recorded that it wrote nothing. Now it says the record holds no such list, so it doesn't say whether the step
wrote (or read) anything. An empty list still says "recorded, nothing written" (or read).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.test_step_kinds import _pages, _text
from tests.test_store_state import _section

KEPT = Path(__file__).resolve().parent / "format_05_state" / "state-kept"


@pytest.fixture(scope="module", autouse=True)
def _installed():
    from tests.test_checks import _require_installed

    _require_installed()


NO_WRITES_LISTED = "This step's record holds no list of writes, so it doesn't say whether the step wrote anything"
NO_READS_LISTED = "This step's record holds no list of reads, so it doesn't say whether the step read anything"


def test_a_step_with_no_list_of_writes_or_reads_says_so_in_one_line(tmp_path, examined):
    from onetrace_console.store_state import READ_NOTHING, WROTE_NOTHING

    pages = _pages(KEPT, tmp_path)
    examined(3, "a step with reads and no list of writes, one with writes and no list of reads, one with both empty")
    searched = _text(_section(pages["stage-3.html"]))
    noted = _text(_section(pages["stage-5.html"]))
    assert f"Written {NO_WRITES_LISTED}" in searched and "not recorded" not in searched, searched
    assert f"Read {NO_READS_LISTED}" in noted and "not recorded" not in noted, noted
    assert f"Read {READ_NOTHING} Written {WROTE_NOTHING}" in _text(_section(pages["stage-6.html"]))
