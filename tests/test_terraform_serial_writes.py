"""The Azure Terraform (deploy/terraform/azure) writes one thing at a time to a resource that takes one operation at a
time, as the button's template does (tests/test_bicep_serial_writes.py; run 2, 17 Dec).

1. The PostgreSQL flexible server's children go in order: the setting, the database, the people's Entra admin, then the
   bootstrap identity's admin, each depending, directly or through the chain, on every one before it.
2. The Container Apps environment's two storages go one after the other.

A dependency is a `depends_on` entry or a reference in any of the block's expressions, as Terraform reads both.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

hcl2 = pytest.importorskip("hcl2")

from tests.terraform_hcl import blocks  # noqa: E402

FOLDER = Path(__file__).resolve().parent.parent / "deploy" / "terraform" / "azure"
SERVER_CHILDREN = [
    "azurerm_postgresql_flexible_server_configuration.tls",
    "azurerm_postgresql_flexible_server_database.console",
    "azurerm_postgresql_flexible_server_active_directory_administrator.admin",
    "azurerm_postgresql_flexible_server_active_directory_administrator.bootstrap",
]
STORAGES = [
    "azurerm_container_app_environment_storage.audit_heads",
    "azurerm_container_app_environment_storage.data",
]


def _waits() -> dict[str, set[str]]:
    """Each resource's address and every resource address it waits for, directly or through the chain."""
    resources = {f"{t}.{n}": body for (t, n), body in blocks("resource", FOLDER).items()}
    direct = {
        address: {f"{t}.{n}" for t, n in re.findall(r"\b(azurerm_[a-z_]+)\.([a-z_0-9]+)\b", json.dumps(body))}
        & set(resources) - {address}
        for address, body in resources.items()
    }
    done: dict[str, set[str]] = {}

    def reach(address: str) -> set[str]:
        if address not in done:
            done[address] = set()
            for d in direct.get(address, ()):
                done[address] |= {d} | reach(d)
        return done[address]

    return {address: reach(address) for address in direct}


@pytest.mark.parametrize(("name", "chain"), [("the server's children", SERVER_CHILDREN), ("the storages", STORAGES)])
def test_each_waits_for_every_one_before_it(name, chain, examined):
    waits = _waits()
    examined(len(chain), name)
    assert {a: sorted(set(chain[:i]) - waits[a]) for i, a in enumerate(chain) if set(chain[:i]) - waits[a]} == {}
