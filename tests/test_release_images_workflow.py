"""The release's images workflow (O33) keeps its promises. It is the public repository's
(`.github/workflows/release-images.yml` in the export, `tools/public/release-images.yml` here), started by hand alone.
Its record mode builds each image twice and requires one image, keeps the digests, fingerprints and file lists, and
pushes nothing. Its push mode rebuilds, pushes by digest alone, compares the registry's digest with the recorded one
before any tag, and tags the version, never `latest`; `packages: write` is held by that job alone, and by no other
workflow. BuildKit is the image check's, by digest, where the image check is there (the private repository)."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = next(
    (
        p
        for p in (
            ROOT / ".github" / "workflows" / "release-images.yml",
            ROOT / "tools" / "public" / "release-images.yml",
        )
        if p.is_file()
    ),
    ROOT / ".github" / "workflows" / "release-images.yml",
)


def _text() -> str:
    return WORKFLOW.read_text(encoding="utf-8") if WORKFLOW.is_file() else ""


def _job(text: str, name: str) -> str:
    m = re.search(rf"^  {name}:\n(.*?)(?=^  [a-z_]+:\n|\Z)", text, re.M | re.S)
    return m.group(1) if m else ""


def test_it_starts_by_hand_alone(examined):
    text = _text()
    block = re.search(r"^on:\n(.*?)^\S", text, re.M | re.S)
    examined(1, "the release images workflow")
    assert block is not None
    assert re.findall(r"^  ([a-z_]+):", block.group(1), re.M) == ["workflow_dispatch"]


def test_record_builds_twice_requires_one_image_keeps_the_lists_and_pushes_nothing(examined):
    record = _job(_text(), "record")
    examined(1, "the record job")
    assert "for n in 1 2; do" in record and '[ "$one" = "$two" ]' in record and "--files" in record
    assert (
        "build console deploy/service/Dockerfile" in record and "build dbRole deploy/db-role-job/Dockerfile" in record
    )
    assert "push" not in re.sub(r"name: .*", "", record).replace("pushed", "") and "packages" not in record


def test_push_compares_the_digest_before_the_tag_and_never_tags_latest(examined):
    push = _job(_text(), "push")
    examined(1, "the push job")
    assert "push-by-digest=true" in push and '[ "$got" = "$want" ]' in push
    steps = re.findall(r"^      - name: (.*)$", push, re.M)
    assert steps.index("Push each by digest; the registry's digest must be the recorded one") < steps.index(
        "The version's tag on each pushed digest"
    )
    assert "latest" not in _text() and "--force" not in _text()


def test_packages_write_is_the_push_job_s_alone(examined):
    text = _text()
    others = sorted(p for p in (ROOT / ".github" / "workflows").glob("*.yml") if p.name != "release-images.yml")
    examined(1 + len(others), "workflow files")
    assert re.findall(r"^\s*packages:\s*write", text, re.M) == ["      packages: write"]
    assert "packages: write" in _job(text, "push")
    assert [p.name for p in others if re.search(r"^\s*packages:\s*write", p.read_text(encoding="utf-8"), re.M)] == []


def test_buildkit_is_the_image_check_s_by_digest(examined):
    pin = re.compile(r'BUILDKIT_IMAGE: "(moby/buildkit@sha256:[0-9a-f]{64})"')
    check = ROOT / ".github" / "workflows" / "image-check.yml"
    ours = pin.findall(_text())
    examined(1, "the workflow's BuildKit")
    assert len(ours) == 1
    if check.is_file():
        assert ours == pin.findall(check.read_text(encoding="utf-8"))


def test_the_version_tag_comes_from_the_push_build_s_own_output_never_imagetools_create(examined):
    """`docker buildx imagetools create` with one source wraps the image in a one-entry OCI index, another digest (the
    candidate image kit's read-back found it, 16 Dec). The tag is put on by a build's own output (`name=…:<version>`,
    `push=true`), its digest compared with the recorded one, then read back."""
    tag = _job(_text(), "push").split("- name: The version's tag on each pushed digest", 1)
    examined(1, "the push job's tag step")
    assert len(tag) == 2, "the push job has no tag step"
    step = tag[1]
    assert "imagetools create" not in _text()
    assert re.findall(r"name=ghcr\.io/\$OWNER/\$repo:\$version,push=true", step) == [
        "name=ghcr.io/$OWNER/$repo:$version,push=true"
    ]
    assert "imagetools inspect" in step and '[ "$read" = "$want" ]' in step
