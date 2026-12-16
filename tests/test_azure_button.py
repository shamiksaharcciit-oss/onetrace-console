"""The Deploy-to-Azure button (deploy/azure-button): its template, its form, its images step and its link.

1. Compile check: `mainTemplate.json` is the pinned Bicep's compile of `main.bicep`, byte for byte (and `BUTTON.md`
   its build).
2. Secret order: the console waits for both connection strings in the Key Vault; a template that drops the wait is
   caught.
3. Regions: the form offers only the release's regions; the region's check comes before everything it guards.
4. Fingerprint gate: a changed fingerprint stops the images step, naming the image, on the copy path and on the build
   path alike; an equal one passes; a config without layers stops too.
5. Digest pin: the release's images are named by digest, never by a tag alone, and the step imports them by digest.
6. Link pin: the button links the template and its form at the release's tag, and the sha256s it states are theirs.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

import pytest

REPO = Path(__file__).resolve().parent.parent
FOLDER = REPO / "deploy" / "azure-button"
BICEP = os.environ.get("ONETRACE_BICEP", "")
FIXTURE = REPO / "tests" / "fixtures" / "azure_button" / "config.json"
#: The fixture config's fingerprint: its two diff_ids joined by a comma, hashed.
FIXTURE_FINGERPRINT = hashlib.sha256(("sha256:" + "a" * 64 + ",sha256:" + "b" * 64).encode()).hexdigest()


def _have(name: str) -> Path:
    path = FOLDER / name
    assert path.is_file(), f"the button has no {name}"
    return path


def _template() -> dict:
    return json.loads(_have("mainTemplate.json").read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------------------------- 1. compile check


def test_the_committed_template_is_the_pinned_bicep_s_compile(examined):
    _have("main.bicep")
    if not BICEP:
        pytest.skip("no bicep named: ONETRACE_BICEP (the pinned Bicep 0.49.2)")
    got = subprocess.run(
        [sys.executable, "-B", str(REPO / "tools" / "build_azure_button.py"), BICEP, "--check"],
        capture_output=True,
        text=True,
    )
    examined(2, "mainTemplate.json and BUTTON.md against a fresh build")
    assert (got.returncode, got.stderr) == (0, "")


# ---------------------------------------------------------------------------------------------- 2. secret order


def _console_waits_for_the_secrets(template: dict) -> bool:
    """Whether the console's deployment depends on both connection-string secrets."""
    (console,) = (
        [r for r in template["resources"].values() if r["type"] == "Microsoft.Resources/deployments"]
        if isinstance(template["resources"], dict)
        else [r for r in template["resources"] if r["type"] == "Microsoft.Resources/deployments"]
    )
    after = " ".join(console.get("dependsOn", []))
    return all(s in after for s in ("index-dsn", "replicas-dsn")) and "secrets" in after


def test_the_console_waits_for_both_connection_strings(examined):
    template = _template()
    examined(1, "the console's deployment")
    assert _console_waits_for_the_secrets(template)


def test_a_template_that_drops_the_wait_is_caught(examined):
    template = _template()
    resources = template["resources"].values() if isinstance(template["resources"], dict) else template["resources"]
    for r in resources:
        if r["type"] == "Microsoft.Resources/deployments":
            r["dependsOn"] = [d for d in r.get("dependsOn", []) if "replicas-dsn" not in d]
    examined(1, "the template with one secret's wait dropped")
    assert not _console_waits_for_the_secrets(template)


# ---------------------------------------------------------------------------------------------- 3. regions


#: The regions the release offers: where PostgreSQL Flexible's Burstable B1ms was offered in the project's own runs.
REGIONS = ["centralus", "southindia"]


def test_the_form_offers_only_the_release_s_regions(examined):
    ui = json.loads(_have("createUiDefinition.json").read_text(encoding="utf-8"))
    examined(1, "the form's region list")
    assert ui["parameters"]["config"]["basics"]["location"]["allowedValues"] == REGIONS


def _resources(template: dict) -> list[dict]:
    r = template["resources"]
    return list(r.values()) if isinstance(r, dict) else list(r)


def _expression(resource: dict) -> str:
    """A resource's name as the compile writes it, without its brackets: what another's `dependsOn` names it by."""
    name = resource["name"]
    return name[1:-1] if name.startswith("[") else name


def test_the_region_s_check_comes_before_everything_it_guards(examined):
    resources = _resources(_template())
    (check,) = [r for r in resources if "-sku-check'" in r["name"]]
    #: The check runs as the scripts' identity, with its read role: those two exist first; everything else waits for
    #: the check, itself or through what it waits for.
    first = [r for r in resources if "-scripts'" in r["name"] and r["type"].endswith("userAssignedIdentities")]
    first += [r for r in resources if r["name"].startswith("[guid(resourceGroup().id")]
    assert len(first) == 2, [r["name"] for r in first]
    others = [r for r in resources if r is not check and r not in first]

    def waits(r: dict, seen: tuple = ()) -> bool:
        deps = r.get("dependsOn", [])
        if any(_expression(check) in d for d in deps):
            return True
        return any(
            _expression(o) in d and o is not r and id(o) not in seen and waits(o, (*seen, id(r)))
            for o in others
            for d in deps
        )

    examined(len(others), "resources after the region's check")
    assert [r["name"] for r in others if not waits(r)] == []


# ---------------------------------------------------------------------------------------------- 4. fingerprint gate


def _gate(config: Path, want: str):
    return subprocess.run(
        ["bash", str(_have("fingerprint_gate.sh")), "onetrace-console", str(config), want],
        capture_output=True,
        text=True,
    )


def test_the_gate_passes_an_equal_fingerprint_and_stops_a_changed_one_or_one_without_layers(tmp_path, examined):
    equal = _gate(FIXTURE, FIXTURE_FINGERPRINT)
    changed = _gate(FIXTURE, "f" * 64)
    bare = tmp_path / "bare.json"
    bare.write_text('{"rootfs": {"type": "layers", "diff_ids": []}}', encoding="utf-8")
    none = _gate(bare, FIXTURE_FINGERPRINT)
    examined(3, "an equal fingerprint, a changed one, and a config without layers")
    assert equal.returncode == 0
    assert changed.returncode == 1 and changed.stderr == (
        f"refusing: onetrace-console's fingerprint is {FIXTURE_FINGERPRINT}, not the release's {'f' * 64}: the "
        "deployment stops before the console is made\n"
    )
    assert none.returncode == 2 and "holds no layers" in none.stderr


def _stubs(tmp_path: Path) -> Path:
    """`az` and `curl` as the images step calls them, answering from the fixture: no registry is reached."""
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    (bin_ / "az").write_text(
        "#!/usr/bin/env bash\n"
        'case "$*" in\n'
        '  *"repository show"*) echo "sha256:' + "c" * 64 + '" ;;\n'
        '  *"manifest show"*) echo \'{"config": {"digest": "sha256:' + "d" * 64 + "\"}}' ;;\n"
        '  *"acr login"*) echo token ;;\n'
        "  *) : ;;\n"
        "esac\n",
        encoding="utf-8",
    )
    (bin_ / "curl").write_text(
        "#!/usr/bin/env bash\n"
        'while [ $# -gt 0 ]; do if [ "$1" = "-o" ]; then cp "$FIXTURE_CONFIG" "$2"; fi; shift; done\n',
        encoding="utf-8",
    )
    for f in bin_.iterdir():
        f.chmod(f.stat().st_mode | stat.S_IEXEC)
    return bin_


def _images(tmp_path: Path, mode: str, fingerprint: str):
    out = tmp_path / f"out-{mode}.json"
    env = {
        **os.environ,
        "PATH": f"{_stubs(tmp_path) if not (tmp_path / 'bin').exists() else tmp_path / 'bin'}:{os.environ['PATH']}",
        "FIXTURE_CONFIG": str(FIXTURE),
        "AZ_SCRIPTS_OUTPUT_PATH": str(out),
        "REGISTRY": "reg",
        "MODE": mode,
        "VERSION": "1.3.0",
        "GHCR": "ghcr.io/example",
        "SOURCE": "https://example.invalid/repo.git",
        "SOURCE_DATE_EPOCH": "0",
        "GATE_SH": _have("fingerprint_gate.sh").read_text(encoding="utf-8"),
        **{
            f"{p}_{k}": v
            for p in ("CONSOLE", "DBROLE")
            for k, v in (
                ("REPOSITORY", p.lower()),
                ("DIGEST", "sha256:" + "e" * 64),
                ("FINGERPRINT", fingerprint),
                ("DOCKERFILE", "Dockerfile"),
            )
        },
    }
    got = subprocess.run(["bash", str(_have("images.sh"))], capture_output=True, text=True, env=env)
    return got, out


@pytest.mark.parametrize("mode", ["copy", "build"])
def test_a_changed_fingerprint_stops_the_images_step_on_either_path(mode, tmp_path, examined):
    got, out = _images(tmp_path, mode, "f" * 64)
    examined(1, f"the {mode} path with a changed fingerprint")
    assert got.returncode == 1, got.stderr
    assert "refusing: onetrace-console's fingerprint is" in got.stderr and not out.exists()


@pytest.mark.parametrize("mode", ["copy", "build"])
def test_an_equal_fingerprint_passes_and_names_each_image_by_digest(mode, tmp_path, examined):
    got, out = _images(tmp_path, mode, FIXTURE_FINGERPRINT)
    examined(1, f"the {mode} path with the release's fingerprint")
    assert got.returncode == 0, got.stderr
    digest = "sha256:" + ("e" * 64 if mode == "copy" else "c" * 64)
    assert json.loads(out.read_text()) == {
        "console": f"reg.azurecr.io/console@{digest}",
        "dbRole": f"reg.azurecr.io/dbrole@{digest}",
    }


# ---------------------------------------------------------------------------------------------- 5. digest pin


def test_the_release_s_images_are_named_by_digest_and_imported_by_it(examined):
    release = json.loads(_have("release.json").read_text(encoding="utf-8"))
    images = release["images"]
    examined(len(images), "the release's images")
    assert sorted(images) == ["console", "dbRole"]
    for name, image in images.items():
        assert re.fullmatch(r"sha256:[0-9a-f]{64}", image["digest"]), name
        assert re.fullmatch(r"[0-9a-f]{64}", image["fingerprint"]), name
    step = _have("images.sh").read_text(encoding="utf-8")
    assert '--source "${GHCR}/${repo}@${digest}"' in step
    #: The template takes the images only from the step's output, by digest: no image is named by a tag anywhere.
    bicep = _have("main.bicep").read_text(encoding="utf-8")
    assert "image: images.properties.outputs.console" in bicep and ":latest" not in bicep + step


# ---------------------------------------------------------------------------------------------- 6. link pin


def test_the_button_links_the_template_at_the_release_s_tag_with_their_sha256s(examined):
    release = json.loads(_have("release.json").read_text(encoding="utf-8"))
    text = _have("BUTTON.md").read_text(encoding="utf-8")
    tag = f"v{release['version']}"
    links = re.findall(r"\((https://portal\.azure\.com/[^)]+)\)", text)
    examined(len(links), "the button's link")
    (link,) = links
    addresses = re.findall(
        r"https://raw\.githubusercontent\.com/[^/]+/[^/]+/([^/]+)/deploy/azure-button/([\w.]+)", unquote(link)
    )
    assert addresses == [(tag, "mainTemplate.json"), (tag, "createUiDefinition.json")]
    for name in ("mainTemplate.json", "createUiDefinition.json"):
        assert f"`{name}`, sha256 `{hashlib.sha256(_have(name).read_bytes()).hexdigest()}`" in text, name
