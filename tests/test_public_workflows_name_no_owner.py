"""The public workflows name no owner or repository: each takes them from the run's own GitHub context
(`github.repository_owner`, `github.repository`), so the export scan's term list finds nothing in them and a fork runs
them as its own. The owner is read here from the exported pyproject.toml's project URLs, so this test names none.

It reads the workflows where the tree holds them: `.github/workflows/` in the export, `tools/public/` here.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _owner() -> str:
    urls = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["urls"]
    owners = {m.group(1) for u in urls.values() if (m := re.match(r"https://github\.com/([^/]+)/", u))}
    assert len(owners) == 1, owners
    return owners.pop()


def _workflows() -> list[Path]:
    for folder in (ROOT / ".github" / "workflows", ROOT / "tools" / "public"):
        found = sorted(p for p in folder.glob("*.yml") if p.name in ("test.yml", "release-images.yml"))
        if found:
            return found
    return []


def test_no_public_workflow_names_the_owner(examined):
    owner, files = _owner(), _workflows()
    examined(len(files), "public workflows")
    assert [p.name for p in files] == ["release-images.yml", "test.yml"]
    assert [p.name for p in files if owner.lower() in p.read_text(encoding="utf-8").lower()] == []
    assert "${{ github.repository_owner }}" in (files[0]).read_text(encoding="utf-8")
