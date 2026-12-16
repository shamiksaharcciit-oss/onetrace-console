"""Both Azure templates run a workload-profiles environment, its app and jobs on the Consumption profile; the guide
names both subnets' delegations, and says what the region must have.

Azure run 1 found the environment refused its subnet delegated to Microsoft.App/environments, which a
Consumption-only environment doesn't take: a workload-profiles environment does. The database's subnet is delegated to
Microsoft.DBforPostgreSQL/flexibleServers. The storage is zone-redundant, so the region needs availability zones, and
the database's B1ms size can be refused in some regions.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TF = (ROOT / "deploy/terraform/azure/main.tf").read_text(encoding="utf-8")
BICEP = (ROOT / "deploy/bicep/main.bicep").read_text(encoding="utf-8")
GUIDE = (ROOT / "deploy/terraform/azure/README.md").read_text(encoding="utf-8")


def _tf_block(head: str) -> str:
    start = TF.index(head)
    return TF[start : TF.index("\n}\n", start)]


def _bicep_block(head: str) -> str:
    start = BICEP.index(head)
    return BICEP[start : BICEP.index("\n}\n", start)]


def test_terraform_declares_the_consumption_profile_and_the_app_and_both_jobs_use_it():
    env = _tf_block('resource "azurerm_container_app_environment" "console" {')
    assert re.search(
        r'workload_profile \{\s*name\s*=\s*"Consumption"\s*workload_profile_type\s*=\s*"Consumption"\s*\}', env
    )
    for head in (
        'resource "azurerm_container_app" "console" {',
        'resource "azurerm_container_app_job" "init_store" {',
        'resource "azurerm_container_app_job" "db_role" {',
    ):
        assert re.search(r'\n  workload_profile_name\s*=\s*"Consumption"\n', _tf_block(head)), head


def test_bicep_declares_the_consumption_profile_and_the_app_and_both_jobs_use_it():
    env = _bicep_block("resource environment 'Microsoft.App/managedEnvironments@")
    assert "workloadProfiles: [{ name: 'Consumption', workloadProfileType: 'Consumption' }]" in env
    for head in (
        "resource app 'Microsoft.App/containerApps@",
        "resource initStore 'Microsoft.App/jobs@",
        "resource dbRole 'Microsoft.App/jobs@",
    ):
        assert "\n    workloadProfileName: 'Consumption'\n" in _bicep_block(head), head


def test_the_guide_names_both_delegations_and_what_the_region_must_have():
    assert "delegated to `Microsoft.App/environments`" in GUIDE
    assert "delegated to `Microsoft.DBforPostgreSQL/flexibleServers`" in GUIDE
    assert "not delegated" not in GUIDE
    assert "zone-redundant (ZRS), so the region must have availability zones" in GUIDE
    assert "Central India refused it" in GUIDE and "Try another region before changing the template" in GUIDE
