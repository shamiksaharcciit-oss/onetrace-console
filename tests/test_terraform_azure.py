"""The Terraform for Azure (`deploy/terraform/azure`), parsed here as HCL and validated in CI (`deploy-check.yml`): the
store's account never public, TLS 1.2 or later, no shared key (identity alone); the database with no public address,
TLS required and no password (Entra ID); the app's identity holding the store's container and the two secrets alone;
the image by digest, the connection strings from Key Vault, the probes, and the outputs the deploy test reads."""

from __future__ import annotations

from pathlib import Path

import pytest

hcl2 = pytest.importorskip("hcl2")

from tests.terraform_hcl import _one, _q, blocks  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
TF = REPO / "deploy" / "terraform" / "azure"


def _blocks(kind: str) -> dict:
    return blocks(kind, TF)


def test_every_file_parses(examined):
    files = sorted(TF.glob("*.tf"))
    examined(len(files), "Terraform files")
    assert {p.name for p in files} == {"versions.tf", "variables.tf", "main.tf", "outputs.tf"}


def test_the_store_s_account_is_never_public_takes_tls_1_2_and_no_key():
    store = _blocks("resource")[("azurerm_storage_account", "store")]
    assert store["min_tls_version"] == "TLS1_2" and store["https_traffic_only_enabled"] is True
    assert store["allow_nested_items_to_be_public"] is False and store["shared_access_key_enabled"] is False
    container = _blocks("resource")[("azurerm_storage_container", "store")]
    assert container["container_access_type"] == "private"
    data = _blocks("resource")[("azurerm_storage_account", "data")]
    assert data["min_tls_version"] == "TLS1_2" and data["allow_nested_items_to_be_public"] is False


def test_the_database_has_no_public_address_requires_tls_and_no_password():
    r = _blocks("resource")
    db = r[("azurerm_postgresql_flexible_server", "db")]
    assert db["public_network_access_enabled"] is False and db["version"] == "${var.postgres_major_version}"
    auth = _one(db["authentication"])
    assert auth["active_directory_auth_enabled"] is True and auth["password_auth_enabled"] is False
    assert "administrator_password" not in db
    tls = r[("azurerm_postgresql_flexible_server_configuration", "tls")]
    assert (tls["name"], tls["value"]) == ("require_secure_transport", "on")


def test_the_app_s_identity_holds_the_container_and_the_secrets_alone(examined):
    r = _blocks("resource")
    roles = {n: b for (t, n), b in r.items() if t == "azurerm_role_assignment"}
    examined(len(roles), "role assignments")
    #: The jobs step's identity's assignments (start_jobs) are held apart: the Jobs Operator role on each of the three
    #: jobs, and nothing else.
    jobs = {n: roles.pop(n) for n in [n for n, b in roles.items() if "jobs_starter" in str(b.get("principal_id"))]}
    assert {n: (b["scope"], b["role_definition_name"]) for n, b in jobs.items()} == {
        "start_db_role": ("${azurerm_container_app_job.db_role[0].id}", "Container Apps Jobs Operator"),
        "start_init_store": ("${azurerm_container_app_job.init_store.id}", "Container Apps Jobs Operator"),
        "start_index": ("${azurerm_container_app_job.index[0].id}", "Container Apps Jobs Operator"),
    }
    #: The app's identity: the store's container and the vault. The pull identity's one role, on the registry, apart.
    pull = roles.pop("pull")
    assert (pull["scope"], pull["role_definition_name"]) == (
        "${data.azurerm_container_registry.image[0].id}",
        "AcrPull",
    )
    assert pull["principal_id"] == "${azurerm_user_assigned_identity.pull[0].principal_id}"
    assert {(b["scope"], b["role_definition_name"]) for b in roles.values()} == {
        ("${azurerm_storage_container.store.id}", "Storage Blob Data Contributor"),
        ("${var.key_vault_id}", "Key Vault Secrets User"),
    }


def test_the_app_runs_the_image_by_digest_with_secrets_from_key_vault_and_its_probes():
    app = _blocks("resource")[("azurerm_container_app", "console")]
    container = _one(_one(app["template"])["container"])
    assert container["image"] == "${var.image}"
    envs = {e["name"]: e for e in container["env"]}
    assert (
        envs["ONETRACE_CONSOLE_INDEX__DSN"].get("secret_name") == "index-dsn"
        and "value" not in envs["ONETRACE_CONSOLE_INDEX__DSN"]
    )
    assert envs["ONETRACE_CONSOLE_STORAGE__BACKEND"]["value"] == "azure"
    assert {s["name"]: s.get("key_vault_secret_id") for s in app["secret"]} == {
        "index-dsn": "${var.index_dsn_secret_id}",
        "replicas-dsn": "${var.replicas_dsn_secret_id}",
    }
    assert (
        _one(container["liveness_probe"])["path"] == "/healthz"
        and _one(container["readiness_probe"])["path"] == "/readyz"
    )
    variables = (TF / "variables.tf").read_text(encoding="utf-8")
    assert "@sha256:[0-9a-f]{64}$" in variables and "never by a tag" in variables


def test_the_outputs_are_the_ones_the_deploy_test_reads():
    names = {_q(k) for e in hcl2.load((TF / "outputs.tf").open(encoding="utf-8")).get("output", []) for k in e}
    assert names == {
        "store_account_url",
        "store_container",
        "store_prefix",
        "database_host",
        "app_name",
        "app_url",
        "identity_client_id",
        "postgres_role",
        "init_store_job_name",
        "db_role_job_name",
    }


def test_the_environment_is_in_its_subnet_and_the_console_trusts_the_ingress_s_range_alone():
    r = _blocks("resource")
    env = r[("azurerm_container_app_environment", "console")]
    assert env["infrastructure_subnet_id"] == "${var.infrastructure_subnet_id}"
    assert ("azurerm_subnet", "infrastructure") not in _blocks("data")
    app = r[("azurerm_container_app", "console")]
    envs = {e["name"]: e for e in _one(_one(app["template"])["container"])["env"]}
    assert envs["ONETRACE_CONSOLE_TLS_PROXY__TRUSTED"]["value"] == "${jsonencode(var.tls_proxy_trusted)}"
    assert envs["ONETRACE_CONSOLE_SIGN_IN__PUBLIC_URL"]["value"] == "${var.public_url}"
    #: Listening on every address of its container: the ingress reaches it from the environment's subnet. The
    #: image's own configuration names 127.0.0.1, where it would answer no one.
    assert envs["ONETRACE_CONSOLE_HOST"]["value"] == "0.0.0.0"
    variables = (TF / "variables.tf").read_text(encoding="utf-8")
    assert 'variable "infrastructure_subnet_id"' in variables and 'variable "public_url"' in variables
    assert 'startswith(var.public_url, "https://")' in variables


DSN_FORM = "host=<server fqdn> dbname=onetrace user=<name>-console sslmode=verify-full"


def test_the_console_signs_in_to_postgres_with_its_identity_s_token_and_the_dsns_hold_no_password():
    r = _blocks("resource")
    app = r[("azurerm_container_app", "console")]
    envs = {e["name"]: e for e in _one(_one(app["template"])["container"])["env"]}
    assert envs["ONETRACE_CONSOLE_INDEX__AUTH"]["value"] == "entra"
    assert envs["ONETRACE_CONSOLE_REPLICAS__AUTH"]["value"] == "entra"
    assert envs["AZURE_CLIENT_ID"]["value"] == "${azurerm_user_assigned_identity.console.client_id}"
    assert r[("azurerm_user_assigned_identity", "console")]["name"] == "${var.name}-console"
    variables = (TF / "variables.tf").read_text(encoding="utf-8")
    for name in ("index_dsn_secret_id", "replicas_dsn_secret_id"):
        block = variables[variables.index(f'variable "{name}"') :].split("\n}\n", 1)[0]
        assert DSN_FORM in block and "no password" in block, name
    outputs = (TF / "outputs.tf").read_text(encoding="utf-8")
    assert 'output "postgres_role" {\n  value = azurerm_user_assigned_identity.console.name\n}' in outputs


def test_app_role_sql_makes_the_identity_s_role_with_what_the_tables_need_on_onetrace_alone(examined):
    sql = (TF / "app_role.sql").read_text(encoding="utf-8")
    code = "\n".join(line for line in sql.splitlines() if not line.lstrip().startswith("--"))
    examined(len(code.splitlines()), "lines of app_role.sql")
    assert "SELECT * FROM pgaadauth_create_principal(:'role', false, false);" in code
    assert "\\connect onetrace" in code
    assert 'GRANT CONNECT, CREATE, TEMPORARY ON DATABASE onetrace TO :"role";' in code
    assert 'GRANT USAGE, CREATE ON SCHEMA public TO :"role";' in code
    import re

    assert set(re.findall(r"ON DATABASE (\w+)", code)) == {"onetrace"}
    grants = re.findall(r"^GRANT .*$", code, re.M)
    assert len(grants) == 2, grants
    for forbidden in ("ALL PRIVILEGES", "SUPERUSER", "CREATEROLE", "azure_pg_admin", "PASSWORD", "true, "):
        assert forbidden not in code, forbidden
    readme = (TF / "README.md").read_text(encoding="utf-8")
    assert "app_role.sql" in readme and "-v role=<name>-console" in readme and "after `terraform apply`" in readme
    assert "admin group" in readme and "postgres_role" in readme and DSN_FORM in readme


def test_the_state_is_kept_in_blob_storage_by_a_backend_the_deployer_fills():
    terraform = _one(hcl2.load((TF / "versions.tf").open(encoding="utf-8"))["terraform"])
    backend = _one(terraform["backend"])
    assert set(backend) == {'"azurerm"'} and set(backend['"azurerm"']) <= {"__is_block__"}, backend
    readme = (TF / "README.md").read_text(encoding="utf-8")
    for key in (
        "resource_group_name",
        "storage_account_name",
        "container_name",
        "key",
        "use_azuread_auth = true",
        "-backend-config=",
    ):
        assert key in readme, key
    assert "Entra ID" in readme and "encrypted at rest" in readme and "never committed" in readme
    assert "locks the state" in readme
