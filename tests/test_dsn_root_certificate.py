"""Every connection string the deploy files give carries `sslrootcert=system` beside `sslmode=verify-full`.

With `sslmode=verify-full` and no `sslrootcert`, libpq looks for `~/.postgresql/root.crt` and refuses without it; the
image holds none. `sslrootcert=system` checks the server's certificate against the system's trusted roots.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILES = (
    "deploy/terraform/azure/variables.tf",
    "deploy/terraform/azure/README.md",
    "deploy/bicep/main.bicep",
    "deploy/azure-button/main.bicep",
)


def test_each_verify_full_connection_string_names_the_system_roots(examined):
    forms = {
        (f, m.start()): m.group(1)
        for f in FILES
        for m in re.finditer(r"(?<!`)(sslmode=verify-full[^\n\"'`]*)", (ROOT / f).read_text(encoding="utf-8"))
    }
    examined(len(forms), "connection strings in the Azure deploy files")
    assert len(forms) == 8
    assert {k: v for k, v in forms.items() if not v.startswith("sslmode=verify-full sslrootcert=system")} == {}
