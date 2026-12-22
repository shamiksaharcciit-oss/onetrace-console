"""The database server's Terraform plans no change on an applied deployment.

A test deployment, planned again with the same inputs, showed two changes to the server it had just made: the
authentication block's tenant (set by Azure, absent from the template) and the availability zone (chosen by Azure
where the template names none). The server names its tenant, as the Entra admin's resources do, and leaves its zone to
Azure. The Bicep names its tenant (`authConfig.tenantId`) and no zone; an ARM deployment keeps no plan to drift from.
"""

from __future__ import annotations

import pytest

from tests.test_bicep import _bicep_block
from tests.test_terraform_azure import _blocks, _one

hcl2 = pytest.importorskip("hcl2")

TENANT = "${data.azurerm_client_config.this.tenant_id}"


def test_the_terraform_server_names_its_tenant_and_leaves_its_zone_to_azure(examined):
    server = _blocks("resource")[("azurerm_postgresql_flexible_server", "db")]
    examined(1, "the database server")
    auth = _one(server["authentication"])
    assert auth.get("tenant_id") == TENANT, auth
    assert auth["active_directory_auth_enabled"] is True and auth["password_auth_enabled"] is False, auth
    lifecycle = _one(server.get("lifecycle", [{}]))
    assert "zone" in [str(x).strip("${}") for x in lifecycle.get("ignore_changes", [])], lifecycle
    assert "zone" not in server, server


def test_the_bicep_server_names_its_tenant_and_no_zone():
    block = _bicep_block("resource db ")
    assert "tenantId: subscription().tenantId" in block
    assert "availabilityZone" not in block
