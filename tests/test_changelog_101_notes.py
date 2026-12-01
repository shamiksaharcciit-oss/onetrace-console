"""Console 1.0.1's release notes: its section (`## [Unreleased]` until its version is set, `## [1.0.1]` after) opens
with the notes at a glance, before Added, Changed and Fixed. The notes say what the release changes and what it
doesn't, name what moved to 1.1 in one line and the one known issue, and name no version or date (the heading's),
no internal id and no mockup screen number: they speak of the console's pages by their names.
"""

from __future__ import annotations

import re
from pathlib import Path

CHANGELOG = Path(__file__).resolve().parent.parent / "CHANGELOG.md"
HEADING = "### Console 1.0.1 at a glance"


def _section() -> str:
    text = CHANGELOG.read_text(encoding="utf-8")
    start = text.index("## [1.0.1]") if "## [1.0.1]" in text else text.index("## [Unreleased]")
    return text[start:].split("\n", 1)[1].split("\n## [", 1)[0]


def _glance() -> str:
    section = _section()
    assert HEADING in section, "1.0.1's section has no release notes at a glance"
    return section.split(HEADING, 1)[1].split("\n### ", 1)[0]


def test_the_notes_open_the_section_before_added_changed_and_fixed(examined):
    section = _section()
    examined(1, "1.0.1's section")
    assert section.lstrip().startswith(HEADING)
    at = [section.index(h) for h in (HEADING, "### Added", "### Changed", "### Fixed")]
    assert at == sorted(at), at


def test_the_notes_say_what_changes_and_name_what_moved_to_1_1_in_one_line(examined):
    glance = _glance()
    said = " ".join(glance.split())
    examined(1, "the notes")
    assert "It changes no stored format, no API and no record." in said
    assert "A page sealed before keeps its seal" in said
    moved = [line for line in glance.splitlines() if line.startswith("- **Moved to 1.1:**")]
    assert len(moved) == 1, moved
    #: One known inaccuracy ships named, not silent: the memory pages' inherited "didn't hold up" mark.
    known = [line for line in glance.splitlines() if line.startswith("- **Known issue:**")]
    assert len(known) == 1, known
    assert "a run that only read a value first written by a run that didn't hold up" in said
    assert "The run's own verdict is on its run and pipeline pages. It is fixed in 1.1." in said


def test_the_section_names_no_version_date_internal_id_or_screen_number(examined):
    section = _section()
    glance = _glance()
    examined(1, "1.0.1's section")
    assert not re.search(r"\b1\.0\.\d", glance.replace(HEADING, "")), "the version is the heading's"
    assert not re.search(r"\b20\d\d-\d\d-\d\d\b", section), "the date is the heading's"
    assert not re.search(r"\b[0-9]*30[a-z]{2,3}\b|R-20\d\d|WO-C\d|\bscreen \d", section, re.I), "an internal id"
