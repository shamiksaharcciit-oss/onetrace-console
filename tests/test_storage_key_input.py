"""Which storage account key the shares are mounted with is an input of both Azure templates, so a key's rotation
never stops a mount: the Terraform's `mount_with_key` and the Bicep's `mountWithKey`, "key1" (the default) or
"key2". The guide rotates by switching to the other key first, applying, and only then renewing the one no longer
used; renewing a key in use would stop new mounts until the next apply.

1. Both templates take the input, key1 or key2 and nothing else, key1 by default.
2. Both environment storages (the data share's, the audit heads') mount with the chosen key.
3. The guide switches before it renews, for each key in turn.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TF = ROOT / "deploy" / "terraform" / "azure"
BICEP = ROOT / "deploy" / "bicep" / "main.bicep"
GUIDE = TF / "README.md"
ACCOUNTS_TF = ("audit_heads", "data")
ACCOUNTS_BICEP = ("auditHeads", "data")


def test_both_templates_take_the_key_as_an_input_key1_by_default(examined):
    variables = (TF / "variables.tf").read_text(encoding="utf-8")
    bicep = BICEP.read_text(encoding="utf-8")
    m = re.search(r'variable "mount_with_key" \{(.*?)\n\}', variables, re.S)
    examined(2, "the two templates' key inputs")
    assert m is not None, "no mount_with_key variable"
    body = m.group(1)
    assert re.search(r'default\s*=\s*"key1"', body) and re.search(r"type\s*=\s*string", body)
    assert re.search(r'contains\(\["key1", "key2"\], var\.mount_with_key\)', body)
    assert re.search(r"@allowed\(\[\s*'key1'\s*'key2'\s*\]\)\s*\nparam mountWithKey string = 'key1'", bicep), (
        "no mountWithKey"
    )


def test_both_shares_mount_with_the_chosen_key(examined):
    tf = (TF / "main.tf").read_text(encoding="utf-8")
    bicep = BICEP.read_text(encoding="utf-8")
    tf_keys = sorted(re.findall(r"^\s*access_key\s*=\s*(.+)$", tf, re.M))
    bicep_keys = sorted(re.findall(r"^\s+accountKey: (.+)$", bicep, re.M))
    examined(len(tf_keys) + len(bicep_keys), "share mounts' keys")
    assert tf_keys == sorted(
        f'sensitive(var.mount_with_key == "key2" ? azurerm_storage_account.{a}.secondary_access_key : '
        f"azurerm_storage_account.{a}.primary_access_key)"
        for a in ACCOUNTS_TF
    )
    assert bicep_keys == sorted(f"{a}.listKeys().keys[mountWithKey == 'key2' ? 1 : 0].value" for a in ACCOUNTS_BICEP)


def test_the_guide_switches_to_the_other_key_before_it_renews_one(examined):
    text = GUIDE.read_text(encoding="utf-8")
    steps = re.findall(r'mount_with_key="(key[12])"|--key (key[12])', text)
    order = [("use " + a) if a else ("renew " + b) for a, b in steps]
    examined(len(order), "the rotation's steps")
    assert order == ["use key2", "renew key1", "use key1", "renew key2"]
