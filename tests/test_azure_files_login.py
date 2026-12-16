"""The Azure guide's Azure Files commands signed in with Entra ID carry the backup intent such a request needs, and the
guide names the file data role the person running them needs.

Azure Files takes a request signed in with Entra ID (`--auth-mode login`) only with `--enable-file-backup-request-intent`,
from someone holding a file data role on the storage account; without either, each command is refused.
"""

from __future__ import annotations

import re
from pathlib import Path

GUIDE = Path(__file__).resolve().parent.parent / "deploy" / "terraform" / "azure" / "README.md"


def _commands() -> list[str]:
    """Each `az storage file|directory` command in the guide, its continuation lines joined."""
    text = GUIDE.read_text(encoding="utf-8").replace("\\\r\n", " ").replace("\\\n", " ")
    return [m.group(0) for m in re.finditer(r"az storage (?:file|directory) [^\n`]*", text)]


def test_each_file_share_command_signed_in_with_entra_carries_the_backup_intent(examined):
    login = [c for c in _commands() if "--auth-mode login" in c]
    examined(len(login), "Azure Files commands signed in with Entra ID")
    assert len(login) == 3
    assert [c for c in login if "--enable-file-backup-request-intent" not in c] == []


def test_the_guide_names_the_file_data_role_needed(examined):
    text = " ".join(GUIDE.read_text(encoding="utf-8").split())
    examined(1, "the Azure guide")
    assert "Storage File Data Privileged Contributor" in text
