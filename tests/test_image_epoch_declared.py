"""Each image's build takes the commit's time into its cache key, and the guide builds each image from no cache.

A Dockerfile stage that doesn't declare `ARG SOURCE_DATE_EPOCH` builds the same cache key at any commit time, so a
build can reuse a layer an earlier build made at another time; `rewrite-timestamp` only lowers a later time, and the
earlier one stays. The role image's digest differed between two hosts so. Each stage of each image's Dockerfile
declares the ARG before its first RUN, and every build line in the Azure guide carries `--no-cache`.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCKERFILES = (ROOT / "deploy/service/Dockerfile", ROOT / "deploy/db-role-job/Dockerfile")
GUIDE = ROOT / "deploy/terraform/azure/README.md"


def _stages(text: str) -> list[str]:
    starts = [m.start() for m in re.finditer(r"^FROM ", text, re.M)]
    return [text[a:b] for a, b in zip(starts, starts[1:] + [len(text)])]


def test_each_stage_declares_the_commit_time_before_its_first_run(examined):
    for path in DOCKERFILES:
        stages = _stages(path.read_text(encoding="utf-8"))
        examined(len(stages), f"stages of {path.relative_to(ROOT)}")
        for stage in stages:
            arg = re.search(r"^ARG SOURCE_DATE_EPOCH(=\S*)?$", stage, re.M)
            run = re.search(r"^RUN ", stage, re.M)
            assert arg is not None, (path, stage.splitlines()[0])
            assert run is None or arg.start() < run.start(), (path, stage.splitlines()[0])


def test_every_build_line_in_the_guide_starts_from_no_cache(examined):
    text = GUIDE.read_text(encoding="utf-8")
    builds = [m.start() for m in re.finditer(r"docker buildx build", text)]
    examined(len(builds), "build lines in the Azure guide")
    assert len(builds) == 2
    for at in builds:
        command = text[at : text.index("\n", text.index("--output", at))]
        assert "--no-cache" in command, command
