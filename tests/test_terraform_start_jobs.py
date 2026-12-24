"""The Azure Terraform's own jobs step, as the Bicep's (`startJobs`, tests/test_start_jobs.py): with `start_jobs`, an
identity of its own holding the built-in Container Apps Jobs Operator role on each of the three jobs and nothing else
starts the role job, init-store and the index job in that order, through the same script (deploy/bicep/start_jobs.sh),
and waits for each to succeed before the console's app is made. Off by default: the Azure guide starts them by hand.

Read from the .tf files (tests/terraform_hcl.py), as Terraform reads them.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

hcl2 = pytest.importorskip("hcl2")

from tests.terraform_hcl import blocks  # noqa: E402

FOLDER = Path(__file__).resolve().parent.parent / "deploy" / "terraform" / "azure"
JOBS_OPERATOR = "b9a307c4-5aa3-4b52-ba60-2b17c136cd7b"
JOBS = ("db_role", "init_store", "index")


def _resources() -> dict:
    return blocks("resource", FOLDER)


def _one(kind: str, name: str) -> dict:
    found = _resources()
    assert (kind, name) in found, f"no {kind}.{name}"
    return found[(kind, name)]


def _text(body) -> str:
    return json.dumps(body)


def test_the_step_is_off_by_default_and_takes_the_cli_version(examined):
    #: The reader gives a variable's fields by (variable, field).
    variables = blocks("variable", FOLDER)
    start = {field: value for (name, field), value in variables.items() if name == "start_jobs"}
    cli = {field: value for (name, field), value in variables.items() if name == "az_cli_version"}
    examined(2, "the step's variables")
    assert (start.get("type"), start.get("default")) == ("bool", False)
    assert cli.get("default") == "2.67.0"


def test_the_identity_the_index_job_and_the_step_exist_only_with_start_jobs(examined):
    parts = [
        ("azurerm_user_assigned_identity", "jobs_starter"),
        ("azurerm_container_app_job", "index"),
        ("azurerm_resource_deployment_script_azure_cli", "start_jobs"),
    ]
    examined(len(parts), "the step's parts")
    assert [_one(kind, name).get("count") for kind, name in parts] == ["${var.start_jobs ? 1 : 0}"] * 3


def test_the_index_job_rebuilds_the_index_with_the_app_s_settings_and_both_volumes(examined):
    job = _one("azurerm_container_app_job", "index")
    app = _one("azurerm_container_app", "console")
    (container,) = (
        job["template"][0]["container"] if isinstance(job["template"], list) else job["template"]["container"]
    )
    (app_container,) = (
        app["template"][0]["container"] if isinstance(app["template"], list) else app["template"]["container"]
    )
    names = [e["name"] for e in container["env"]]
    app_names = [e["name"] for e in app_container["env"]]
    examined(len(names), "the index job's settings")
    assert container["command"] == ["python", "-m", "onetrace_console", "index", "rebuild"]
    #: The app's own settings, but for those only a server answering requests reads.
    assert names == [
        n
        for n in app_names
        if n
        not in (
            "ONETRACE_CONSOLE_HOST",
            "ONETRACE_CONSOLE_TLS_PROXY__TRUSTED",
            "ONETRACE_CONSOLE_SIGN_IN__PUBLIC_URL",
            "ONETRACE_EXPLAIN_KEY",
        )
    ]
    volumes = job["template"][0]["volume"] if isinstance(job["template"], list) else job["template"]["volume"]
    assert sorted((v["name"], v["mount_options"]) for v in volumes) == [
        ("audit-heads", "file_mode=0600,dir_mode=0700,uid=10001,gid=10001"),
        ("data", "file_mode=0600,dir_mode=0700,uid=10001,gid=10001"),
    ]


def test_the_step_s_identity_holds_the_jobs_operator_role_on_each_job_and_nothing_else(examined):
    mine = {
        name: body
        for (kind, name), body in _resources().items()
        if kind == "azurerm_role_assignment" and "jobs_starter" in _text(body)
    }
    examined(len(mine), "the step identity's role assignments")
    assert sorted(mine) == ["start_db_role", "start_index", "start_init_store"]
    for job, name in zip(JOBS, ("start_db_role", "start_init_store", "start_index")):
        body = mine[name]
        assert (
            f"azurerm_container_app_job.{job}[0].id" in body["scope"]
            or f"azurerm_container_app_job.{job}.id" in body["scope"]
        ), (name, body["scope"])
        #: By name, as the Terraform's other assignments give theirs (its id, JOBS_OPERATOR, is the Bicep's).
        assert body["role_definition_name"] == "Container Apps Jobs Operator", name
        assert "azurerm_user_assigned_identity.jobs_starter[0].principal_id" in body["principal_id"], name


def test_the_step_runs_the_bicep_s_script_on_the_three_jobs_in_order_and_the_app_waits(examined):
    step = _one("azurerm_resource_deployment_script_azure_cli", "start_jobs")
    app = _one("azurerm_container_app", "console")
    env = {e["name"]: e.get("value") for e in step["environment_variable"]}
    examined(3, "the step, its jobs and the app's wait")
    assert "../../bicep/start_jobs.sh" in step["script_content"]
    assert [env["JOBS"].find(f"azurerm_container_app_job.{j}") for j in JOBS] == sorted(
        env["JOBS"].find(f"azurerm_container_app_job.{j}") for j in JOBS
    )
    assert all(env["JOBS"].find(f"azurerm_container_app_job.{j}") >= 0 for j in JOBS)
    waits = _text(step.get("depends_on", []))
    assert [
        w in waits for w in ("start_db_role", "start_init_store", "start_index", "bootstrap", "database.console")
    ] == [True] * 5
    assert "azurerm_resource_deployment_script_azure_cli.start_jobs" in _text(app.get("depends_on", []))
