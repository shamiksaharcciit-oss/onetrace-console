"""Reading the Terraform (`deploy/terraform/<cloud>`) as HCL, as the Terraform tests of each cloud do: every block of a
kind by (type, name), its strings as Terraform reads them. Shared here so that each cloud's tests stand alone."""

from __future__ import annotations

from pathlib import Path

import pytest

hcl2 = pytest.importorskip("hcl2")


def _q(s: str) -> str:
    return s[1:-1] if len(s) >= 2 and s[0] == s[-1] == '"' else s


def _plain(value):
    """A parsed value with each string's own quotes taken off, as Terraform reads it."""
    if isinstance(value, str):
        return _q(value)
    if isinstance(value, list):
        return [_plain(v) for v in value]
    if isinstance(value, dict):
        return {_q(k): _plain(v) for k, v in value.items()}
    return value


def blocks(kind: str, folder: Path) -> dict[tuple[str, str], dict]:
    """Every block of `kind` in `folder`'s files, by (type, name), its strings as Terraform reads them."""
    out: dict[tuple[str, str], dict] = {}
    for p in sorted(folder.glob("*.tf")):
        for entry in hcl2.load(p.open(encoding="utf-8")).get(kind, []):
            for t, named in entry.items():
                for n, body in named.items():
                    out[(_q(t), _q(n))] = _plain(body)
    return out


def _one(value):
    return value[0] if isinstance(value, list) and len(value) == 1 else value
