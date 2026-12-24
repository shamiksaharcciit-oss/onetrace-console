"""The Azure guide's key rotation renews only a key the shares aren't mounted with.

Both templates mount each share with the key their input names (`mount_with_key` / `mountWithKey`, key1 by default): the
Terraform's `primary_access_key` or `secondary_access_key`, the Bicep's `listKeys().keys[0]` or `keys[1]`. The guide
switches to the other key and applies before it renews one, key1 then key2, so no renewal stops a mount.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GUIDE = ROOT / "deploy" / "terraform" / "azure" / "README.md"


def test_the_templates_mount_the_chosen_key_and_the_guide_renews_only_a_key_not_in_use(examined):
    tf = (ROOT / "deploy" / "terraform" / "azure" / "main.tf").read_text(encoding="utf-8")
    bicep = (ROOT / "deploy" / "bicep" / "main.bicep").read_text(encoding="utf-8")
    mounts = re.findall(r"^\s*access_key\s*=\s*(.+)$", tf, re.M) + re.findall(r"^\s+accountKey: (.+)$", bicep, re.M)
    examined(len(mounts), "share mounts' keys in the two templates")
    assert mounts == [
        'sensitive(var.mount_with_key == "key2" ? azurerm_storage_account.audit_heads.secondary_access_key : '
        "azurerm_storage_account.audit_heads.primary_access_key)",
        'sensitive(var.mount_with_key == "key2" ? azurerm_storage_account.data.secondary_access_key : '
        "azurerm_storage_account.data.primary_access_key)",
        "auditHeads.listKeys().keys[mountWithKey == 'key2' ? 1 : 0].value",
        "data.listKeys().keys[mountWithKey == 'key2' ? 1 : 0].value",
    ]
    renewals = re.findall(r"az storage account keys renew [^\n]*--key (\S+)", GUIDE.read_text(encoding="utf-8"))
    assert renewals == ["key1", "key2"]
