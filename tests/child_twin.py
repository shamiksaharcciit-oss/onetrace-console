"""A copy of a run whose steps record no child, its chain made whole again: the same run id, and no call to the child."""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path


def _bytes(doc: dict) -> bytes:
    return json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def parent_without_calls(run: Path, out: Path) -> Path:
    shutil.copytree(run, out)
    manifest = json.loads((out / "MANIFEST.json").read_bytes())
    new: dict[str, str] = {}
    for entry in manifest["chain"]:
        path = out / entry["file"]
        receipt = json.loads(path.read_bytes())
        receipt.pop("calls_in_process", None)
        receipt["prev"] = new.get(receipt["prev"], receipt["prev"])
        data = _bytes(receipt)
        path.write_bytes(data)
        new[entry["digest"]] = entry["digest"] = "sha256:" + hashlib.sha256(data).hexdigest()
    manifest["chain_head"] = manifest["chain"][-1]["digest"]
    (out / "MANIFEST.json").write_bytes(_bytes(manifest))
    return out
