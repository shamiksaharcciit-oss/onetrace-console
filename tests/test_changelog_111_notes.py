"""The notes of the look first given as 1.1.1: a section of 1.2.0's notes, "The look first given as 1.1.1", whose first line
says plainly that 1.1.1 was never tagged or uploaded and that 1.2.0 is the first public release of this work. It opens
with the notes at a glance, before Changed. They say plainly that 1.1.1 changes presentation only and fixes no defect,
that sealed pages written before the upgrade stay as they were, the trail's first step with them, and that the sign-in
fault of 1.1.1 is fixed in 1.2; they name no version or date but these, and no internal id.
"""

from __future__ import annotations

import re
from pathlib import Path

CHANGELOG = Path(__file__).resolve().parent.parent / "CHANGELOG.md"
HEADING = "### The look first given as 1.1.1"
FIRST_LINE = "1.1.1 was never tagged or uploaded; 1.2.0 is the first public release of this work."
#: 1.2.0's heading, released: dated by its upload to the package index, for good (docs/releasing.md, item 8).
RELEASED = "## [1.2.0] - 2026-12-14\n"


def _section() -> str:
    text = CHANGELOG.read_text(encoding="utf-8")
    assert RELEASED in text, "the CHANGELOG has no ## [1.2.0] heading dated 2026-12-14"
    release = text[text.index(RELEASED) :].split("\n", 1)[1].split("\n## [", 1)[0]
    assert HEADING in release, "1.2.0's notes have no section for the look first given as 1.1.1"
    section = release[release.index(HEADING) :]
    assert section.split("\n")[2] == FIRST_LINE, section.split("\n")[:3]
    return section


def _said() -> str:
    section = _section()
    assert HEADING in section, "1.1.1's section has no release notes at a glance"
    return " ".join(section.split(HEADING, 1)[1].split("\n### ", 1)[0].split())


def test_the_notes_open_the_section_before_changed(examined):
    section = _section()
    examined(1, "1.1.1's section")
    assert section.lstrip().startswith(HEADING)
    assert section.index(HEADING) < section.index("### Changed")


def test_the_notes_say_presentation_only_and_no_defect_fixed(examined):
    said = _said()
    examined(1, "the notes")
    assert "1.1.1 changes how the console's pages are laid out and fixes no defect." in said
    assert "No number, verdict, chip state, check, stored file, format or write changes" in said


def test_the_notes_say_sealed_pages_stay_and_the_trail_s_first_step_with_them(examined):
    said = _said()
    examined(1, "the notes")
    assert "**Sealed pages stay as they were.**" in said
    assert "keeps them as 1.1.0 or earlier drew them" in said
    assert '"1 comparison"' in said and '"The run step by step"' in said


def test_the_notes_say_the_sign_in_fault_of_1_1_1_is_fixed_in_1_2(examined):
    said = _said()
    examined(1, "the notes")
    assert (
        "- **Signing in with the console's own accounts in Edge and other Chromium browsers** failed in 1.1.1, as in "
        "1.1.0; it is fixed in 1.2 (under Fixed)." in said
    )
    assert "A fix is planned" not in said


def test_the_notes_name_no_other_version_date_or_internal_id(examined):
    said = _said()
    examined(1, "the notes")
    assert set(re.findall(r"\b\d+\.\d+(?:\.\d+)?\b", said)) <= {"1.1.1", "1.1.0", "1.2", "1.2.0"}, said
    assert not re.search(r"\b20\d\d-\d\d-\d\d\b|\bslice\b|\bbatch\b|\bmockup\b|\bscreen \d", said, re.I)
