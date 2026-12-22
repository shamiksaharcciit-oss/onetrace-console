"""Console 1.3's release notes correct what 1.2.0's said wrongly, under [Unreleased], in their own section.

Run 1d's "no secret in Terraform's state" (1.2.0's notes) meant no console secret: the Terraform state holds the store's
storage account keys, as the Azure guide says.
"""

from __future__ import annotations

from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

CORRECTION = (
    "- Run 1d's \"no secret in Terraform's state\" meant no console secret there: the state holds the store's storage "
    'account keys (the Azure Files key), as the Azure guide says under "The state". Keep the state where only those '
    "who deploy can read it."
)


def test_the_unreleased_notes_correct_run_1d_s_line(examined):
    text = (REPO / "CHANGELOG.md").read_text(encoding="utf-8")
    start = text.index("## [1.3.0]") if "## [1.3.0]" in text else text.index("## [Unreleased]")
    unreleased = text[start : text.index("## [1.2.0]")]
    examined(1, "the [Unreleased] notes")
    assert "### Corrections to 1.2.0's notes\n\n" + CORRECTION + "\n" in unreleased
    guide = (REPO / "deploy" / "terraform" / "azure" / "README.md").read_text(encoding="utf-8")
    assert "The state holds the Azure Files key" in guide


def test_with_neither_heading_the_notes_test_fails(tmp_path, monkeypatch, examined):
    """With neither `## [1.3.0]` nor `## [Unreleased]` in the CHANGELOG, the test above fails: it neither skips nor
    passes."""
    import pytest

    import tests.test_changelog_13_corrections as module

    text = (REPO / "CHANGELOG.md").read_text(encoding="utf-8")
    bare = text.replace("## [1.3.0]", "## [1.3.x]").replace("## [Unreleased]", "## [Unreleased-x]")
    assert "## [1.3.0]" not in bare and "## [Unreleased]" not in bare
    (tmp_path / "CHANGELOG.md").write_text(bare, encoding="utf-8")
    guide = tmp_path / "deploy" / "terraform" / "azure" / "README.md"
    guide.parent.mkdir(parents=True)
    guide.write_text(
        (REPO / "deploy" / "terraform" / "azure" / "README.md").read_text(encoding="utf-8"), encoding="utf-8"
    )
    monkeypatch.setattr(module, "REPO", tmp_path)
    examined(1, "a CHANGELOG with neither heading")
    with pytest.raises((ValueError, AssertionError)):
        module.test_the_unreleased_notes_correct_run_1d_s_line(lambda *a: None)
