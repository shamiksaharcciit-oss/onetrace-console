"""The Azure templates, checked by their own tools, offline: no Azure sign-in, no credentials, no plan or apply.

- Terraform (`ONETRACE_TERRAFORM`, a terraform binary): `init -backend=false` with the committed lock file read only
  (the azurerm provider as it pins it), `validate`, and `fmt -check`, so the files can't drift from terraform's format.
- Bicep (`ONETRACE_BICEP`, a bicep binary): `build` on main.bicep and its module, with no error and no warning.

Each skips, saying so, where its tool isn't named; a run that names them never skips them.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
TF = REPO / "deploy" / "terraform" / "azure"
BICEP = REPO / "deploy" / "bicep"
TERRAFORM = os.environ.get("ONETRACE_TERRAFORM", "")
BICEP_CLI = os.environ.get("ONETRACE_BICEP", "")


@pytest.mark.skipif(not TERRAFORM, reason="no terraform named: ONETRACE_TERRAFORM (a terraform binary)")
def test_terraform_inits_offline_validates_and_is_formatted(tmp_path, examined):
    env = {
        **os.environ,
        "TF_DATA_DIR": str(tmp_path / "data"),
        "TF_IN_AUTOMATION": "1",
        "CHECKPOINT_DISABLE": "1",
        #: A cache shared between runs where one is named, so the provider is fetched once.
        "TF_PLUGIN_CACHE_DIR": os.environ.get("ONETRACE_TF_PLUGIN_CACHE", str(tmp_path / "plugins")),
    }
    Path(env["TF_PLUGIN_CACHE_DIR"]).mkdir(parents=True, exist_ok=True)
    lock = (TF / ".terraform.lock.hcl").read_bytes()

    def run(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run([TERRAFORM, *args], cwd=TF, env=env, capture_output=True, text=True, timeout=600)

    init = run("init", "-backend=false", "-input=false", "-lockfile=readonly", "-no-color")
    assert init.returncode == 0, init.stdout[-1500:] + init.stderr[-1500:]
    valid = run("validate", "-no-color")
    assert valid.returncode == 0, valid.stdout + valid.stderr
    formatted = run("fmt", "-check", "-recursive", "-no-color")
    examined(3, "terraform checks")
    assert formatted.returncode == 0, f"not as terraform fmt writes it: {formatted.stdout}"
    assert (TF / ".terraform.lock.hcl").read_bytes() == lock, "init changed the lock file"


@pytest.mark.skipif(not BICEP_CLI, reason="no bicep named: ONETRACE_BICEP (a bicep binary)")
@pytest.mark.parametrize("source", ["main.bicep", "db-admin.bicep"])
def test_bicep_builds_with_no_error_and_no_warning(tmp_path, source, examined):
    env = {**os.environ, "DOTNET_CLI_TELEMETRY_OPTOUT": "1"}
    got = subprocess.run(
        [BICEP_CLI, "build", source, "--outfile", str(tmp_path / "out.json")],
        cwd=BICEP,
        env=env,
        capture_output=True,
        text=True,
        timeout=600,
    )
    examined(1, f"bicep build {source}")
    assert got.returncode == 0, got.stdout + got.stderr
    assert "Warning" not in got.stdout + got.stderr, got.stdout + got.stderr
    assert (tmp_path / "out.json").stat().st_size > 0
