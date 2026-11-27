"""Console 1.0.0's section opens with its release notes at a glance: what 1.0 adds, the sealed-page upgrade
note, format 0.6, the service mode and how it is tested, that deployment templates and guides come with 1.1, and the
[azure] extra on Linux only. It names no version or date, which the section's heading gives, and no deploy file, path
or command: the deploy files are not published with 1.0.
"""

from __future__ import annotations

import re
from pathlib import Path

CHANGELOG = Path(__file__).resolve().parent.parent / "CHANGELOG.md"
HEADING = "### Console 1.0 at a glance"


#: The release the notes are for: its section, under its heading (`## [1.0.0] - <date>`).
RELEASE = "## [1.0.0]"


def _unreleased() -> str:
    return CHANGELOG.read_text(encoding="utf-8").split(RELEASE, 1)[1].split("\n", 1)[1].split("\n## [", 1)[0]


def _glance() -> str:
    unreleased = _unreleased()
    assert HEADING in unreleased, "1.0.0's section has no release notes at a glance"
    return unreleased.split(HEADING, 1)[1].split("\n### ", 1)[0]


def _words(text: str) -> str:
    return " ".join(text.split())


def test_the_notes_open_the_unreleased_section_before_added(examined):
    unreleased = _unreleased()
    examined(1, "1.0.0's section")
    assert HEADING in unreleased and unreleased.index(HEADING) < unreleased.index("### Added")
    assert unreleased.lstrip().startswith(HEADING)


def test_the_notes_say_each_thing_a_release_reader_needs(examined):
    said = _words(_glance())
    wanted = {
        "what 1.0 adds": "What 1.0 adds.",
        "the sealed-page upgrade note": "a page last sealed by 0.9.x keeps that seal",
        "format 0.6 stored": "1.0 stores formats 0.3 to 0.6",
        "0.9.x refuses 0.6": "Console 0.9.x refuses every 0.6 run (422)",
        "the service mode's storage": "S3 or Azure Blob Storage",
        "the index": "a PostgreSQL index",
        "the replicas": "several replicas",
        "the trusted proxy": "`tls_proxy.trusted`",
        "Entra sign-in to PostgreSQL": "a Microsoft Entra ID token in place of a password",
        "how it is tested": "tested in CI against fakes and service containers",
        "deploy files later": "Deployment templates and guides for Azure, AWS and Kubernetes come with 1.1.",
        "[azure] on Linux only": "The `[azure]` extra is supported on Linux only in 1.0.",
    }
    examined(len(wanted), "things the notes say")
    missing = [what for what, words in wanted.items() if words not in said]
    assert not missing, f"the notes don't say {missing}"


def test_the_notes_name_no_version_or_date_and_no_deploy_file_path_or_command(examined):
    notes = _glance()
    examined(1, "the notes")
    assert not re.search(r"\b1\.0\.\d", notes), "the version is the heading's"
    assert not re.search(r"\b20\d\d-\d\d-\d\d\b", notes), "the date is the heading's"
    assert "deploy/" not in notes and not re.search(r"\]\(", notes), "the notes link no file"
    assert not re.search(r"\b[\w-]+\.(?:sql|tf|bicep|tfbackend|yaml)\b", notes), "the notes name no deploy file"
    assert not re.search(r"\b(?:terraform|helm|az|bicep)\s+\w", notes, re.I), "the notes give no deploy command"
