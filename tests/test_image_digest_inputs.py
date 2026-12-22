"""The images' digests depend on the commit alone, never on the build host.

A Windows build and a Linux build of one commit differed in two things only: the files' modes (a Windows checkout
makes every file 0755, and the wheel's backend keeps a file's execute bit) and pip's install report, whose
`environment` block records the host's kernel. So every COPY in the images' Dockerfiles gives its mode, 0644, or 0755
for the one script a job runs; and the report is written without its `environment` block, the rest kept (that test is
tests/test_install_report_environment.py, which the public export keeps).
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCKERFILES = ("deploy/service/Dockerfile", "deploy/db-role-job/Dockerfile")
#: The one file an image runs as a script, which alone may be 0755.
SCRIPTS = {"deploy/db-role-job/db_role.sh"}


def test_every_copy_in_the_images_dockerfiles_gives_an_explicit_mode():
    seen = 0
    for name in DOCKERFILES:
        for line in (ROOT / name).read_text(encoding="utf-8").splitlines():
            if not re.match(r"\s*COPY\b", line):
                continue
            seen += 1
            mode = re.search(r"--chmod=(\d{4})\b", line)
            assert mode, f"{name}: a COPY with no explicit mode: {line}"
            sources = [w for w in line.split()[1:-1] if not w.startswith("--")]
            if mode.group(1) == "0755":
                assert set(sources) <= SCRIPTS, f"{name}: 0755 only for a script the image runs: {line}"
            else:
                assert mode.group(1) == "0644", f"{name}: files are 0644: {line}"
    assert seen == 10, seen


def test_the_guide_gives_the_build_recipe():
    guide = (ROOT / "deploy/terraform/azure/README.md").read_text(encoding="utf-8")
    for part in (
        "SOURCE_DATE_EPOCH",
        "git log -1 --format=%ct",
        "rewrite-timestamp=true",
        "--provenance=false --sbom=false",
        "unpack=false",
    ):
        assert part in guide, part


def _runtime_stage(name: str) -> list[str]:
    """The last stage's instructions, continuation lines joined."""
    text = (ROOT / name).read_text(encoding="utf-8")
    joined = re.sub(r"\\\n\s*", " ", text)
    lines = [ln.strip() for ln in joined.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    last = max(i for i, ln in enumerate(lines) if ln.startswith("FROM "))
    return lines[last:]


def _covered(dest: str, later: list[str]) -> bool:
    """`dest` is removed, or its folders set to 0755, by a RUN after the COPY in the same stage."""
    for ln in later:
        if not ln.startswith("RUN "):
            continue
        for root in [word for m in re.findall(r"rm -rf ([^&;]+)", ln) for word in m.split()]:
            if dest == root or dest.startswith(root.rstrip("/") + "/"):
                return True
        for root in re.findall(r"find (\S+) -type d -exec chmod 0755", ln) + re.findall(r"chmod 0755 (/\S+)", ln):
            if dest == root or dest.startswith(root.rstrip("/") + "/"):
                return True
    return False


def test_no_runtime_stage_copy_leaves_a_folder_without_its_execute_bit():
    """`--chmod=0644` on a folder leaves it to root alone; the image runs as another user. In each image's last stage,
    every COPY's destination is removed before the stage ends, or its folders are set to 0755 by a later RUN."""
    for name in DOCKERFILES:
        stage = _runtime_stage(name)
        workdir = "/"
        for i, ln in enumerate(stage):
            if ln.startswith("WORKDIR "):
                workdir = ln.split()[1]
            if not ln.startswith("COPY "):
                continue
            dest = ln.split()[-1]
            if not dest.startswith("/"):
                dest = workdir.rstrip("/") + "/" + dest.removeprefix("./")
            dest = dest.rstrip("/") or "/"
            assert _covered(dest, stage[i + 1 :]), f"{name}: {dest} keeps the folders a 0644 COPY made: {ln}"
