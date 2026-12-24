"""The Azure Terraform and the Bicep make the same console field by field, not only the same kinds of resource
(tests/test_template_parity.py counts those): the app and each of its three jobs (init-store, the role job, the index
job) run with the same settings' names in the same order, the same CPU and memory, the same replica timeout and retry
limit, the same volumes with the same mount options, and the same command. A difference the two must keep is named in
ALLOWED_DIFFERENCES with its reason; there is none.

Read from each template's source (deploy/terraform/azure/main.tf, deploy/bicep/main.bicep), as the two write them: the
Terraform's `env` blocks, the Bicep's `env:` list (its explain key, added by `concat` where a secret is named, as the
Terraform's `dynamic "env"` is, left out of both).
"""

from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TERRAFORM = REPO / "deploy" / "terraform" / "azure" / "main.tf"
BICEP = REPO / "deploy" / "bicep" / "main.bicep"
#: Each container: its Terraform resource, its Bicep resource.
CONTAINERS = {
    "app": ('resource "azurerm_container_app" "console"', "resource app "),
    "init-store": ('resource "azurerm_container_app_job" "init_store"', "resource initStore "),
    "db-role": ('resource "azurerm_container_app_job" "db_role"', "resource dbRole "),
    "index": ('resource "azurerm_container_app_job" "index"', "resource indexJob "),
}
#: (container, field): the reason the two templates differ there. None.
ALLOWED_DIFFERENCES: dict[tuple[str, str], str] = {}


def _block(text: str, head: str) -> str:
    """A resource's block, from its head to the next top-level resource, module, output, variable or local."""
    assert head in text, f"no {head}"
    rest = text[text.index(head) :]
    m = re.search(r"^(resource|module|output|variable|locals|param|var|data)\b", rest[len(head) :], re.M)
    return rest[: len(head) + m.start()] if m else rest


def _terraform(block: str) -> dict:
    env = re.findall(r'^\s*env \{\s*\n(?:\s*#[^\n]*\n)*\s*name\s*=\s*"([A-Z_0-9]+)"', block, re.M)
    volumes = sorted(
        (n, o)
        for n, o in re.findall(r'volume \{\s*name\s*=\s*"([a-z-]+)".*?mount_options\s*=\s*"([^"]+)"', block, re.S)
    )
    command = re.search(r"command\s*=\s*\[([^\]]*)\]", block)
    return {
        "env": env,
        "cpu": (re.search(r"^\s*cpu\s*=\s*([\d.]+)", block, re.M) or [None, None])[1],
        "memory": (re.search(r'^\s*memory\s*=\s*"([^"]+)"', block, re.M) or [None, None])[1],
        "timeout": (re.search(r"replica_timeout_in_seconds\s*=\s*(\d+)", block) or [None, None])[1],
        "retry": (re.search(r"replica_retry_limit\s*=\s*(\d+)", block) or [None, None])[1],
        "volumes": volumes,
        "command": re.findall(r'"([^"]+)"', command.group(1)) if command else [],
    }


def _bicep(block: str) -> dict:
    env_part = block[block.index("env:") :] if "env:" in block else ""
    env = re.findall(r"\{ name: '([A-Z_0-9]+)', (?:value|secretRef):", env_part.split("volumeMounts")[0])
    volumes = sorted(
        re.findall(r"\{ name: '([a-z-]+)', storageType: 'AzureFile', [^}]*mountOptions: '([^']+)' \}", block)
    )
    command = re.search(r"command: \[([^\]]*)\]", block)
    return {
        "env": env,
        "cpu": (re.search(r"cpu: json\('([\d.]+)'\)", block) or [None, None])[1],
        "memory": (re.search(r"memory: '([^']+)'", block) or [None, None])[1],
        "timeout": (re.search(r"replicaTimeout: (\d+)", block) or [None, None])[1],
        "retry": (re.search(r"replicaRetryLimit: (\d+)", block) or [None, None])[1],
        "volumes": volumes,
        "command": re.findall(r"'([^']+)'", command.group(1)) if command else [],
    }


def differences(terraform: str, bicep: str) -> dict[tuple[str, str], tuple]:
    """Each (container, field) where the two templates differ: (the Terraform's, the Bicep's)."""
    out = {}
    for name, (tf_head, bicep_head) in CONTAINERS.items():
        a, b = _terraform(_block(terraform, tf_head)), _bicep(_block(bicep, bicep_head))
        for field in a:
            if a[field] != b[field]:
                out[(name, field)] = (a[field], b[field])
    return out


def test_the_two_templates_make_each_container_field_by_field_the_same(examined):
    terraform, bicep = TERRAFORM.read_text(encoding="utf-8"), BICEP.read_text(encoding="utf-8")
    examined(len(CONTAINERS) * 7, "fields compared")
    #: Each field was read on both sides: an empty reading would compare equal and prove nothing.
    for name, (tf_head, _b) in CONTAINERS.items():
        got = _terraform(_block(terraform, tf_head))
        #: The role job mounts nothing (it signs in to PostgreSQL alone); the others mount both shares.
        fields = ("env", "cpu", "memory") if name == "db-role" else ("env", "cpu", "memory", "volumes")
        assert all(got[f] for f in fields), (name, got)
    assert {k: v for k, v in differences(terraform, bicep).items() if k not in ALLOWED_DIFFERENCES} == {}


def test_sabotage_a_field_changed_in_one_template_is_named():
    terraform, bicep = TERRAFORM.read_text(encoding="utf-8"), BICEP.read_text(encoding="utf-8")
    head = CONTAINERS["index"][0]
    block = _block(terraform, head)
    changed = terraform.replace(block, block.replace('memory  = "1Gi"', 'memory  = "2Gi"', 1), 1)
    assert changed != terraform
    assert differences(changed, bicep) == {("index", "memory"): ("2Gi", "1Gi")}
    renamed = terraform.replace(
        block, block.replace('"ONETRACE_CONSOLE_INDEX__AUTH"', '"ONETRACE_CONSOLE_INDEX__AUTHX"', 1), 1
    )
    assert set(differences(renamed, bicep)) == {("index", "env")}
