"""Entra tenants mapped to teams: an admin maps a tenant id to one of the configured teams, on the console's machine
(`onetrace-console tenants map <tenant id> <team>`, `tenants unmap <tenant id>`, `tenants list`), each change recorded
in the audit log with actor `cli`; `/admin/tenants` shows the mapping. A mapped tenant can only narrow a run's team,
never widen it; nothing reads the mapping on a run's arrival yet.

1. `tenants map` keeps the tenant id (lower case) and the team, and records `tenant.mapped` with the team and the one
   it replaced; mapping again moves it.
2. A tenant id that is not a GUID, or a team the configuration doesn't hold, is refused: nothing kept, nothing recorded.
3. `tenants unmap` removes it and records `tenant.unmapped`; unmapping a tenant that isn't mapped is refused.
4. `tenants list` prints each mapping, a line each, in tenant order.
5. A map the audit log can't record is refused, and nothing is kept.
6. `/admin/tenants` lists each mapping, a mapped team the configuration no longer holds flagged.
"""

from __future__ import annotations

import json
import re
from html import unescape

import pytest

from tests.test_audit_log import second  # noqa: F401 - a fixture, requested by name

A = "aaaaaaaa-1111-2222-3333-444444444444"
B = "bbbbbbbb-1111-2222-3333-444444444444"


@pytest.fixture
def machine(monkeypatch, tmp_path, second):  # noqa: F811
    """A console's configuration with two teams and the audit log on a second volume: (store root, the log)."""
    from onetrace_console.audit import AuditLog
    from onetrace_console.config import ENV_VAR

    root = tmp_path / "store"
    root.mkdir()
    heads = second / "heads.jsonl"
    body = {
        "store_root": str(root),
        "teams": {"payments": {"role_claim": "Team.Payments"}, "claims": {"role_claim": "Team.Claims"}},
        "audit": {"enabled": True, "head_location": heads.as_posix()},
    }
    path = tmp_path / "config.json"
    path.write_text(json.dumps(body), encoding="utf-8")
    monkeypatch.setenv(ENV_VAR, str(path))
    return root, AuditLog(root / "audit_log", head_location=heads)


def _cli(*argv) -> int:
    from onetrace_console.__main__ import main as cli_main

    return cli_main(list(argv))


def _events(log, event: str) -> list[dict]:
    return [e for e in log.entries() if e["event"] == event]


def test_map_keeps_the_tenant_and_its_team_and_records_it(machine, capsys, examined):
    root, log = machine
    assert _cli("tenants", "map", A.upper(), "payments") == 0
    from onetrace_console import tenant_teams

    assert tenant_teams.load(root) == {A: "payments"}
    assert _cli("tenants", "map", A, "claims") == 0
    examined(2, "maps")
    assert tenant_teams.load(root) == {A: "claims"}
    assert [(e["actor"], e["object"], e["detail"]) for e in _events(log, "tenant.mapped")] == [
        ("cli", A, {"team": "payments", "was": None}),
        ("cli", A, {"team": "claims", "was": "payments"}),
    ]


@pytest.mark.parametrize(
    ("tenant", "team", "said"),
    [
        ("not-a-guid", "payments", "refusing: 'not-a-guid' is not a tenant id (a GUID)"),
        (A, "growth", "refusing: 'growth' is not a team in teams (it holds claims, payments)"),
    ],
)
def test_a_tenant_id_that_is_no_guid_or_a_team_not_configured_is_refused(machine, capsys, tenant, team, said, examined):
    root, log = machine
    got = _cli("tenants", "map", tenant, team)
    examined(1, "a refused map")
    assert (got, capsys.readouterr().err.splitlines()[:1]) == (1, [said])
    from onetrace_console import tenant_teams

    assert (tenant_teams.load(root), _events(log, "tenant.mapped")) == ({}, [])


def test_unmap_removes_it_and_records_it_and_an_unmapped_tenant_is_refused(machine, capsys, examined):
    root, log = machine
    assert _cli("tenants", "map", A, "payments") == 0
    assert _cli("tenants", "unmap", A) == 0
    examined(2, "unmaps")
    from onetrace_console import tenant_teams

    assert tenant_teams.load(root) == {}
    assert [(e["actor"], e["object"], e["detail"]) for e in _events(log, "tenant.unmapped")] == [
        ("cli", A, {"was": "payments"})
    ]
    capsys.readouterr()
    assert (_cli("tenants", "unmap", B), capsys.readouterr().err.splitlines()[:1]) == (
        1,
        [f"refusing: {B} is not mapped to a team"],
    )


def test_list_prints_each_mapping_in_tenant_order(machine, capsys, examined):
    assert _cli("tenants", "map", B, "claims") == 0
    assert _cli("tenants", "map", A, "payments") == 0
    capsys.readouterr()
    assert _cli("tenants", "list") == 0
    examined(2, "mappings listed")
    assert capsys.readouterr().out.splitlines() == [f"{A} payments", f"{B} claims"]


def test_a_map_the_audit_log_cannot_record_is_refused_and_nothing_is_kept(machine, capsys, monkeypatch, examined):
    from onetrace_console.audit import AuditLog, AuditUnavailable

    root, log = machine

    def broken(self, *a, **kw):
        raise AuditUnavailable("the volume is gone")

    monkeypatch.setattr(AuditLog, "append", broken)
    got = _cli("tenants", "map", A, "payments")
    examined(1, "a map with the log failing")
    assert got == 1
    from onetrace_console import tenant_teams

    assert tenant_teams.load(root) == {}


def test_the_admin_page_lists_each_mapping_and_flags_a_team_no_longer_configured(machine, examined):
    assert _cli("tenants", "map", A, "payments") == 0
    from onetrace_console import admin_pages, tenant_teams

    root, _log = machine
    tenant_teams._write(root, {**tenant_teams.load(root), B: "growth"})
    facts = admin_pages.Facts(teams={"payments": {}, "claims": {}}, tenants=tenant_teams.load(root))
    page = admin_pages.page("tenants", facts)
    (listed,) = re.findall(r'<ul class="admin-list" data-admin="tenants">(.*?)</ul>', page)
    rows = [
        tuple(unescape(re.sub(r"<[^>]+>", "", v)) for v in re.findall(r"<b>[^<]*</b> (.*?)</span>", item))
        for item in re.findall(r"<li>(.*?)</li>", listed)
    ]
    examined(len(rows), "rows on /admin/tenants")
    assert admin_pages.PATHS["tenants"] == "admin/tenants"
    assert rows == [(A, "payments"), (B, "growth (not a team in teams)")]
