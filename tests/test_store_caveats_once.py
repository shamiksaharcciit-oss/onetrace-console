"""A step page's store data says what it does not show once, folded under one heading (`store_state.step_section`).

The store-state section drew onetrace's own note on lineage ("Lineage is equality …") and then onetrace-verify's list
of what a step's recorded store state does not show: the same caveats twice. Now it draws them once, under "What the
recorded store data does not show": the verifier's list where the run's check printed one, else onetrace's note.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.test_step_kinds import _pages, _text

TESTS = Path(__file__).resolve().parent
KEPT = TESTS / "format_05_state" / "state-kept"
HEADING = "What the recorded store data does not show"


@pytest.fixture(scope="module", autouse=True)
def _installed():
    from tests.test_checks import _require_installed

    _require_installed()


def _store_section(page: str) -> str:
    found = re.search(r'<section data-section="store-state">.*?</section>', page, re.S)
    assert found, "no store-state section"
    return found.group(0)


def _folds(section: str) -> list[str]:
    return re.findall(
        r'<details data-section="store-state-non-claims"><summary>(.*?)</summary>(.*?)</details>', section, re.S
    )


def test_the_caveats_are_drawn_once_in_the_verifier_s_words_folded_under_one_heading(tmp_path, examined):
    from onetrace_console.store_state import NON_CLAIMS

    section = _store_section(_pages(KEPT, tmp_path)["stage-2.html"])
    folds = _folds(section)
    examined(1, "a step page's store data, the check printing its list")
    assert [_text(summary) for summary, _ in folds] == [HEADING], section[-1500:]
    inside = folds[0][1]
    assert 'data-verifier-non-claims="store"' in inside, inside
    assert _text(section).count("a store reached without a hook or a declaration") == 1, _text(section)
    assert _text(NON_CLAIMS.split(":")[0]) not in _text(section), "onetrace's note drawn beside the verifier's list"


def test_with_no_list_from_the_check_onetrace_s_note_is_drawn_once_under_the_same_heading(
    tmp_path, monkeypatch, examined
):
    from onetrace_console import verifier_notes
    from onetrace_console.store_state import NON_CLAIMS

    monkeypatch.setattr(verifier_notes, "of_envelope", lambda envelope: {})
    section = _store_section(_pages(KEPT, tmp_path)["stage-2.html"])
    folds = _folds(section)
    examined(1, "a step page's store data, the check printing no list")
    assert [_text(summary) for summary, _ in folds] == [HEADING], section[-1500:]
    assert "data-verifier-non-claims" not in section
    assert _text(section).count(_text(NON_CLAIMS.split(":")[0])) == 1, _text(section)
