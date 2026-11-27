"""The 1.0 CHANGELOG's entry on what an arrival leaves not current in the index says each part the index marks
(`index_rows.NOT_CURRENT_PARTS`), how an operator brings them current, and that this release does not do it by itself.
"""

from __future__ import annotations

import re
from pathlib import Path

CHANGELOG = Path(__file__).resolve().parent.parent / "CHANGELOG.md"

#: The words the entry names each part by, as an operator reads them.
SAID = {"drift": "drift", "order": "order", "pipeline_label": "label", "verdict": "verdict"}


def _entry() -> str:
    unreleased = CHANGELOG.read_text(encoding="utf-8").split("## [1.0.0]", 1)[1].split("\n", 1)[1].split("\n## [", 1)[0]
    found = re.search(
        r"^- \*\*An arrival is indexed from its own record.*?(?=^- \*\*|^### |\Z)", unreleased, re.M | re.S
    )
    assert found, "1.0.0's section has no entry on an arrival indexed from its own record"
    return " ".join(found.group(0).split())


def test_the_entry_names_every_part_the_index_marks_not_current():
    from onetrace_console.index_rows import NOT_CURRENT_PARTS

    assert set(SAID) == set(NOT_CURRENT_PARTS), "a part the index marks has no word here"
    entry = _entry()
    missing = [part for part, word in SAID.items() if not re.search(rf"\b{word}\b", entry)]
    assert not missing, f"the entry does not name {missing}: {entry}"


def test_the_entry_says_how_an_operator_brings_them_current_and_that_nothing_does_it_by_itself():
    entry = _entry()
    assert "onetrace-console index rebuild" in entry, entry
    assert "does not rebuild them by itself" in entry, entry
