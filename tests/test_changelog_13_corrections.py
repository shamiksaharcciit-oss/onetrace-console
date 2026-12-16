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
    unreleased = text[text.index("## [Unreleased]") : text.index("## [1.2.0]")]
    examined(1, "the [Unreleased] notes")
    assert "### Corrections to 1.2.0's notes\n\n" + CORRECTION + "\n" in unreleased
    guide = (REPO / "deploy" / "terraform" / "azure" / "README.md").read_text(encoding="utf-8")
    assert "The state holds the Azure Files key" in guide
