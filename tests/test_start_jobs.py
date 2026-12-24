"""The Deploy to Azure button starts the console's three jobs itself, the role job, then init-store, then the index
job, and waits for each to succeed before the console's app is made (run 2, 17 Dec: none was ever run, so the
console's PostgreSQL role, the store's device key and the index were never made, and the app never became ready).

deploy/bicep/main.bicep holds the step behind `startJobs` (false by default: the guides start the jobs by hand); the
button sets it. The step is a deployment script (deploy/bicep/start_jobs.sh) run as an identity of its own, holding the
built-in Container Apps Jobs Operator role on each of the two jobs and nothing else.

1. The button's compiled template has the step, conditioned on `startJobs`, which the button sets true.
2. Its three role assignments are the Jobs Operator role, each scoped to exactly one of the three jobs; no other
   assignment is the step identity's.
3. The step waits for the three assignments, the three jobs, the bootstrap identity's admin and the database; the app
   waits for the step; the jobs are named role job first, then init-store, then the index job.
4. The script, against a stub `az`: both jobs succeed; a failed role job is named and init-store never started; two
   refusals while the role takes effect, then success; refusals throughout name the job and "role not yet in effect";
   a first execution read refused once, then read; init-store that Succeeded before (a deployment run again into the
   same group) isn't started again, as it writes the store's key once.
"""

from __future__ import annotations

import json
import os
import stat
import subprocess
from pathlib import Path

import pytest

from tests.real_bash import NO_BASH, real_bash

REPO = Path(__file__).resolve().parent.parent
TEMPLATE = REPO / "deploy" / "azure-button" / "mainTemplate.json"
SCRIPT = REPO / "deploy" / "bicep" / "start_jobs.sh"
#: The built-in Container Apps Jobs Operator role (Microsoft's built-in roles, containers).
JOBS_OPERATOR = "b9a307c4-5aa3-4b52-ba60-2b17c136cd7b"
ROLE_ASSIGNMENT = "Microsoft.Authorization/roleAssignments"
BASH = real_bash()
needs_bash = pytest.mark.skipif(BASH is None, reason=NO_BASH)


def _console() -> tuple[dict, list[dict]]:
    template = json.loads(TEMPLATE.read_text(encoding="utf-8"))
    (console,) = [
        r for r in template["resources"] if r["type"] == "Microsoft.Resources/deployments" and "-console" in r["name"]
    ]
    return console, console["properties"]["template"]["resources"]


def _one(resources: list[dict], kind: str, suffix: str) -> dict:
    found = [r for r in resources if r["type"] == kind and f"-{suffix}'" in r["name"]]
    assert len(found) == 1, f"{len(found)} {kind} named -{suffix}"
    return found[0]


def _waits_on(r: dict, other: dict) -> bool:
    """Whether `r` names `other` in its dependsOn: by its type and its name's expression, a child's (`format('{0}/{1}',
    parent, name)`) by its last part, as `resourceId` writes it."""
    name = other["name"][1:-1]
    if name.startswith("format('{0}/{1}', "):
        name = name[:-1].rsplit(", ", 1)[1]
    return any(other["type"] in d and name in d for d in r.get("dependsOn", []))


def test_the_button_s_template_has_the_step_and_sets_it_on(examined):
    console, resources = _console()
    scripts = [r for r in resources if r["type"] == "Microsoft.Resources/deploymentScripts"]
    examined(len(scripts), "deployment scripts in the console's template")
    assert [(r["name"], r.get("condition")) for r in scripts] == [
        ("[format('{0}-start-jobs', parameters('name'))]", "[parameters('startJobs')]")
    ]
    assert console["properties"]["parameters"]["startJobs"] == {"value": True}
    assert console["properties"]["template"]["parameters"]["startJobs"]["defaultValue"] is False


def test_the_step_holds_the_jobs_operator_role_on_each_job_and_nothing_else(examined):
    console, resources = _console()
    #: The role's id, as the template's variable holds it.
    assert console["properties"]["template"]["variables"]["jobsOperator"] == JOBS_OPERATOR
    identity = _one(resources, "Microsoft.ManagedIdentity/userAssignedIdentities", "jobs-starter")
    mine = [r for r in resources if r["type"] == ROLE_ASSIGNMENT and identity["name"][1:-1] in json.dumps(r)]
    examined(len(mine), "the step identity's role assignments")
    assert sorted((r["scope"], r["properties"]["roleDefinitionId"]) for r in mine) == sorted(
        [
            (
                f"[resourceId('Microsoft.App/jobs', format('{{0}}-{job}', parameters('name')))]",
                "[subscriptionResourceId('Microsoft.Authorization/roleDefinitions', variables('jobsOperator'))]",
            )
            for job in ("db-role", "init-store", "index")
        ]
    )


def test_the_step_waits_for_its_roles_and_both_jobs_and_the_app_waits_for_the_step(examined):
    _console_, resources = _console()
    step = _one(resources, "Microsoft.Resources/deploymentScripts", "start-jobs")
    app = _one(resources, "Microsoft.App/containerApps", "app")
    jobs = [_one(resources, "Microsoft.App/jobs", j) for j in ("db-role", "init-store", "index")]
    roles = [r for r in resources if r["type"] == ROLE_ASSIGNMENT and "jobs-starter" in json.dumps(r)]
    env = {e["name"]: e.get("value") for e in step["properties"]["environmentVariables"]}
    examined(4, "the step's and the app's waits")
    assert [_waits_on(step, j) for j in jobs] == [True, True, True]
    assert [_waits_on(step, r) for r in roles] == [True, True, True]
    #: The role job signs in as the bootstrap identity, an Entra admin of the server, and grants on the database.
    admin = _one(resources, "Microsoft.Resources/deployments", "db-bootstrap-admin")
    database = [r for r in resources if r["type"] == "Microsoft.DBforPostgreSQL/flexibleServers/databases"]
    assert [_waits_on(step, admin), *(_waits_on(step, d) for d in database)] == [True, True]
    assert _waits_on(app, step) is True
    assert env["JOBS"] == (
        "[if(parameters('createDbRole'), format('{0} {1} {2}', format('{0}-db-role', parameters('name')), "
        "format('{0}-init-store', parameters('name')), format('{0}-index', parameters('name'))), "
        "format('{0} {1}', format('{0}-init-store', parameters('name')), format('{0}-index', parameters('name'))))]"
    )


# ------------------------------------------------------------------------------------------------- the script


def _run(tmp_path: Path, answers: dict, *, wait: int = 300):
    """start_jobs.sh against a stub `az`: `answers` maps "start <job>", "show <job>" and "list <job>" (how many runs
    Succeeded before, "0" where not given) to the outcomes it gives, one per call, the last repeated ("403", "fail", or
    an execution status / an execution name / a count). Returns (the result, the calls the stub saw)."""
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    (tmp_path / "answers.json").write_text(json.dumps(answers), encoding="utf-8")
    (bin_ / "az").write_text(
        '#!/usr/bin/env bash\nexec python3 -I "$STUB_AZ" "$@"\n',
        encoding="utf-8",
    )
    (bin_ / "az").chmod((bin_ / "az").stat().st_mode | stat.S_IEXEC)
    (tmp_path / "stub_az.py").write_text(
        "import json, sys\n"
        "from pathlib import Path\n"
        "d = Path(sys.argv[0]).parent\n"
        "a = sys.argv[1:]\n"
        "job = a[a.index('--name') + 1] if '--name' in a else a[a.index('-n') + 1]\n"
        "verb = 'start' if a[:3] == ['containerapp', 'job', 'start'] else 'list' if 'list' in a else 'show'\n"
        "key = f'{verb} {job}'\n"
        "(d / 'args.txt').open('a').write(' '.join(a) + '\\n')\n"
        "calls = d / 'calls.txt'\n"
        "calls.write_text((calls.read_text() if calls.exists() else '') + key + '\\n')\n"
        "answers = json.loads((d / 'answers.json').read_text())\n"
        "seen = d / 'seen.json'\n"
        "n = json.loads(seen.read_text()) if seen.exists() else {}\n"
        "i = n.get(key, 0); n[key] = i + 1; seen.write_text(json.dumps(n))\n"
        "said = answers.get(key, ['0'])[min(i, len(answers.get(key, ['0'])) - 1)]\n"
        "if said == '403':\n"
        "    sys.stderr.write('ERROR: (AuthorizationFailed) The client does not have authorization to perform action\\n')\n"
        "    sys.exit(1)\n"
        "if said.startswith('WARN:'):\n"
        "    sys.stderr.write('WARNING: a notice the CLI writes on stderr\\n'); said = said[5:]\n"
        "if said == 'fail':\n"
        "    sys.stderr.write('ERROR: something else\\n'); sys.exit(1)\n"
        "print(said)\n",
        encoding="utf-8",
    )
    env = {
        **os.environ,
        "PATH": f"{bin_}{os.pathsep}{os.environ['PATH']}",
        "STUB_AZ": str(tmp_path / "stub_az.py"),
        "RESOURCE_GROUP": "rg",
        "JOBS": "x-db-role x-init-store",
        "ROLE_WAIT_SECONDS": str(wait),
        "RETRY_SECONDS": "0",
        "POLL_SECONDS": "0",
    }
    got = subprocess.run([str(BASH), str(SCRIPT)], capture_output=True, text=True, env=env)
    calls = (tmp_path / "calls.txt").read_text().splitlines() if (tmp_path / "calls.txt").exists() else []
    return got, calls


@needs_bash
def test_both_jobs_succeed_role_job_first(tmp_path, examined):
    assert SCRIPT.exists(), "no start_jobs.sh"
    got, calls = _run(
        tmp_path,
        {
            "start x-db-role": ["exec-1"],
            "show x-db-role": ["Running", "Succeeded"],
            "start x-init-store": ["exec-2"],
            "show x-init-store": ["Succeeded"],
        },
    )
    examined(2, "jobs started and waited for")
    assert (got.returncode, got.stderr) == (0, "")
    assert [c for c in calls if c.startswith("start")] == ["start x-db-role", "start x-init-store"]
    assert got.stdout.splitlines() == ["x-db-role: Succeeded", "x-init-store: Succeeded"]


@needs_bash
def test_a_failed_role_job_is_named_and_init_store_never_started(tmp_path, examined):
    assert SCRIPT.exists(), "no start_jobs.sh"
    got, calls = _run(tmp_path, {"start x-db-role": ["exec-1"], "show x-db-role": ["Failed"]})
    examined(1, "a failed role job")
    assert (got.returncode, got.stderr.splitlines()) == (1, ["refusing: the job x-db-role ended Failed"])
    assert "start x-init-store" not in calls


@needs_bash
def test_two_refusals_while_the_role_takes_effect_then_it_starts(tmp_path, examined):
    assert SCRIPT.exists(), "no start_jobs.sh"
    got, calls = _run(
        tmp_path,
        {
            "start x-db-role": ["403", "403", "exec-1"],
            "show x-db-role": ["Succeeded"],
            "start x-init-store": ["exec-2"],
            "show x-init-store": ["Succeeded"],
        },
    )
    examined(1, "a role that takes effect late")
    assert (got.returncode, got.stderr) == (0, "")
    assert calls.count("start x-db-role") == 3


@needs_bash
def test_refusals_throughout_name_the_job_and_the_role_not_yet_in_effect(tmp_path, examined):
    assert SCRIPT.exists(), "no start_jobs.sh"
    got, calls = _run(tmp_path, {"start x-db-role": ["403"]}, wait=0)
    examined(1, "a role that never takes effect")
    assert (got.returncode, got.stderr.splitlines()) == (
        1,
        ["refusing: the job x-db-role could not be started: role not yet in effect"],
    )
    assert "start x-init-store" not in calls


@needs_bash
def test_a_first_execution_read_refused_once_is_read_again(tmp_path, examined):
    assert SCRIPT.exists(), "no start_jobs.sh"
    got, _calls = _run(
        tmp_path,
        {
            "start x-db-role": ["exec-1"],
            "show x-db-role": ["403", "Succeeded"],
            "start x-init-store": ["exec-2"],
            "show x-init-store": ["Succeeded"],
        },
    )
    examined(1, "a first read refused once")
    assert (got.returncode, got.stderr) == (0, "")


@needs_bash
def test_init_store_that_succeeded_before_is_not_started_again(tmp_path, examined):
    assert SCRIPT.exists(), "no start_jobs.sh"
    got, calls = _run(
        tmp_path,
        {"start x-db-role": ["exec-1"], "show x-db-role": ["Succeeded"], "list x-init-store": ["1"]},
    )
    examined(1, "a deployment run again into the same group")
    assert (got.returncode, got.stderr) == (0, "")
    assert "start x-init-store" not in calls
    assert got.stdout.splitlines() == [
        "x-db-role: Succeeded",
        "x-init-store: Succeeded before; not started again (the store keeps its key)",
    ]


@needs_bash
def test_a_warning_on_stderr_beside_a_good_value_on_stdout_succeeds(tmp_path, examined):
    """az may write a warning to stderr on any call (run 3 showed one); the value is read from stdout alone."""
    assert SCRIPT.exists(), "no start_jobs.sh"
    got, calls = _run(
        tmp_path,
        {
            "start x-db-role": ["WARN:exec-1"],
            "show x-db-role": ["WARN:Succeeded"],
            "list x-init-store": ["WARN:0"],
            "start x-init-store": ["WARN:exec-2"],
            "show x-init-store": ["WARN:Succeeded"],
        },
    )
    examined(1, "a run where every az call warns")
    assert (got.returncode, got.stdout.splitlines()) == (0, ["x-db-role: Succeeded", "x-init-store: Succeeded"])


@needs_bash
def test_every_az_call_asks_for_errors_only(tmp_path, examined):
    assert SCRIPT.exists(), "no start_jobs.sh"
    got, _calls = _run(
        tmp_path,
        {
            "start x-db-role": ["exec-1"],
            "show x-db-role": ["Succeeded"],
            "start x-init-store": ["exec-2"],
            "show x-init-store": ["Succeeded"],
        },
    )
    args = (tmp_path / "args.txt").read_text().splitlines()
    examined(len(args), "az calls")
    assert got.returncode == 0
    assert [a for a in args if "--only-show-errors" not in a.split()] == []


#: The startJobs parameter's description, word for word: three jobs, named in their order.
STARTJOBS_SAID = (
    "Whether the template starts the role job (where createDbRole), then the init-store job, then the index job itself, "
    "and waits for each to succeed before the app is made: the Deploy to Azure button's. False: start them by hand, as "
    "the Azure guide says."
)


def test_the_parameter_and_the_script_say_three_jobs(examined):
    console, _resources = _console()
    said = console["properties"]["template"]["parameters"]["startJobs"]["metadata"]["description"]
    header = [line for line in SCRIPT.read_text(encoding="utf-8").splitlines() if line.startswith("#")][:12]
    examined(2, "the parameter's description and the script's header")
    assert said == STARTJOBS_SAID
    assert ["three jobs" in " ".join(header), "two jobs" in " ".join(header), "index job" in " ".join(header)] == [
        True,
        False,
        True,
    ]


@needs_bash
def test_a_failure_other_than_authorization_prints_az_s_own_words_before_the_refusal(tmp_path, examined):
    """az's own stderr for a failure the step can't wait out is printed (its last lines) before the refusal, so the
    deployment's log says what went wrong; an authorization refusal still says only that the role is not yet in effect."""
    assert SCRIPT.exists(), "no start_jobs.sh"
    got, calls = _run(tmp_path, {"start x-db-role": ["fail"]})
    examined(1, "a start that fails for another reason")
    assert (got.returncode, got.stderr.splitlines()) == (
        1,
        ["ERROR: something else", "refusing: the job x-db-role could not be started"],
    )
    assert "start x-init-store" not in calls
