"""The one-off init-store task in each cloud tree: the AWS Terraform (an ECS task definition), the Azure Terraform (a
Container Apps job started by hand) and the Bicep (the same job). Each runs `onetrace-console init-store /data` once,
before the first replica, with the console's own image and the store root's volume, and nothing else: no secret, no
database, no ingress. Each tree names it in an output, for the runbook's one step that starts it. The Bicep's job and
the Azure Terraform's are held to the same settings. Read as text, as the Bicep is; validated and built in CI."""

from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
AWS = REPO / "deploy" / "terraform" / "aws"
AZURE = REPO / "deploy" / "terraform" / "azure"
BICEP = REPO / "deploy" / "bicep" / "main.bicep"

COMMAND = '["python", "-m", "onetrace_console", "init-store", "/data"]'


def _block(text: str, head: str) -> str:
    """One top-level block of a Terraform or Bicep file, from its head to the next top-level line."""
    start = text.index(head)
    rest = text[start + len(head) :]
    m = re.search(r"^(resource|output|variable|data|param|var|module|locals|terraform|provider) ", rest, re.M)
    return head + (rest[: m.start()] if m else rest)


def _tf(tree: Path, name: str) -> str:
    return (tree / name).read_text(encoding="utf-8")


# ---------------------------------------------------------------- AWS


def test_aws_has_an_init_store_task_with_the_console_s_image_and_store_root():
    main = _tf(AWS, "main.tf")
    task = _block(main, 'resource "aws_ecs_task_definition" "init_store" {')
    assert f"command                = {COMMAND}" in task or f"command = {COMMAND}" in task, task
    assert "image                  = var.image" in task or "image = var.image" in task
    assert 'mountPoints            = [{ sourceVolume = "data", containerPath = "/data" }]' in task
    assert "file_system_id     = aws_efs_file_system.data.id" in task
    assert "access_point_id = aws_efs_access_point.data.id" in task
    assert 'user                   = "10001:10001"' in task and "readonlyRootFilesystem = true" in task


def test_aws_s_init_store_task_holds_no_secret_and_serves_nothing():
    task = _block(_tf(AWS, "main.tf"), 'resource "aws_ecs_task_definition" "init_store" {')
    for word in ("secrets", "valueFrom", "portMappings", "DSN", "healthCheck"):
        assert word not in task, word


def test_aws_names_the_init_store_task_in_an_output():
    out = _block(_tf(AWS, "outputs.tf"), 'output "init_store_task_definition_arn" {')
    assert "aws_ecs_task_definition.init_store.arn" in out


# ---------------------------------------------------------------- Azure, Terraform and Bicep


def _azure_job() -> str:
    return _block(_tf(AZURE, "main.tf"), 'resource "azurerm_container_app_job" "init_store" {')


def _bicep_job() -> str:
    return _block(BICEP.read_text(encoding="utf-8"), "resource initStore 'Microsoft.App/jobs@2024-03-01' = {")


def test_azure_has_an_init_store_job_started_by_hand_and_never_retried():
    job = _azure_job()
    assert "manual_trigger_config {" in job
    assert "replica_retry_limit          = 0" in job or "replica_retry_limit = 0" in job
    assert "container_app_environment_id = azurerm_container_app_environment.console.id" in job
    assert f"command = {COMMAND}" in job, job
    assert "image   = var.image" in job or "image = var.image" in job
    assert "storage_name = azurerm_container_app_environment_storage.data.name" in job
    assert 'path = "/data"' in job


def test_azure_s_init_store_job_holds_no_secret_and_serves_nothing():
    job = _azure_job()
    for word in ("secret", "ingress", "DSN", "azurerm_user_assigned_identity.console"):
        assert word not in job, word


def test_the_bicep_has_the_same_job():
    job = _bicep_job()
    assert "triggerType: 'Manual'" in job
    assert "replicaRetryLimit: 0" in job
    assert "environmentId: environment.id" in job
    assert "command: [ 'python', '-m', 'onetrace_console', 'init-store', '/data' ]" in job, job
    assert "image: image" in job
    assert "storageName: environmentStorage.name" in job and "storageType: 'AzureFile'" in job
    assert "mountPath: '/data'" in job
    for word in ("secrets", "ingress", "DSN"):
        assert word not in job, word
    #: Its one identity, where a registry is named, is the pull identity: never the console's.
    assert "identity.id" not in job.replace("pullIdentity.id", "")


def test_azure_and_the_bicep_name_the_job_in_an_output():
    assert "azurerm_container_app_job.init_store.name" in _block(
        _tf(AZURE, "outputs.tf"), 'output "init_store_job_name" {'
    )
    assert re.search(r"^output initStoreJobName string = initStore\.name$", BICEP.read_text(encoding="utf-8"), re.M)


def test_aws_s_init_store_task_runs_as_a_role_of_its_own():
    main = _tf(AWS, "main.tf")
    task = _block(main, 'resource "aws_ecs_task_definition" "init_store" {')
    assert re.search(r"^\s+task_role_arn\s+= aws_iam_role\.init_store\.arn$", task, re.M), task
    #: The image pull and the logs: the console's execution role, unchanged.
    assert re.search(r"^\s+execution_role_arn\s+= aws_iam_role\.execution\.arn$", task, re.M)
    role = _block(main, 'resource "aws_iam_role" "init_store" {')
    assert "assume_role_policy = data.aws_iam_policy_document.assume_tasks.json" in role
    attached = _block(main, 'resource "aws_iam_role_policy" "init_store" {')
    assert "aws_iam_role.init_store.id" in attached and "data.aws_iam_policy_document.init_store.json" in attached


def test_aws_s_init_store_role_may_only_mount_and_write_the_store_s_access_point():
    """EFS names the file system as the resource and the access point by a condition: the two actions the access
    point's IAM authorization needs, on that file system, through that access point alone."""
    doc = _block(_tf(AWS, "main.tf"), 'data "aws_iam_policy_document" "init_store" {')
    assert doc.count("statement {") == 1, doc
    actions = re.search(r"actions\s+= \[([^\]]*)\]", doc)
    assert actions and sorted(a.strip().strip('"') for a in actions.group(1).split(",")) == [
        "elasticfilesystem:ClientMount",
        "elasticfilesystem:ClientWrite",
    ], doc
    assert re.search(r"resources\s+= \[aws_efs_file_system\.data\.arn\]", doc), doc
    assert (
        'variable = "elasticfilesystem:AccessPointArn"' in doc and "values   = [aws_efs_access_point.data.arn]" in doc
    )
    assert 'test     = "StringEquals"' in doc
    for word in ("s3:", "secretsmanager", "logs:", "*"):
        assert word not in doc, word


def test_aws_names_the_init_store_role_in_an_output():
    out = _block(_tf(AWS, "outputs.tf"), 'output "init_store_task_role_arn" {')
    assert "aws_iam_role.init_store.arn" in out
