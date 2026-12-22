"""Every ONETRACE_CONSOLE_* value each deploy template gives is read by the console as its setting.

The console reads its variables through config_env.overlay against the default config, and refuses to start on a
value that isn't its setting's type: a setting that is a string or null (audit.head_location) takes its text as
written, or a quoted JSON string as that string. Each template's values are read here the same way. A value the template takes from elsewhere (a variable,
a resource's attribute) is read with a stand-in: plain text where the template passes it as it is, a JSON list where
it encodes it (`jsonencode`, Bicep's `string`). Secrets (a Key Vault or Secrets Manager reference) carry no value here.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from onetrace_console import config_env
from onetrace_console.config import Config

ROOT = Path(__file__).resolve().parents[1]
TERRAFORM = {
    "azure": ROOT / "deploy/terraform/azure/main.tf",
    "aws": ROOT / "deploy/terraform/aws/main.tf",
}
BICEP = ROOT / "deploy/bicep/main.bicep"
TEXT_STAND_IN = "stand-in"
LIST_STAND_IN = '["10.0.0.0/23"]'


def _terraform_value(expr: str) -> str | None:
    expr = expr.strip().rstrip(",").strip()
    if m := re.fullmatch(r'"((?:[^"\\]|\\.)*)"', expr):
        return json.loads(f'"{m.group(1)}"')
    if m := re.fullmatch(r"jsonencode\((.*)\)", expr, re.S):
        inner = m.group(1).strip()
        if lit := re.fullmatch(r'"((?:[^"\\]|\\.)*)"', inner):
            return json.dumps(json.loads(f'"{lit.group(1)}"'))
        return LIST_STAND_IN
    return TEXT_STAND_IN


def _terraform(path: Path) -> list[tuple[str, str, str]]:
    text = path.read_text(encoding="utf-8")
    found = []
    # an env block: name = "..." then value = ... on the next line
    for m in re.finditer(r'name\s*=\s*"(ONETRACE_CONSOLE_\w+)"\s*\n\s*value\s*=\s*(.+)', text):
        found.append(
            (f"{path.relative_to(ROOT).as_posix()}:{text[: m.start()].count(chr(10)) + 1}", m.group(1), m.group(2))
        )
    # an inline object: { name = "...", value = ... }
    for m in re.finditer(r'\{\s*name\s*=\s*"(ONETRACE_CONSOLE_\w+)"\s*,\s*value\s*=\s*(.+?)\s*\}\s*,?\s*$', text, re.M):
        found.append(
            (f"{path.relative_to(ROOT).as_posix()}:{text[: m.start()].count(chr(10)) + 1}", m.group(1), m.group(2))
        )
    return [(where, name, _terraform_value(expr)) for where, name, expr in found]


def _bicep_value(expr: str) -> str:
    expr = expr.strip()
    if m := re.fullmatch(r"'((?:[^'\\]|\\.)*)'", expr):
        return m.group(1).replace("\\'", "'").replace("\\\\", "\\")
    if expr.startswith("string("):
        return LIST_STAND_IN
    return TEXT_STAND_IN


def _bicep() -> list[tuple[str, str, str]]:
    text = BICEP.read_text(encoding="utf-8")
    return [
        (
            f"{BICEP.relative_to(ROOT).as_posix()}:{text[: m.start()].count(chr(10)) + 1}",
            m.group(1),
            _bicep_value(m.group(2)),
        )
        for m in re.finditer(r"\{\s*name:\s*'(ONETRACE_CONSOLE_\w+)',\s*value:\s*(.+?)\s*\}\s*$", text, re.M)
    ]


def _all() -> list[tuple[str, str, str]]:
    return _terraform(TERRAFORM["azure"]) + _terraform(TERRAFORM["aws"]) + _bicep()


def test_the_templates_values_are_found(examined):
    found = _all()
    examined(len(found), "template values")
    by_file = {where.split(":")[0] for where, _, _ in found}
    assert by_file == {
        "deploy/terraform/azure/main.tf",
        "deploy/terraform/aws/main.tf",
        "deploy/bicep/main.bicep",
    }
    names = {name for _, name, _ in found}
    assert "ONETRACE_CONSOLE_AUDIT__HEAD_LOCATION" in names and "ONETRACE_CONSOLE_TLS_PROXY__TRUSTED" in names


@pytest.mark.parametrize("where,name,value", _all(), ids=lambda v: v if isinstance(v, str) and ":" in v else None)
def test_each_value_a_template_gives_is_one_the_console_takes(where, name, value, examined):
    examined(1, f"{name} at {where}")
    try:
        config_env.overlay({name: value}, Config())
    except ValueError as e:
        pytest.fail(f"{where}: the console refuses {name}={value!r}: {e}")


def test_the_audit_heads_location_is_read_as_its_path():
    for where, name, value in _all():
        if name == "ONETRACE_CONSOLE_AUDIT__HEAD_LOCATION":
            over, _ = config_env.overlay({name: value}, Config())
            assert over["audit"]["head_location"] == "/audit-heads/heads.jsonl", where


#: The address Container Apps' ingress was observed connecting from (workload profiles environment): inside the range
#: Microsoft's "Configure Virtual Networks in Azure Container Apps Environments" lists as reserved, 100.100.0.0/17.
RESERVED_INGRESS = "100.100.0.0/17"


def _raw(path: Path, name: str) -> list[str]:
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".bicep":
        return re.findall(rf"\{{\s*name:\s*'{name}',\s*value:\s*(.+?)\s*\}}\s*$", text, re.M)
    return [m.group(1) for m in re.finditer(rf'name\s*=\s*"{name}"\s*\n\s*value\s*=\s*(.+)', text)]


def test_both_azure_templates_trust_the_ingress_s_input_alone_never_the_subnet(examined):
    inputs = {TERRAFORM["azure"]: "jsonencode(var.tls_proxy_trusted)", BICEP: "string(tlsProxyTrusted)"}
    for path, wanted in inputs.items():
        values = _raw(path, "ONETRACE_CONSOLE_TLS_PROXY__TRUSTED")
        examined(len(values), f"trusted proxies in {path.name}")
        assert values == [wanted], (path, values)
    declared = {
        "variables.tf": (ROOT / "deploy/terraform/azure/variables.tf").read_text(encoding="utf-8"),
        "main.bicep": BICEP.read_text(encoding="utf-8"),
    }
    for name, text in declared.items():
        assert "observed on Container Apps (run 1c" in text and "not documented by Microsoft" in text, name
        assert "Configure Virtual Networks" in text and RESERVED_INGRESS in text, name


def test_the_database_size_and_its_admin_s_name_are_inputs(examined):
    variables = (ROOT / "deploy/terraform/azure/variables.tf").read_text(encoding="utf-8")
    main = TERRAFORM["azure"].read_text(encoding="utf-8")
    bicep = BICEP.read_text(encoding="utf-8")
    examined(3, "files")
    assert re.search(r'variable "postgres_sku" \{[^}]*default\s*=\s*"B_Standard_B1ms"', variables, re.S)
    assert re.search(
        r'variable "postgres_entra_admin_name" \{[^}]*default\s*=\s*"onetrace-console-admins"', variables, re.S
    )
    assert "sku_name                      = var.postgres_sku" in main
    assert "principal_name      = var.postgres_entra_admin_name" in main
    assert '"onetrace-console-admins"' not in main and '"B_Standard_B1ms"' not in main
    assert re.search(r"param postgresSku string = 'Standard_B1ms'", bicep)
    assert re.search(r"param postgresEntraAdminName string = 'onetrace-console-admins'", bicep)
    assert "sku: { name: postgresSku, tier: postgresSkuTier }" in bicep
    assert "principalName: postgresEntraAdminName" in bicep


def test_the_guide_names_the_size_check_the_admin_s_name_and_the_storage_keys():
    guide = (ROOT / "deploy/terraform/azure/README.md").read_text(encoding="utf-8")
    assert "az postgres flexible-server list-skus --location <region>" in guide
    assert "SkuNotAvailable" in guide and "postgres_sku" in guide
    assert "postgres_entra_admin_name" in guide and "display name" in guide
    assert "shared-key access" in guide and "Terraform's state" in guide


def test_the_chart_says_a_setting_with_no_default_is_given_as_a_quoted_json_string():
    for path in (ROOT / "deploy/helm/onetrace-console/values.yaml", ROOT / "deploy/helm/README.md"):
        text = path.read_text(encoding="utf-8")
        assert "audit.head_location" in text and "'\"/audit-heads/heads.jsonl\"'" in text, path
