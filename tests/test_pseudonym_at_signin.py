"""Each signed-in person is given their pseudonym once, at their first sign-in.

The pseudonym is the only name a person's answers carry (`pseudonyms`). It is given at the first sign-in, local or
OIDC, audited once as `pseudonym.assigned`, and the same after. A sign-in whose assignment the audit log can't record is
refused as a sign-in whose `signin.ok` can't be recorded: 503, no session, nothing kept. A changed display name is kept
and audited as `pseudonym.renamed`, naming the pseudonym alone, never either name.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.test_audit_events import _audit, _sign_in_as, audited, signing  # noqa: F401 - fixtures, by name
from tests.test_audit_log import second  # noqa: F401 - a fixture, by name
from tests.test_explain_setup import local  # noqa: F401 - a fixture, by name
from tests.test_roles_enforcement import roles_enabled  # noqa: F401 - a fixture, by name

PASSWORD = "correct horse battery staple"


def _rows() -> list[Path]:
    from onetrace_console.pseudonyms import FOLDER
    from onetrace_console.serve import Handler

    folder = Path(Handler.store_root) / FOLDER
    return sorted(folder.glob("*.json")) if folder.is_dir() else []


def _assigned(log) -> list[str]:
    return [e["object"] for e in log.entries() if e["event"] == "pseudonym.assigned"]


def test_the_first_sign_in_gives_a_pseudonym_once_and_the_next_gives_the_same(signing, examined):
    (base, _token), log = signing
    assert _sign_in_as(base, "alice", PASSWORD) == 200
    first = _assigned(log)
    assert len(first) == 1 and first[0].startswith("principal:console:"), first
    assert len(_rows()) == 1
    assert _sign_in_as(base, "alice", PASSWORD) == 200
    assert _assigned(log) == first, "a second sign-in gives nothing new"
    assert len(_rows()) == 1
    assert "alice" not in [e["object"] for e in log.entries() if e["event"].startswith("pseudonym.")]
    examined(2, "sign-ins")


def test_a_sign_in_whose_assignment_can_t_be_recorded_is_refused_with_no_session(signing, monkeypatch, examined):
    from onetrace_console.audit import AuditRefused
    from onetrace_console.serve import Handler

    (base, _token), log = signing
    real = Handler.audit.record

    def record(actor, event, obj, detail=None, **kw):
        if event == "pseudonym.assigned":
            raise AuditRefused("the audit log can't be written")
        return real(actor, event, obj, detail, **kw)

    monkeypatch.setattr(Handler.audit, "record", record)
    assert _sign_in_as(base, "alice", PASSWORD) == 503
    assert _rows() == [], "an assignment the audit can't record is not kept"
    assert _assigned(log) == []
    examined(1, "a refused sign-in")


def test_a_changed_display_name_is_audited_by_the_pseudonym_alone(tmp_path, second, examined):  # noqa: F811
    from onetrace_console.pseudonyms import Pseudonyms

    on = _audit(tmp_path / "audit_log", second / "heads.jsonl")
    mapping = Pseudonyms(tmp_path / "store", on)
    principal = mapping.of("tenant/object-1", "Ana Lopes")
    assert mapping.of("tenant/object-1", "Ana Lopes") == principal
    assert mapping.of("tenant/object-1", "Ana López") == principal
    renamed = [e for e in on.log.entries() if e["event"] == "pseudonym.renamed"]
    assert [(e["object"], e["detail"]) for e in renamed] == [(principal, {})], "the pseudonym alone, no detail"
    text = "".join(p.read_text(encoding="utf-8") for p in on.log.root.glob("*.jsonl"))
    assert "Ana" not in text and "López" not in text and "Lopes" not in text
    assert "tenant/object-1" not in text
    examined(1, "a rename")


@pytest.mark.parametrize("unchanged", ["", "Ana Lopes"], ids=["no name given", "the same name"])
def test_no_rename_is_audited_where_the_name_doesn_t_change(tmp_path, second, unchanged, examined):  # noqa: F811
    from onetrace_console.pseudonyms import Pseudonyms

    on = _audit(tmp_path / "audit_log", second / "heads.jsonl")
    mapping = Pseudonyms(tmp_path / "store", on)
    mapping.of("tenant/object-1", "Ana Lopes")
    mapping.of("tenant/object-1", unchanged)
    assert [e for e in on.log.entries() if e["event"] == "pseudonym.renamed"] == []
    examined(1, "a sign-in with no new name")
