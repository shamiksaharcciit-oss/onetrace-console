"""The button's compiled template (deploy/azure-button/mainTemplate.json) writes one thing at a time to a resource that
takes one operation at a time.

Run 2 (17 Dec) failed at the bootstrap identity's Entra admin, "Server ... is not in an accessible state": the server's
setting, its database and both Entra admins started at the same moment, each waiting on the server alone.

1. Every child of the PostgreSQL flexible server (its settings, then its databases, then its Entra admins, the module
   that makes the bootstrap identity's admin among them) depends, directly or through the chain, on every child before
   it in that order; so each admin waits for every setting and database.
2. The Container Apps environment's storages are written one after another the same way.
3. The server's two Entra admins are themselves one after the other: one waits for the other.
"""

from __future__ import annotations

import json
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TEMPLATE = REPO / "deploy" / "azure-button" / "mainTemplate.json"
SERVER = "Microsoft.DBforPostgreSQL/flexibleServers"
DEPLOYMENT = "Microsoft.Resources/deployments"
#: A server child's place in the order its writes must take.
ORDER = {f"{SERVER}/configurations": 0, f"{SERVER}/databases": 1, f"{SERVER}/administrators": 2}


def _args(expr: str) -> list[str]:
    """The top-level arguments of a template function call's argument text."""
    out, depth, cur = [], 0, ""
    for ch in expr:
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
            continue
        depth += {"(": 1, ")": -1}.get(ch, 0)
        cur += ch
    return [*out, cur.strip()]


def _rid(r: dict) -> str:
    """The `resourceId(...)` expression Bicep writes in a `dependsOn` for this resource."""
    name = r["name"][1:-1]
    if r["type"] == DEPLOYMENT:
        return f"[resourceId('{DEPLOYMENT}', {name})]"
    assert name.startswith("format('{0}/{1}', ") and name.endswith(")"), name
    return f"[resourceId('{r['type']}', {', '.join(_args(name[len('format(') : -1])[1:])})]"


def _console() -> list[dict]:
    template = json.loads(TEMPLATE.read_text(encoding="utf-8"))
    (console,) = [r for r in template["resources"] if r["type"] == DEPLOYMENT and "-console" in r["name"]]
    return console["properties"]["template"]["resources"]


def _kind(r: dict) -> str:
    """A server child's type; a module deployment counts as the server child it makes."""
    if r["type"] == DEPLOYMENT:
        inner = [x["type"] for x in r["properties"]["template"]["resources"] if x["type"].startswith(SERVER + "/")]
        return inner[0] if len(inner) == 1 else ""
    return r["type"] if r["type"].startswith(SERVER + "/") else ""


def _closure(resources: list[dict]) -> dict[str, set[str]]:
    """Each resource's `resourceId` and every `resourceId` it waits for, directly or through the chain."""
    direct = {_rid(r): set(r.get("dependsOn", [])) for r in resources if _kind(r) or r["type"].endswith("/storages")}
    done: dict[str, set[str]] = {}

    def reach(rid: str) -> set[str]:
        if rid not in done:
            done[rid] = set()
            for d in direct.get(rid, ()):
                done[rid] |= {d} | reach(d)
        return done[rid]

    return {rid: reach(rid) for rid in direct}


def test_each_server_child_waits_for_every_child_before_it(examined):
    resources = _console()
    children = [r for r in resources if _kind(r) in ORDER]
    ordered = sorted(children, key=lambda r: ORDER[_kind(r)])
    waits = _closure(resources)
    examined(len(children), "the server's children")
    assert sorted(ORDER[_kind(r)] for r in children) == [0, 1, 2, 2]
    missing = {
        _rid(r): sorted(_rid(e) for e in ordered[:i] if _rid(e) not in waits[_rid(r)]) for i, r in enumerate(ordered)
    }
    assert {k: v for k, v in missing.items() if v} == {}


def test_the_environment_s_storages_are_written_one_after_another(examined):
    resources = _console()
    storages = [r for r in resources if r["type"] == "Microsoft.App/managedEnvironments/storages"]
    waits = _closure(resources)
    examined(len(storages), "the environment's storages")
    assert len(storages) == 2
    assert [_rid(storages[0]) in waits[_rid(storages[1])] or _rid(storages[1]) in waits[_rid(storages[0])]] == [True]


def test_the_two_entra_admins_are_themselves_one_after_the_other(examined):
    """The server's two Entra admins (the people's, and the bootstrap identity's through its module): one waits for the
    other, as well as for every setting and database."""
    resources = _console()
    admins = [r for r in resources if _kind(r) == f"{SERVER}/administrators"]
    waits = _closure(resources)
    examined(len(admins), "the server's Entra admins")
    assert len(admins) == 2
    first, second = (_rid(a) for a in admins)
    assert [first in waits[second] or second in waits[first]] == [True]
