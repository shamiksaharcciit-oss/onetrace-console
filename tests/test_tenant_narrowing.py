"""A mapped Entra tenant narrows a run's team on arrival, never widens it.

With teams configured, a run's team is its delivering token's (or its watched folder's). A run whose agent states an
Entra tenant (`agent_identity`, the `entra-agent-id` profile) that an admin mapped to a team is taken only where that
team is the delivery's own; mapped to another team, it is refused, nothing stored, and the answer names no other team.
A tenant no one mapped, a run that states none, and a console without teams take the run as before.

The run is the public 0.7 fixture with an `agent_identity` member on its first receipt, labelled 0.9 (the format that
carries the member), every digest recomputed (`tests.test_format_08_notice._with_08_members`). Values are
documentation-style GUIDs.
"""

from __future__ import annotations

import pytest

import tests.test_format_08_notice as notice
from tests.test_format_03 import _tar

TENANT = "aaaabbbb-0000-cccc-1111-dddd2222eeee"
OTHER_TENANT = "bbbbcccc-1111-dddd-2222-eeee3333ffff"
NARROWED = "Not stored: the run's agent states an Entra tenant mapped to another team."


def _member(tenant: str) -> dict:
    return {
        "profile": "entra-agent-id",
        "issuer": f"https://login.microsoftonline.com/{tenant}/v2.0",
        "tenant": tenant,
        "subject": "00001111-aaaa-2222-bbbb-3333cccc4444",
        "source": "configuration",
    }


@pytest.fixture
def delivery(tmp_path, monkeypatch):
    """The run's bytes, its first receipt stating `tenant` (or no member where None)."""

    def make(tenant: str | None) -> bytes:
        members = {"document in": {"agent_identity": _member(tenant)}} if tenant is not None else {}
        monkeypatch.setattr(notice, "MEMBERS", members)
        return _tar(notice._with_08_members(tmp_path / f"run-{tenant or 'none'}"))

    return make


def _accept(data: bytes, store, *, team: str, tenants: dict):
    import inspect

    from onetrace_console.ingest import accept

    assert "tenants" in inspect.signature(accept).parameters, "accept takes no tenant mapping"
    return accept(data, store, team=team, tenants=tenants)


def test_a_tenant_mapped_to_another_team_is_refused_naming_no_team_and_storing_nothing(delivery, store, examined):
    from onetrace_console.ingest import Rejection

    got = _accept(delivery(TENANT.upper()), store, team="alpha", tenants={TENANT: "beta"})
    examined(1, "a run of a tenant mapped to another team")
    assert isinstance(got, Rejection)
    assert (got.status, got.rows, got.body, got.narrowed) == (403, (NARROWED,), NARROWED + "\n", (TENANT, "beta"))
    assert store.runs() == ()


@pytest.mark.parametrize(
    ("stated", "tenants"),
    [
        (TENANT, {TENANT: "alpha"}),
        (TENANT, {OTHER_TENANT: "beta"}),
        (None, {TENANT: "beta"}),
    ],
    ids=["mapped to its own team", "not mapped", "no member"],
)
def test_a_run_its_mapping_does_not_narrow_is_taken_as_before(delivery, store, stated, tenants, examined):
    from onetrace_console.ingest import Accepted

    got = _accept(delivery(stated), store, team="alpha", tenants=tenants)
    examined(1, "a run its mapping leaves alone")
    assert isinstance(got, Accepted) and got.run.team == "alpha"


def test_without_teams_a_mapping_narrows_nothing(delivery, store, examined):
    from onetrace_console.ingest import Accepted

    got = _accept(delivery(TENANT), store, team="", tenants={TENANT: "beta"})
    examined(1, "a run on a console without teams")
    assert isinstance(got, Accepted)


# ------------------------------------------------------------------ over HTTP

from tests.test_audit_log import second  # noqa: E402, F401 - a fixture, requested by name
from tests.test_team_assignment import teams_console  # noqa: E402, F401 - a fixture, requested by name


def test_over_http_the_refusal_is_403_and_the_audit_log_names_both_teams(
    teams_console,
    delivery,
    second,
    monkeypatch,
    examined,  # noqa: F811
):
    import json
    import urllib.error

    from onetrace_console import serve, tenant_teams
    from onetrace_console.audit import Audit, AuditLog
    from tests.test_signin_flow import _post

    base, store, raw_b, _raw_none = teams_console
    log = AuditLog(serve.Handler.store_root / "audit_log", head_location=second / "heads.jsonl")
    monkeypatch.setattr(serve.Handler, "audit", Audit(log))
    tenant_teams._write(serve.Handler.store_root, {TENANT: "alpha"})
    try:
        status, body, _h, _ = _post(base, "/v1/runs", delivery(TENANT), headers={"Authorization": f"Bearer {raw_b}"})
    except urllib.error.HTTPError as e:
        status, body = e.code, e.read()
    examined(1, "a delivery the mapping narrows, over HTTP")
    assert (status, json.loads(body).get("body")) == (403, NARROWED + "\n")
    assert "alpha" not in json.loads(body).get("body") and store.runs() == ()
    (entry,) = [e for e in log.entries() if e["event"] == "run.narrowed"]
    token = serve.Handler.token_store.record_for(raw_b).token_id
    assert (entry["actor"], entry["object"], entry["detail"]) == (
        f"ingester:{token}",
        TENANT,
        {"tenant": TENANT, "mapped_team": "alpha", "team": "beta"},
    )
