"""The Azure guide (deploy/terraform/azure/README.md) starts the console's two jobs by hand, on both its paths (the
Terraform's steps, and the Bicep's section): the role job, then init-store, each waited for until its run reads
Succeeded before the app is expected ready, with the exact commands. The Deploy to Azure button does the same itself
(`startJobs`, tests/test_start_jobs.py); the guides keep `startJobs` off.
"""

from __future__ import annotations

from pathlib import Path

import pytest

GUIDE = Path(__file__).resolve().parent.parent / "deploy" / "terraform" / "azure" / "README.md"
#: The newest run's status, as each guide reads it.
STATUS = '--query "max_by([], &properties.startTime).properties.status" -o tsv'
TERRAFORM = [
    'az containerapp job start --name "$(terraform output -raw db_role_job_name)" --resource-group <resource group>',
    'az containerapp job execution list --name "$(terraform output -raw db_role_job_name)" '
    f"--resource-group <resource group> {STATUS}",
    'az containerapp job start --name "$(terraform output -raw init_store_job_name)" --resource-group <resource group>',
    'az containerapp job execution list --name "$(terraform output -raw init_store_job_name)" '
    f"--resource-group <resource group> {STATUS}",
]
BICEP = [
    "az containerapp job start --name <dbRoleJobName> --resource-group <resource group>",
    f"az containerapp job execution list --name <dbRoleJobName> --resource-group <resource group> {STATUS}",
    "az containerapp job start --name <initStoreJobName> --resource-group <resource group>",
    f"az containerapp job execution list --name <initStoreJobName> --resource-group <resource group> {STATUS}",
]
WAIT = "Wait until it reads `Succeeded` before going on; the app is not ready until both jobs have succeeded."


def _parts() -> dict[str, str]:
    text = " ".join(GUIDE.read_text(encoding="utf-8").replace("\\\n", " ").split())
    head, _, bicep = text.partition("### The Bicep")
    return {"terraform": head, "bicep": bicep}


@pytest.mark.parametrize(("path", "commands"), [("terraform", TERRAFORM), ("bicep", BICEP)])
def test_each_path_starts_the_role_job_then_init_store_and_waits_for_each(path, commands, examined):
    part = _parts()[path]
    found = [part.find(c) for c in commands]
    examined(len(commands), f"the {path} path's job commands")
    assert [f >= 0 for f in found] == [True] * len(commands), [c for c, f in zip(commands, found) if f < 0]
    assert found == sorted(found)
    assert part.count(WAIT) >= 2


#: The Terraform's own jobs step (start_jobs), named where the hand steps begin.
START_JOBS = (
    "Or set `start_jobs = true`: the template then starts the role job, init-store and the index job itself and waits "
    "for each to succeed before the app is made, as the Deploy to Azure button does; the steps below are for the "
    "default, `false`."
)


def test_the_terraform_path_names_start_jobs_before_its_hand_steps(examined):
    part = _parts()["terraform"]
    examined(1, "the Terraform path's start_jobs sentence")
    assert [START_JOBS in part, 0 <= part.find(START_JOBS) < part.find(TERRAFORM[0])] == [True, True]
