"""The Azure templates turn the audit log on, with its heads on a share of their own, so `admin growth add` can
register on a deployed console (it refuses with the audit log off).

In the Terraform and the Bicep alike, the app and the init-store job (the job that runs a console command) each:
1. set `ONETRACE_CONSOLE_AUDIT__ENABLED=true` and `ONETRACE_CONSOLE_AUDIT__HEAD_LOCATION="/audit-heads/heads.jsonl"`;
2. mount the `audit-heads` share at /audit-heads, apart from the store root's share at /data;
3. and the head location is under /audit-heads, never under /data.
The share is its own, not the store root's.
"""

from __future__ import annotations

import json
import re

import pytest

from tests.test_bicep import _bicep_block, _text
from tests.test_terraform_azure import _blocks, _one

hcl2 = pytest.importorskip("hcl2")

ENABLED, HEADS = "ONETRACE_CONSOLE_AUDIT__ENABLED", "ONETRACE_CONSOLE_AUDIT__HEAD_LOCATION"
LOCATION = "/audit-heads/heads.jsonl"


def _under(path: str, root: str) -> bool:
    return path == root or path.startswith(root.rstrip("/") + "/")


def test_the_terraform_s_app_and_init_job_turn_the_audit_log_on_with_heads_apart_from_the_store(examined):
    r = _blocks("resource")
    share = r[("azurerm_storage_share", "audit_heads")]
    assert share["name"] == "audit-heads" and share["name"] != r[("azurerm_storage_share", "data")]["name"]
    storage = r[("azurerm_container_app_environment_storage", "audit_heads")]
    assert storage["share_name"] == "${azurerm_storage_share.audit_heads.name}"
    checked = 0
    for kind, name in (("azurerm_container_app", "console"), ("azurerm_container_app_job", "init_store")):
        template = _one(r[(kind, name)]["template"])
        volumes = {v["name"]: v for v in template["volume"]}
        assert volumes["audit-heads"]["storage_name"] == "${azurerm_container_app_environment_storage.audit_heads.name}"
        container = _one(template["container"])
        envs = {e["name"]: e.get("value") for e in container["env"]}
        assert envs[ENABLED] == "true" and envs[HEADS] == f'${{jsonencode("{LOCATION}")}}', (name, envs)
        mounts = {m["name"]: m["path"] for m in container["volume_mounts"]}
        assert mounts["audit-heads"] == "/audit-heads" and mounts["data"] == "/data", (name, mounts)
        encoded = re.fullmatch(r'\$\{jsonencode\(("(?:[^"\\]|\\.)*")\)\}', envs[HEADS])
        assert encoded, (name, envs[HEADS])
        path = json.loads(encoded.group(1))
        assert path == LOCATION and _under(path, mounts["audit-heads"]) and not _under(path, mounts["data"])
        checked += 1
    examined(checked, "Terraform app and job with the audit log on")


def test_the_bicep_s_app_and_init_job_turn_the_audit_log_on_with_heads_apart_from_the_store(examined):
    text = _text()
    share = _bicep_block("resource auditHeadsShare ")
    assert "name: 'audit-heads'" in share
    #: The heads' share goes to the file service of an account of its own, and the data account's holds it no longer
    #: (the heads live in a separate storage account).
    assert "parent: auditHeadsFiles" in share and "parent: files" not in share
    assert "parent: auditHeads\n" in _bicep_block("resource auditHeadsFiles ")
    assert "name: '${name}heads'" in _bicep_block("resource auditHeads ")
    storage = _bicep_block("resource auditHeadsStorage ")
    assert "shareName: auditHeadsShare.name" in storage
    checked = 0
    for head in ("resource app ", "resource initStore ", "resource indexJob "):
        assert head in text, f"no {head.strip()} block"
        block = _bicep_block(head)
        assert (
            "{ name: 'audit-heads', storageType: 'AzureFile', storageName: auditHeadsStorage.name, "
            "mountOptions: 'file_mode=0600,dir_mode=0700,uid=10001,gid=10001' }"
        ) in block, head
        assert f"{{ name: '{ENABLED}', value: 'true' }}" in block, head
        assert f"{{ name: '{HEADS}', value: '\"{LOCATION}\"' }}" in block, head
        mounts = dict(re.findall(r"\{ volumeName: '([^']+)', mountPath: '([^']+)' \}", block))
        assert mounts.get("audit-heads") == "/audit-heads" and mounts.get("data") == "/data", (head, mounts)
        assert _under(LOCATION, mounts["audit-heads"]) and not _under(LOCATION, mounts["data"])
        checked += 1
    assert text.count(f"name: '{HEADS}'") == 3
    examined(checked, "Bicep app and job with the audit log on")
