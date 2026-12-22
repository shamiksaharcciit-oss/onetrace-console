"""The Azure templates, Terraform (deploy/terraform/azure) and Bicep (deploy/bicep), declare the same resources.

Each template's resources are read from its own source: Terraform's `resource` blocks (a counted one counts once), and
Bicep's `resource` and module files' resources (an `existing` one names a resource made elsewhere and isn't counted).
Every Terraform type has one ARM type; Bicep's more are the storage accounts' blob service (one) and file services,
which Terraform sets inside its storage accounts: exactly one file service for each storage account that holds a share
(the audit heads' share has an account of its own). With that, the two lists are the same, kind by
kind and count by count; any other Bicep-only resource fails.
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
TF = REPO / "deploy" / "terraform" / "azure"
BICEP = REPO / "deploy" / "bicep"

#: Each azurerm type the Terraform declares, as the ARM type the Bicep declares for it.
ARM_OF = {
    "azurerm_container_app": "Microsoft.App/containerApps",
    "azurerm_container_app_environment": "Microsoft.App/managedEnvironments",
    "azurerm_container_app_environment_storage": "Microsoft.App/managedEnvironments/storages",
    "azurerm_container_app_job": "Microsoft.App/jobs",
    "azurerm_postgresql_flexible_server": "Microsoft.DBforPostgreSQL/flexibleServers",
    "azurerm_postgresql_flexible_server_active_directory_administrator": "Microsoft.DBforPostgreSQL/flexibleServers/administrators",
    "azurerm_postgresql_flexible_server_configuration": "Microsoft.DBforPostgreSQL/flexibleServers/configurations",
    "azurerm_postgresql_flexible_server_database": "Microsoft.DBforPostgreSQL/flexibleServers/databases",
    "azurerm_role_assignment": "Microsoft.Authorization/roleAssignments",
    "azurerm_storage_account": "Microsoft.Storage/storageAccounts",
    "azurerm_storage_container": "Microsoft.Storage/storageAccounts/blobServices/containers",
    "azurerm_storage_share": "Microsoft.Storage/storageAccounts/fileServices/shares",
    "azurerm_user_assigned_identity": "Microsoft.ManagedIdentity/userAssignedIdentities",
}
#: Declared in the Bicep alone: Terraform sets them inside its storage accounts. The file services' count is one per
#: storage account that holds a share (`file_services_allowed`).
FILES = "Microsoft.Storage/storageAccounts/fileServices"
SHARES = "Microsoft.Storage/storageAccounts/fileServices/shares"
ACCOUNTS = "Microsoft.Storage/storageAccounts"
BICEP_ONLY_FIXED = Counter({"Microsoft.Storage/storageAccounts/blobServices": 1})
#: The jobs step, which exists only behind startJobs (the Deploy to Azure button's): its deployment script, the index job,
#: its identity's three role assignments (one per job) and that identity. Kinds both templates also declare, so they are
#: taken off the Bicep's count rather than held as the Bicep's alone. The Terraform's guide starts the jobs by hand.
JOBS_STEP = Counter(
    {
        "Microsoft.Resources/deploymentScripts": 1,
        "Microsoft.App/jobs": 1,
        "Microsoft.Authorization/roleAssignments": 3,
        "Microsoft.ManagedIdentity/userAssignedIdentities": 1,
    }
)
_NAMED = re.compile(r"^resource\s+(\w+)\s+'([^'@]+)@[^']+'", re.M)


def file_services_allowed(text: str) -> int:
    """How many file services the Bicep may declare: exactly one for each storage account that holds a share through
    it. AssertionError where a file service sits on an account with no share, or one account has two."""
    heads = list(_NAMED.finditer(text))
    kinds, parent = {}, {}
    for i, m in enumerate(heads):
        block = text[m.start() : heads[i + 1].start() if i + 1 < len(heads) else len(text)]
        kinds[m.group(1)] = m.group(2)
        p = re.search(r"^\s+parent:\s*(\w+)\s*$", block, re.M)
        parent[m.group(1)] = p.group(1) if p else None
    services = [n for n, k in kinds.items() if k == FILES]
    on_account = Counter(parent[n] for n in services)
    twice = sorted(a for a, n in on_account.items() if n > 1)
    assert not twice, f"more than one file service on {twice}"
    for n in services:
        assert kinds.get(parent[n]) == ACCOUNTS, f"file service {n} is on no storage account"
        assert any(kinds[s] == SHARES and parent[s] == n for s in kinds), f"file service {n}'s account holds no share"
    return len(services)


def bicep_only(text: str) -> Counter:
    return BICEP_ONLY_FIXED + Counter({FILES: file_services_allowed(text)})


BICEP_ONLY = bicep_only((BICEP / "main.bicep").read_text(encoding="utf-8"))

_RESOURCE = re.compile(r"^resource\s+\w+\s+'([^'@]+)@[^']+'\s*(existing\b)?", re.M)
_MODULE = re.compile(r"^module\s+\w+\s+'([^']+\.bicep)'", re.M)


def terraform_resources() -> Counter:
    hcl2 = pytest.importorskip("hcl2")
    out: Counter = Counter()
    for path in sorted(TF.glob("*.tf")):
        for block in hcl2.load(path.open(encoding="utf-8")).get("resource", []):
            for typ, named in block.items():
                out[typ.strip('"')] += len(named)
    return out


def bicep_resources(path: Path = BICEP / "main.bicep") -> Counter:
    """The resources a Bicep file makes, its modules' with them."""
    text = path.read_text(encoding="utf-8")
    out = Counter(t for t, existing in _RESOURCE.findall(text) if not existing)
    for module in _MODULE.findall(text):
        out += bicep_resources(path.parent / module)
    return out


def test_every_terraform_type_has_its_arm_type():
    assert sorted(set(terraform_resources()) - set(ARM_OF)) == []


def test_the_two_templates_declare_the_same_resources(examined):
    tf = Counter()
    for typ, n in terraform_resources().items():
        tf[ARM_OF[typ]] += n
    bicep = bicep_resources()
    examined(sum(bicep.values()), "Bicep resources")
    assert bicep - BICEP_ONLY - JOBS_STEP == tf and tf - (bicep - BICEP_ONLY - JOBS_STEP) == Counter()
    assert all(bicep[t] == n for t, n in BICEP_ONLY.items())


def test_sabotage_a_resource_in_one_template_alone_is_caught():
    tf = Counter()
    for typ, n in terraform_resources().items():
        tf[ARM_OF[typ]] += n
    more = bicep_resources() + Counter({"Microsoft.ManagedIdentity/userAssignedIdentities": 1})
    assert more - BICEP_ONLY != tf


_ONE_ACCOUNT = """resource data 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: 'x'
}

resource files 'Microsoft.Storage/storageAccounts/fileServices@2023-05-01' = {
  parent: data
  name: 'default'
}

resource share 'Microsoft.Storage/storageAccounts/fileServices/shares@2023-05-01' = {
  parent: files
  name: 'data'
}
"""


def test_one_file_service_per_account_that_holds_a_share_is_allowed():
    assert file_services_allowed(_ONE_ACCOUNT) == 1
    assert bicep_only((BICEP / "main.bicep").read_text(encoding="utf-8"))[FILES] == 2


def test_sabotage_a_file_service_on_an_account_with_no_share_fails():
    lone = (
        _ONE_ACCOUNT
        + """
resource other 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: 'y'
}

resource otherFiles 'Microsoft.Storage/storageAccounts/fileServices@2023-05-01' = {
  parent: other
  name: 'default'
}
"""
    )
    with pytest.raises(AssertionError, match="holds no share"):
        file_services_allowed(lone)


def test_sabotage_two_file_services_on_one_account_fail():
    twice = (
        _ONE_ACCOUNT
        + """
resource files2 'Microsoft.Storage/storageAccounts/fileServices@2023-05-01' = {
  parent: data
  name: 'default'
}
"""
    )
    with pytest.raises(AssertionError, match="more than one file service on"):
        file_services_allowed(twice)


def test_sabotage_another_bicep_only_resource_still_fails():
    tf = Counter()
    for typ, n in terraform_resources().items():
        tf[ARM_OF[typ]] += n
    more = bicep_resources() + Counter({"Microsoft.Storage/storageAccounts/queueServices": 1})
    assert more - BICEP_ONLY != tf
