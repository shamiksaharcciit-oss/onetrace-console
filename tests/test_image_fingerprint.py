"""tools/image_fingerprint.py (exported, as the public release-images workflow runs it): an OCI layout's digest and fingerprint, as the release records them, the fingerprint
the very value the button's gate (deploy/azure-button/fingerprint_gate.sh) computes from the same config."""

from __future__ import annotations

import hashlib
import io
import json
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

from tests.real_bash import NO_BASH, real_bash

TOOL = Path(__file__).resolve().parents[1] / "tools" / "image_fingerprint.py"
GATE = Path(__file__).resolve().parents[1] / "deploy" / "azure-button" / "fingerprint_gate.sh"
IDS = ["sha256:" + "1" * 64, "sha256:" + "2" * 64]
WANT = hashlib.sha256(",".join(IDS).encode()).hexdigest()


def _layout(path: Path, *, indexed: bool, ids=IDS, images: int = 1) -> tuple[Path, str]:
    """An OCI layout tarball: a config, its manifest, and with `indexed` an index naming it beside an attestation."""
    blobs: dict[str, bytes] = {}

    def put(doc: dict) -> str:
        data = json.dumps(doc, sort_keys=True).encode()
        digest = "sha256:" + hashlib.sha256(data).hexdigest()
        blobs[digest] = data
        return digest

    config = put({"rootfs": {"type": "layers", "diff_ids": ids}})
    manifest = put(
        {"mediaType": "application/vnd.oci.image.manifest.v1+json", "config": {"digest": config}, "layers": []}
    )
    top = manifest
    if indexed:
        attestation = put({"mediaType": "application/vnd.oci.image.manifest.v1+json", "config": {"digest": config}})
        entries = [{"digest": manifest}] * images + [
            {"digest": attestation, "annotations": {"vnd.docker.reference.type": "attestation-manifest"}}
        ]
        top = put({"mediaType": "application/vnd.oci.image.index.v1+json", "manifests": entries})
    with tarfile.open(path, "w") as tar:
        for name, data in [("index.json", json.dumps({"manifests": [{"digest": top}]}).encode())] + [
            (f"blobs/sha256/{d.split(':')[1]}", b) for d, b in blobs.items()
        ]:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return path, top


def _run(path: Path) -> tuple[int, str]:
    r = subprocess.run([sys.executable, "-I", str(TOOL), str(path)], capture_output=True, text=True)
    return r.returncode, (r.stdout or r.stderr).strip()


def test_a_manifest_and_an_index_each_give_their_own_digest_and_the_one_fingerprint(tmp_path, examined):
    examined(2, "OCI layouts: a manifest, and an index with an attestation")
    plain, plain_top = _layout(tmp_path / "plain.tar", indexed=False)
    indexed, indexed_top = _layout(tmp_path / "indexed.tar", indexed=True)
    assert _run(plain) == (0, json.dumps({"digest": plain_top, "fingerprint": WANT}, sort_keys=True))
    assert _run(indexed) == (0, json.dumps({"digest": indexed_top, "fingerprint": WANT}, sort_keys=True))


def test_a_layout_with_no_layers_or_two_images_is_refused(tmp_path, examined):
    examined(2, "OCI layouts that can't be recorded")
    empty, _ = _layout(tmp_path / "empty.tar", indexed=False, ids=[])
    two, _ = _layout(tmp_path / "two.tar", indexed=True, images=2)
    assert _run(empty) == (1, f"refusing: {empty}: the image's config holds no rootfs.diff_ids")
    assert _run(two) == (1, f"refusing: {two}: the image index names 2 images, not one")


@pytest.mark.skipif(real_bash() is None, reason=NO_BASH)
@pytest.mark.skipif(shutil.which("jq") is None, reason="the gate needs jq")
def test_the_fingerprint_is_the_one_the_button_s_gate_checks(tmp_path, examined):
    examined(2, "the gate's answers on the same config")
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"rootfs": {"diff_ids": IDS}}), encoding="utf-8")
    bash = str(real_bash())
    gate = subprocess.run([bash, str(GATE), "console", str(config), WANT], capture_output=True, text=True)
    other = subprocess.run([bash, str(GATE), "console", str(config), "f" * 64], capture_output=True, text=True)
    assert (gate.returncode, other.returncode) == (0, 1), gate.stderr + other.stderr


def test_files_lists_every_path_the_layers_hold(tmp_path, examined):
    """`--files OUT`: the paths in the image's layers, sorted, one per line: what the export scan reads before a push."""
    blobs: dict[str, bytes] = {}

    def put(data: bytes) -> str:
        digest = "sha256:" + hashlib.sha256(data).hexdigest()
        blobs[digest] = data
        return digest

    layer = io.BytesIO()
    with tarfile.open(fileobj=layer, mode="w:gz") as t:
        for name in ("usr/lib/b.txt", "./etc/a.conf"):
            info = tarfile.TarInfo(name)
            info.size = 1
            t.addfile(info, io.BytesIO(b"x"))
    config = put(json.dumps({"rootfs": {"diff_ids": IDS}}).encode())
    manifest = put(json.dumps({"config": {"digest": config}, "layers": [{"digest": put(layer.getvalue())}]}).encode())
    path = tmp_path / "image.tar"
    with tarfile.open(path, "w") as tar:
        for name, data in [("index.json", json.dumps({"manifests": [{"digest": manifest}]}).encode())] + [
            (f"blobs/sha256/{d.split(':')[1]}", b) for d, b in blobs.items()
        ]:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    out = tmp_path / "files.txt"
    r = subprocess.run(
        [sys.executable, "-I", str(TOOL), str(path), "--files", str(out)], capture_output=True, text=True
    )
    examined(1, "an image's layers")
    assert (r.returncode, out.read_text(encoding="utf-8") if out.exists() else None) == (
        0,
        "etc/a.conf\nusr/lib/b.txt\n",
    )
