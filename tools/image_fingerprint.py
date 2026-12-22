"""image_fingerprint.py OCI_TAR [--files OUT]: an image built to an OCI layout tarball (BuildKit's `type=oci` output), as the
release records it: one JSON line, `{"digest": "sha256:<hex>", "fingerprint": "<hex>"}`.

- `digest`: the image's top-level descriptor in the layout's index.json, its manifest or its index: what a registry
  names the image by once it is pushed, and what the Deploy to Azure button copies by.
- `fingerprint`: the SHA-256 of its config's `rootfs.diff_ids` joined by commas (no spaces, no newline), the
  definition the button's gate (`deploy/azure-button/fingerprint_gate.sh`) checks against. An index is followed to its
  one image manifest that is not an attestation; more than one is refused.
- `--files OUT`: every path the image's layers hold, one per line, sorted, written to OUT: the list the export scan
  reads before any push.
"""

from __future__ import annotations

import hashlib
import json
import sys
import tarfile

INDEX_TYPES = ("application/vnd.oci.image.index.v1+json", "application/vnd.docker.distribution.manifest.list.v2+json")


def _blob(tar: tarfile.TarFile, digest: str) -> bytes:
    algo, _, hexed = digest.partition(":")
    member = tar.extractfile(f"blobs/{algo}/{hexed}")
    if member is None:
        raise ValueError(f"the layout holds no blob {digest}")
    data = member.read()
    if hashlib.sha256(data).hexdigest() != hexed:
        raise ValueError(f"blob {digest} does not match its digest")
    return data


def _image(tar: tarfile.TarFile) -> tuple[str, dict]:
    """(the top-level digest, the image manifest)."""
    member = tar.extractfile("index.json")
    if member is None:
        raise ValueError("the layout holds no index.json")
    top = json.loads(member.read())["manifests"]
    if len(top) != 1:
        raise ValueError(f"the layout's index.json names {len(top)} images, not one")
    digest = top[0]["digest"]
    manifest = json.loads(_blob(tar, digest))
    if manifest.get("mediaType") in INDEX_TYPES or "manifests" in manifest:
        images = [
            m
            for m in manifest["manifests"]
            if m.get("annotations", {}).get("vnd.docker.reference.type") != "attestation-manifest"
        ]
        if len(images) != 1:
            raise ValueError(f"the image index names {len(images)} images, not one")
        manifest = json.loads(_blob(tar, images[0]["digest"]))
    return digest, manifest


def files(path: str) -> list[str]:
    """Every path the image's layers hold, sorted, each once (a whiteout's name as the layer writes it)."""
    import io

    with tarfile.open(path) as tar:
        _digest, manifest = _image(tar)
        names: set[str] = set()
        for layer in manifest.get("layers", []):
            with tarfile.open(fileobj=io.BytesIO(_blob(tar, layer["digest"]))) as inner:
                names.update(m.name.lstrip("./") for m in inner.getmembers() if m.name.lstrip("./"))
        return sorted(names)


def record(path: str) -> dict:
    with tarfile.open(path) as tar:
        digest, manifest = _image(tar)
        config = json.loads(_blob(tar, manifest["config"]["digest"]))
        ids = config.get("rootfs", {}).get("diff_ids")
        if not isinstance(ids, list) or not ids or not all(isinstance(i, str) for i in ids):
            raise ValueError("the image's config holds no rootfs.diff_ids")
        return {"digest": digest, "fingerprint": hashlib.sha256(",".join(ids).encode("utf-8")).hexdigest()}


def main(argv: list[str]) -> int:
    if len(argv) not in (1, 3) or (len(argv) == 3 and argv[1] != "--files"):
        print("usage: image_fingerprint.py OCI_TAR [--files OUT]", file=sys.stderr)
        return 2
    try:
        print(json.dumps(record(argv[0]), sort_keys=True))
        if len(argv) == 3:
            with open(argv[2], "w", encoding="utf-8", newline="\n") as out:
                out.write("".join(f"{n}\n" for n in files(argv[0])))
    except (OSError, ValueError, KeyError, tarfile.TarError) as e:
        print(f"refusing: {argv[0]}: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
