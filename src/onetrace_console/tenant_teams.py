"""Entra tenants mapped to teams: which configured team an Entra tenant id belongs to.

An admin keeps the mapping on the console's machine (`onetrace-console tenants map <tenant id> <team>`,
`tenants unmap <tenant id>`, `tenants list`), each change recorded in the audit log with actor `cli`, and reads it on
`/admin/tenants`. A tenant id is a GUID, kept in lower case; a team is one `teams` holds when it is mapped. A team
later removed from `teams` stays mapped, and `/admin/tenants` flags it.

The mapping is kept in the store's root, `tenant_teams.json`, written whole each time (`store._atomic_write`).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from onetrace_console.bounded_json import load_json_bounded
from onetrace_console.store import _atomic_write

FILE_NAME = "tenant_teams.json"
_GUID = re.compile(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}")


class Refused(ValueError):
    """A change the mapping will not take: the message says why."""


def _path(store_root: Path) -> Path:
    return Path(store_root) / FILE_NAME


def load(store_root: Path) -> dict[str, str]:
    """Each mapped tenant id and its team, in tenant order; empty where nothing is mapped."""
    path = _path(store_root)
    if not path.exists():
        return {}
    doc = load_json_bounded(path.read_text(encoding="utf-8"), FILE_NAME)
    tenants = doc.get("tenants") if isinstance(doc, dict) else None
    if not isinstance(tenants, dict) or not all(
        isinstance(k, str) and _GUID.fullmatch(k) and isinstance(v, str) for k, v in tenants.items()
    ):
        raise ValueError(f"{path} is not a tenant-to-team mapping")
    return dict(sorted(tenants.items()))


def _write(store_root: Path, tenants: dict[str, str]) -> None:
    body = json.dumps({"tenants": dict(sorted(tenants.items()))}, indent=1, sort_keys=True, ensure_ascii=False)
    _atomic_write(_path(store_root), (body + "\n").encode("utf-8"))


def tenant_id(value: str) -> str:
    """A tenant id as kept: a GUID in lower case; anything else refused."""
    tid = value.strip().lower()
    if not _GUID.fullmatch(tid):
        raise Refused(f"{value!r} is not a tenant id (a GUID)")
    return tid


def checked_map(store_root: Path, value: str, team: str, teams: dict) -> tuple[str, str | None]:
    """(the tenant id as kept, the team it was mapped to before or None), once both are checked; nothing written."""
    tid = tenant_id(value)
    if team not in teams:
        held = ", ".join(sorted(teams)) or "none"
        raise Refused(f"{team!r} is not a team in teams (it holds {held})")
    return tid, load(store_root).get(tid)


def apply_map(store_root: Path, tid: str, team: str) -> None:
    _write(store_root, {**load(store_root), tid: team})


def checked_unmap(store_root: Path, value: str) -> tuple[str, str]:
    """(the tenant id as kept, its team), where it is mapped; nothing written."""
    tid = tenant_id(value)
    was = load(store_root).get(tid)
    if was is None:
        raise Refused(f"{tid} is not mapped to a team")
    return tid, was


def apply_unmap(store_root: Path, tid: str) -> None:
    _write(store_root, {k: v for k, v in load(store_root).items() if k != tid})
