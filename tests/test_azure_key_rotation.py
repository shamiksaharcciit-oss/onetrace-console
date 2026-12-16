"""The Azure guide's key rotation renews the key both templates mount the shares with.

Terraform mounts each share with its account's `primary_access_key` and the Bicep with `listKeys().keys[0]`: key1.
Renewing key2 would change nothing; renewing key1 stops new mounts until the deployment is applied again, which the
guide says.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GUIDE = ROOT / "deploy" / "terraform" / "azure" / "README.md"


def test_the_templates_mount_key1_and_the_guide_renews_key1(examined):
    tf = (ROOT / "deploy" / "terraform" / "azure" / "main.tf").read_text(encoding="utf-8")
    bicep = (ROOT / "deploy" / "bicep" / "main.bicep").read_text(encoding="utf-8")
    mounts = re.findall(r"access_key\s*=.*?\.(\w+_access_key)", tf) + re.findall(
        r"accountKey: \w+\.listKeys\(\)\.(\S+)", bicep
    )
    examined(len(mounts), "share mounts' keys in the two templates")
    assert mounts == ["primary_access_key", "primary_access_key", "keys[0].value", "keys[0].value"]
    renewals = re.findall(r"az storage account keys renew [^\n]*--key (\S+)", GUIDE.read_text(encoding="utf-8"))
    assert renewals == ["key1"]
