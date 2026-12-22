"""onetrace-verify 0.12 reads a file under inputs/ that no receipt lists as kept as a NOT-RUN row of its own,
"inputs/: unlisted file". The console reads that row, and that row alone, as information: the run keeps its reading,
and the file is counted under Kept inputs and named on no page: the proof page quotes the row with a fixed
placeholder for its path. Every other NOT-RUN still means "couldn't check".

The demo's Hermes claim run keeps such a file (inputs/01-hermes-model-call_1/request.json).
"""

from __future__ import annotations

import re
from html import unescape

import pytest

HERMES = "2026-11-24T09:49:40.818Z-50de8dc9"
UNLISTED = "inputs/01-hermes-model-call_1/request.json"


@pytest.fixture(scope="module")
def demo(shared_demo):
    from tests.test_checks import _require_installed
    from tests.test_one_reading import Demo

    _require_installed()
    return Demo(shared_demo["folder"], shared_demo["said"])


def _text(html: str) -> str:
    return unescape(re.sub(r"<[^>]+>", " ", html))


def test_the_hermes_run_reads_yes_and_its_unlisted_file_is_named_nowhere(demo, examined):
    (run,) = [r for r in demo.runs if r.run_id == HERMES]
    examined(1, "runs with an unlisted input")
    assert demo.state[run.key] == "yes"
    proof = _text(demo.page(f"runs/{run.key}/proof.html"))
    assert proof.count(UNLISTED) == 0


PLACEHOLDER_LINE = "[NOT-RUN] inputs/: unlisted file -- (name withheld; counted under Kept inputs)"


def test_the_proof_page_quotes_the_row_with_its_path_withheld(demo, examined):
    """The proof page quotes the verifier's output line by line: the unlisted-input row is kept, its path replaced by a
    fixed placeholder, and the file's name is on none of the run's pages."""
    (run,) = [r for r in demo.runs if r.run_id == HERMES]
    folder = demo.pages / "runs" / run.key
    pages = {p.name: p.read_text(encoding="utf-8") for p in sorted(folder.glob("*.html"))}
    examined(len(pages), "pages of a run with an unlisted input")
    quoted = re.search(r'<pre data-layer="3">(.*?)</pre>', pages["proof.html"], re.S)
    assert quoted is not None
    lines = unescape(re.sub(r"<[^>]+>", "", quoted.group(1))).splitlines()
    assert [x for x in lines if "unlisted file" in x] == [PLACEHOLDER_LINE]
    assert {name: page.count(UNLISTED) for name, page in pages.items()} == dict.fromkeys(pages, 0)


def test_a_stored_report_the_viewer_cannot_read_still_withholds_the_unlisted_path(monkeypatch, examined):
    """Where the viewer can't parse the stored report, the unlisted-input row is found by its printed form alone (that
    exact shape), and the receipt page's quote gets the same placeholder: the name is never shown."""
    from onetrace_console import pages, receipt_page
    from onetrace_console.viewer.report import ReportUnreadable, parse

    row = f"[NOT-RUN] inputs/: unlisted file -- {UNLISTED}: no receipt lists it as kept, so it is never shown"
    envelope = {"stdout": f"a report the viewer can't read\n{row}\n", "command": ["onetrace-verify"], "exit_status": 0}
    with pytest.raises(ReportUnreadable):
        parse(envelope)
    monkeypatch.setattr(pages, "_envelope", lambda run, store, required=False: envelope)
    printed = unescape(re.sub(r"<[^>]+>", "", receipt_page._printed(None, None)))
    examined(1, "an unreadable stored report with an unlisted-input row")
    assert [x for x in printed.splitlines() if "unlisted file" in x] == [PLACEHOLDER_LINE]
    assert printed.count(UNLISTED) == 0
