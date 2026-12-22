"""The Bicep (`deploy/bicep/main.bicep`), the same deployment as deploy/terraform/azure: read here as text, with no Bicep
parser on this machine, and built in CI (`bicep build`, deploy-check.yml). Its brackets balance; each resource names
its API version; the store's account is never public, takes TLS 1.2 or later and no shared key; the database has no
public address, requires TLS and takes no password; the app's identity holds the store's container and the two
secrets alone, by the built-in roles' fixed ids; the connection strings are Key Vault references; and its outputs
are the deploy test's, the Terraform's by the same names in Bicep's case."""

from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
BICEP = REPO / "deploy" / "bicep" / "main.bicep"


def _text() -> str:
    return BICEP.read_text(encoding="utf-8")


def _code() -> str:
    """The text with each comment and each string's contents taken out, so brackets are read as code."""
    out = re.sub(r"//[^\n]*", "", _text())
    return re.sub(r"'(?:\\'|[^'])*'", "''", out)


def test_the_brackets_balance_and_each_resource_names_its_api_version(examined):
    code = _code()
    for a, b in ("{}", "[]", "()"):
        depth = 0
        for ch in code:
            depth += (ch == a) - (ch == b)
            assert depth >= 0, (a, b)
        assert depth == 0, (a, b)
    resources = re.findall(r"^resource (\w+) '([\w./]+)@(\d{4}-\d{2}-\d{2}(?:-preview)?)'", _text(), re.M)
    examined(len(resources), "resources")
    assert len(resources) == len(re.findall(r"^resource ", _text(), re.M)) >= 15


def test_the_store_is_never_public_takes_tls_1_2_and_no_key_and_the_database_no_password():
    text = _text()
    for line in (
        "minimumTlsVersion: 'TLS1_2'",
        "allowBlobPublicAccess: false",
        "allowSharedKeyAccess: false",
        "properties: { publicAccess: 'None' }",
        "publicNetworkAccess: 'Disabled'",
        "passwordAuth: 'Disabled'",
        "activeDirectoryAuth: 'Enabled'",
        "name: 'require_secure_transport'",
        "properties: { value: 'on', source: 'user-override' }",
    ):
        assert line in text, line
    assert "administratorLoginPassword" not in text


def test_the_app_s_identity_holds_the_container_and_the_secrets_alone(examined):
    text = _text()
    assignments = re.findall(
        r"resource \w+ 'Microsoft.Authorization/roleAssignments@[\d-]+' = (?:if \(.*?\) )?\{\n  scope: (\w+)\n(.*?)\n\}",
        text,
        re.S,
    )
    #: The jobs step's identity's assignments (startJobs) are held apart, below; every other is as it was.
    roles = [scope for scope, body in assignments if "jobsStarter" not in body]
    jobs = [
        (scope, re.search(r"principalId: (.+)", body).group(1), re.search(r"roleDefinitions', (\w+)\)", body).group(1))
        for scope, body in assignments
        if "jobsStarter" in body
    ]
    examined(len(roles) + len(jobs), "role assignments")
    #: In the file's order: the app's identity on the store's container, the pull identity on the registry, the app's
    #: identity on the vault.
    assert roles == ["container", "registry", "vault"]
    #: The jobs step's identity: the Jobs Operator role on each of the three jobs, and nothing else; no other principal
    #: holds that role.
    assert jobs == [
        ("dbRole", "startJobs ? jobsStarter!.properties.principalId : null", "jobsOperator"),
        ("initStore", "jobsStarter!.properties.principalId", "jobsOperator"),
        ("indexJob", "jobsStarter!.properties.principalId", "jobsOperator"),
    ]
    assert [scope for scope, body in assignments if "jobsOperator" in body and "jobsStarter" not in body] == []
    assert "var storageBlobDataContributor = 'ba92f5b4-2d11-453d-a403-e96b0029c9fe'" in text
    assert "var keyVaultSecretsUser = '4633458b-17de-408a-b874-0445c86b69e6'" in text


def test_the_app_takes_its_connection_strings_from_key_vault_and_its_probes():
    text = _text()
    assert "{ name: 'ONETRACE_CONSOLE_INDEX__DSN', secretRef: 'index-dsn' }" in text
    assert "{ name: 'index-dsn', keyVaultUrl: indexDsnSecretUri, identity: identity.id }" in text
    assert "httpGet: { path: '/healthz', port: 8080 }" in text and "httpGet: { path: '/readyz', port: 8080 }" in text


def test_the_outputs_are_the_terraform_s_by_the_same_names():
    got = re.findall(r"^output (\w+) ", _text(), re.M)
    terraform = [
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
    ]
    assert [re.sub(r"(?<!^)(?=[A-Z])", "_", g).lower() for g in got] == terraform


def test_the_environment_is_in_its_subnet_and_the_console_trusts_the_ingress_s_range_alone():
    text = _text()
    assert "param infrastructureSubnetId string" in text and "param publicUrl string" in text
    assert "vnetConfiguration: {\n      infrastructureSubnetId: infrastructureSubnetId\n    }" in text
    assert re.findall(r"^ *\{ name: 'ONETRACE_CONSOLE_TLS_PROXY__TRUSTED', value: (.+) \}$", text, re.M) == [
        "string(tlsProxyTrusted)"
    ]
    assert re.findall(r"^param tlsProxyTrusted (.+)$", text, re.M) == ["array = ['100.100.0.0/17']"]
    assert "{ name: 'ONETRACE_CONSOLE_SIGN_IN__PUBLIC_URL', value: publicOrigin }" in text
    #: The deployer's custom domain, or the app's own address once the environment gives its domain (the button's).
    assert (
        "var publicOrigin = empty(publicUrl) ? 'https://${name}-app.${environment.properties.defaultDomain}' : publicUrl"
        in text
    )
    assert re.findall(r"^param publicUrl (.+)$", text, re.M) == ["string = ''"]
    #: Listening on every address of its container, as the Terraform's app does.
    assert "{ name: 'ONETRACE_CONSOLE_HOST', value: '0.0.0.0' }" in text
    assert text.count("TLS_PROXY__TRUSTED") == 1
    assert "resource infrastructureSubnet " not in text


def test_the_console_signs_in_to_postgres_with_its_identity_s_token_and_the_dsns_hold_no_password():
    text = _text()
    assert "{ name: 'ONETRACE_CONSOLE_INDEX__AUTH', value: 'entra' }" in text
    assert "{ name: 'ONETRACE_CONSOLE_REPLICAS__AUTH', value: 'entra' }" in text
    assert "output postgresRole string = identity.name" in text
    form = "host=<server fqdn> dbname=onetrace user=<name>-console sslmode=verify-full"
    for param in ("indexDsnSecretUri", "replicasDsnSecretUri"):
        before = text[: text.index(f"param {param} string")].rsplit("@description(", 1)[1]
        assert form in before and "no password" in before, param


# ---------------------------------------------------------------- a private registry, optional, the same in both

AZURE = REPO / "deploy" / "terraform" / "azure"
#: AcrPull, the built-in role that may pull images and nothing else.
ACR_PULL = "7f951dda-4ed3-4680-a7ca-43fe172d538d"


def _tf_block(head: str) -> str:
    text = (AZURE / "main.tf").read_text(encoding="utf-8")
    start = text.index(head)
    rest = text[start + len(head) :]
    m = re.search(r"^(resource|data|output|variable|locals) ", rest, re.M)
    return head + (rest[: m.start()] if m else rest)


def _bicep_block(head: str) -> str:
    text = _text()
    start = text.index(head)
    rest = text[start + len(head) :]
    m = re.search(r"^(resource|output|param|var|module)\b", rest, re.M)
    return head + (rest[: m.start()] if m else rest)


def test_the_registry_is_an_optional_input_in_both():
    variables = (AZURE / "variables.tf").read_text(encoding="utf-8")
    block = variables[variables.index('variable "registry_name"') :].split("\n}\n", 1)[0]
    assert 'default     = ""' in block, block
    assert re.search(r"^param registryName string = ''$", _text(), re.M)


def test_a_pull_identity_holds_acr_pull_on_that_registry_alone_in_both():
    ident = _tf_block('resource "azurerm_user_assigned_identity" "pull" {')
    assert 'count               = var.registry_name == "" ? 0 : 1' in ident, ident
    registry = _tf_block('data "azurerm_container_registry" "image" {')
    assert "name                = var.registry_name" in registry
    assert "resource_group_name = var.resource_group_name" in registry
    role = _tf_block('resource "azurerm_role_assignment" "pull" {')
    assert 'role_definition_name = "AcrPull"' in role
    assert "scope                = data.azurerm_container_registry.image[0].id" in role
    assert "principal_id         = azurerm_user_assigned_identity.pull[0].principal_id" in role

    assert f"var acrPull = '{ACR_PULL}'" in _text()
    assert (
        "resource pullIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = if (usePrivateRegistry) {"
        in _text()
    )
    assert (
        "resource registry 'Microsoft.ContainerRegistry/registries@2023-07-01' existing = if (usePrivateRegistry) {"
        in _text()
    )
    bicep_role = _bicep_block(
        "resource pullRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (usePrivateRegistry) {"
    )
    assert "scope: registry" in bicep_role and "acrPull)" in bicep_role
    assert "principalId: pullIdentity!.properties.principalId" in bicep_role


def test_the_app_and_the_init_job_pull_through_it_in_both():
    for head in ('resource "azurerm_container_app" "console" {', 'resource "azurerm_container_app_job" "init_store" {'):
        block = _tf_block(head)
        assert 'dynamic "registry" {' in block and "for_each = data.azurerm_container_registry.image" in block, head
        assert "identity = azurerm_user_assigned_identity.pull[0].id" in block, head
    app = _tf_block('resource "azurerm_container_app" "console" {')
    assert (
        "identity_ids = concat([azurerm_user_assigned_identity.console.id], azurerm_user_assigned_identity.pull[*].id)"
        in app
    )
    job = _tf_block('resource "azurerm_container_app_job" "init_store" {')
    assert 'dynamic "identity" {' in job and "for_each = azurerm_user_assigned_identity.pull" in job
    assert "azurerm_user_assigned_identity.console" not in job

    pulls = "registries: usePrivateRegistry ? [ { server: registry!.properties.loginServer, identity: pullIdentity.id } ] : []"
    for head in (
        "resource app 'Microsoft.App/containerApps@2024-03-01' = {",
        "resource initStore 'Microsoft.App/jobs@2024-03-01' = {",
    ):
        assert pulls in _bicep_block(head), head
    job = _bicep_block("resource initStore 'Microsoft.App/jobs@2024-03-01' = {")
    assert (
        "identity: usePrivateRegistry ? { type: 'UserAssigned', userAssignedIdentities: { '${pullIdentity.id}': {} } } : null"
        in job
    )
    assert "identity.id" not in job.replace("pullIdentity.id", "")


# ------------------------------------- a conditional resource's runtime properties, read only under its own condition

#: The one condition the private registry's resources and every use of them are written with.
PRIVATE_REGISTRY = "usePrivateRegistry"
#: What a use gives when the private registry is off: nothing to pull through, no identity to add.
EMPTY = ("[]", "{}", "null")


def _conditional_resources() -> dict[str, str]:
    """Each resource deployed (or read) only under a condition, by name, with its condition's text."""
    return dict(re.findall(r"^resource (\w+) '[^']+'(?: existing)? = if \((.+?)\) \{$", _text(), re.M))


def test_the_private_registry_s_condition_is_written_once_and_every_resource_of_it_reads_that():
    text = _text()
    assert re.search(rf"^var {PRIVATE_REGISTRY} = !empty\(registryName\)$", text, re.M)
    #: registryName is read in two places alone: the condition, and the registry's own name.
    assert text.count("registryName") == 3, "the param, the condition and the registry's name"
    assert re.search(r"^  name: registryName$", _bicep_block("resource registry "), re.M)
    assert _conditional_resources() == {
        "pullIdentity": PRIVATE_REGISTRY,
        "registry": PRIVATE_REGISTRY,
        "pullRole": PRIVATE_REGISTRY,
        #: The database role's bootstrap identity and its job, where the template makes the role (createDbRole).
        "dbBootstrap": "createDbRole",
        "dbRole": "createDbRole",
        #: The jobs step (startJobs, the button's): its identity, its three role assignments, the step, and the index job.
        "jobsStarter": "startJobs",
        "startDbRole": "startJobs && createDbRole",
        "startInitStore": "startJobs",
        "startIndex": "startJobs",
        "startJobsStep": "startJobs",
        "indexJob": "startJobs",
    }


def test_a_conditional_resource_s_properties_are_read_only_where_its_own_condition_holds(examined):
    """The compiler warns (BCP318) on a runtime property of a resource that may not exist. A read is right only where
    the resource's own condition is known to hold: inside a resource deployed under that same condition, or in the
    true branch of a conditional expression on it. There the non-null assertion says so; a bare read is refused, and so
    is an assertion anywhere else."""
    conditional = _conditional_resources()
    code = re.sub(r"//[^\n]*", "", _text())
    reads = 0
    for name, condition in conditional.items():
        assert not re.search(rf"\b{name}\.properties\b", code), f"{name}'s properties read with no assertion"
        for m in re.finditer(rf"\b{name}(!|\.\?)", code):
            reads += 1
            line_start = code.rfind("\n", 0, m.start()) + 1
            line = code[line_start : code.find("\n", m.start())]
            at = m.start() - line_start
            heads = re.findall(r"^resource \w+ '[^']+'(?: existing)? = (?:if \((.+?)\) )?\{$", code[: m.start()], re.M)
            in_resource_under_it = heads and heads[-1] == condition
            branch = re.search(rf"{re.escape(condition)} \? (.*) : ({'|'.join(map(re.escape, EMPTY))})\)?$", line)
            in_true_branch = branch and branch.start(1) <= at < branch.end(1)
            assert in_resource_under_it or in_true_branch, f"{name} read outside its condition: {line.strip()}"
    examined(reads, "guarded reads of a conditional resource")
    #: The registry's three, and the role job's six of its bootstrap identity (createDbRole): its admin's id and name,
    #: and in the job its id, name and client id. The jobs step's four (startJobs): the index job's registry, and the
    #: jobs step identity's principal id in its three role assignments.
    assert reads == 13


def test_with_the_private_registry_on_its_parts_are_used_and_with_it_off_nothing_of_it_is():
    """Each use of the registry or the pull identity is a conditional expression on the one condition: its true branch
    (registryName given) names them, its false branch (registryName empty) is empty and names neither."""
    uses = re.findall(rf"{PRIVATE_REGISTRY} \? (.+?) : ({'|'.join(map(re.escape, EMPTY))})\)?$", _text(), re.M)
    #: The app's and the init-store job's identity and registry, and the role job's (createDbRole) the same two; and
    #: the index job's (startJobs) the same two.
    assert len(uses) == 8, uses
    for on, off in uses:
        assert "pullIdentity" in on, on
        assert off in EMPTY and "pullIdentity" not in off and "registry" not in off
    code = re.sub(r"//[^\n]*", "", _text())
    for name in [n for n, c in _conditional_resources().items() if c == PRIVATE_REGISTRY]:
        for line in re.findall(rf"^.*\b{name}\b.*$", code, re.M):
            if line.startswith(("@", "resource ", "  scope: ", "  name: guid(", "    principalId: ")):
                continue
            assert f"{PRIVATE_REGISTRY} ?" in line, f"{name} used outside the condition: {line.strip()}"


def test_create_db_role_without_the_job_s_image_fails_the_deployment_as_the_terraform_s_precondition_does():
    text = _text()
    assert (
        "var dbRoleJobImageChecked = createDbRole && empty(dbRoleJobImage) ? fail('createDbRole is true: "
        "dbRoleJobImage must name the role job\\'s image by its digest.') : dbRoleJobImage"
    ) in text
    assert "image: dbRoleJobImageChecked" in text and "image: dbRoleJobImage\n" not in text
