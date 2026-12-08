"""The CHANGELOG says of CI only what happened. A line that says a workflow ran names that run by its id; and 1.0's
"Where it was tested" says how the storage and index checks' first runs went, not that they ran green: on 2026-12-02,
against 1.0.1, storage-check's Azure Blob job and index-check failed on CI's own setup, and neither had run before."""

from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CHANGELOG = REPO / "CHANGELOG.md"


def _section(title: str) -> str:
    text = CHANGELOG.read_text(encoding="utf-8")
    start = text.index(f"\n## [{title}]")
    end = text.find("\n## [", start + 1)
    return text[start : end if end != -1 else len(text)]


def _tested_where_100() -> str:
    s = _section("1.0.0")
    return s[s.index("### Where it was tested") :]


def test_1_0_s_tested_where_no_longer_says_the_azure_and_index_jobs_ran(examined):
    where = " ".join(_tested_where_100().split())
    examined(1, "1.0's Where it was tested")
    assert "runs it against Azurite 3.37.0" not in where
    assert "`index-check.yml` runs them against PostgreSQL 18.7" not in where
    assert "tests run in CI in `index-check.yml` against PostgreSQL 18.7" not in where


def test_1_0_s_tested_where_says_how_their_first_runs_went_and_where_they_are_fixed(examined):
    where = " ".join(_tested_where_100().split())
    examined(1, "1.0's Where it was tested")
    assert "first ran on 2026-12-02, against 1.0.1" in where
    for said in ("Azurite 3.37.0", "PostgreSQL 18.7", "failed", "1.1"):
        assert said in where, said


def test_a_line_in_1_1_s_notes_that_says_a_workflow_ran_names_the_run(examined):
    """From 1.1 on: "In CI" with a workflow file, or a workflow file said to have run or passed, carries `run <id>`,
    GitHub's id of that run, so the claim can be checked."""
    entries = re.split(r"\n(?=- )", _section("1.1.0"))
    claims = [
        e
        for e in entries
        if re.search(r"`[a-z-]+\.yml`", e) and re.search(r"\b(In CI|in CI|ran|runs|passed|green)\b", e)
    ]
    examined(len(entries), "entries in 1.1's notes")
    for e in claims:
        for m in re.finditer(r"`([a-z-]+\.yml)`", e):
            near = e[m.start() : m.start() + 400]
            assert re.search(r"\brun \d{8,}\b", near), f"{m.group(1)} said to have run, with no run id: {e[:200]}"
    assert "RUN_ID" not in _section("1.1.0")
