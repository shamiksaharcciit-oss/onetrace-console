"""Pseudonyms: who approved, recorded without who they are (console 1.2, approvals; `pseudonyms`).

1. One pseudonym per person per console, random, `principal:console:<console id>:<pseudonym>`: the same person gets
   the same one again; another console gives the same person another; nothing in it is made from the sign-in id.
2. The mapping is in the store (so in its backup), one file per pseudonym. Assigning is audited once, as
   "pseudonym.assigned", and no audit entry holds the sign-in id.
3. The console's own checks compare pseudonyms and never resolve the mapping: nothing is audited.
4. Names: an admin's page view resolves them in one audited read naming the pseudonyms it resolved; the person sees
   their own name; anyone else sees "another approver", and nothing is audited.
5. Erasure: the person's row is deleted (audited); the pseudonym stays wherever it was written, and nothing links it
   to them; signing in again gives a new one.
6. Another console's pseudonym is never this console's person; its name says which console approved.
"""

from __future__ import annotations

import re

import pytest

OID = "72f988bf-86f1-41af-91ab-2d7cd011db47/0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d"
OTHER = "72f988bf-86f1-41af-91ab-2d7cd011db47/11111111-2222-4333-8444-555555555555"
SHAPE = re.compile(r"principal:console:[0-9a-f]{16}:[0-9a-f]{32}")


@pytest.fixture
def made(tmp_path):
    from onetrace_console.audit import Audit, AuditLog
    from onetrace_console.pseudonyms import Pseudonyms

    log = AuditLog(tmp_path / "store" / "audit_log", head_location=tmp_path / "heads.jsonl")
    return Pseudonyms(tmp_path / "store", Audit(log)), log, tmp_path


def _events(log) -> list[tuple[str, str, str]]:
    return [(e["actor"], e["event"], e["object"]) for e in log.entries()]


def test_one_random_pseudonym_per_person_per_console(made, tmp_path, examined):
    from onetrace_console.audit import Audit, AuditLog
    from onetrace_console.pseudonyms import Pseudonyms

    p, _log, _ = made
    mine = p.of(OID, "Ada Example")
    examined(1, "person")
    assert SHAPE.fullmatch(mine), mine
    assert p.of(OID, "Ada Example") == mine
    assert Pseudonyms(tmp_path / "store", p.audit).of(OID) == mine
    assert p.of(OTHER) != mine
    elsewhere = Pseudonyms(tmp_path / "other", Audit(AuditLog(tmp_path / "other" / "audit_log", tmp_path / "h2")))
    theirs = elsewhere.of(OID)
    assert theirs.split(":")[2] != mine.split(":")[2] and theirs.split(":")[3] != mine.split(":")[3]
    for part in OID.replace("-", "").split("/"):
        assert part not in mine.replace("-", "")


def test_the_mapping_is_in_the_store_and_assigning_is_audited_once_without_the_sign_in_id(made, examined):
    p, log, tmp_path = made
    mine = p.of(OID, "Ada Example")
    p.of(OID, "Ada Example")
    files = sorted((tmp_path / "store" / "pseudonyms").glob("*.json"))
    examined(len(files), "mapping files")
    assert [f.stem for f in files] == [mine.rsplit(":", 1)[1]]
    assert _events(log) == [("console", "pseudonym.assigned", mine)]
    held = b"".join(f.read_bytes() for f in sorted((tmp_path / "store" / "audit_log").glob("*.jsonl")))
    assert OID.encode() not in held and OID.split("/")[1].encode() not in held and b"Ada" not in held


def test_the_console_s_own_check_compares_pseudonyms_and_audits_nothing(made):
    p, log, _ = made
    mine, theirs = p.of(OID), p.of(OTHER)
    before = len(log.entries())
    assert p.is_person(mine, OID) and not p.is_person(theirs, OID) and not p.is_person(mine, "nobody")
    assert len(log.entries()) == before


def test_names_to_an_admin_in_one_audited_read_to_the_person_their_own_to_others_another_approver(made, examined):
    from onetrace_console.pseudonyms import ANOTHER

    p, log, _ = made
    ada, bo = p.of(OID, "Ada Example"), p.of(OTHER, "Bo Example")
    before = len(log.entries())
    shown = p.names([ada, bo], viewer="admin-1", admin=True)
    examined(2, "pseudonyms")
    assert shown == {ada: "Ada Example", bo: "Bo Example"}
    new = log.entries()[before:]
    assert [(e["actor"], e["event"]) for e in new] == [("admin-1", "pseudonym.read")]
    assert sorted(new[0]["detail"]["pseudonyms"]) == sorted([ada, bo])
    before = len(log.entries())
    assert p.names([ada, bo], viewer=OID, admin=False) == {ada: "Ada Example", bo: ANOTHER}
    assert p.names([ada, bo], viewer="someone-else", admin=False) == {ada: ANOTHER, bo: ANOTHER}
    assert len(log.entries()) == before


def test_erasure_deletes_the_row_and_nothing_links_the_pseudonym_to_the_person(made, tmp_path):
    from onetrace_console.pseudonyms import ERASED

    p, log, _ = made
    ada = p.of(OID, "Ada Example")
    assert p.erase(ada, actor="admin-1")
    assert ("admin-1", "pseudonym.erased", ada) in _events(log)
    assert not list((tmp_path / "store" / "pseudonyms").glob("*.json"))
    assert p.names([ada], viewer="admin-1", admin=True) == {ada: ERASED}
    assert not p.is_person(ada, OID)
    again = p.of(OID, "Ada Example")
    assert again != ada and SHAPE.fullmatch(again)
    assert not p.erase(ada, actor="admin-1")


def test_another_console_s_pseudonym_is_never_this_console_s_person(made):
    from onetrace_console.pseudonyms import AT_CONSOLE

    p, log, _ = made
    p.of(OID)
    foreign = "principal:console:0123456789abcdef:" + "ab" * 16
    assert not p.is_person(foreign, OID)
    assert p.names([foreign], viewer="admin-1", admin=True) == {foreign: AT_CONSOLE.format(console="0123456789abcdef")}
    assert all(e["event"] != "pseudonym.read" for e in log.entries())


def test_an_assignment_the_audit_log_can_t_record_is_not_kept(made, monkeypatch, tmp_path):
    from onetrace_console.audit import AuditLog, AuditRefused, AuditUnavailable

    p, _log, _ = made

    def fail(*_a, **_k):
        raise AuditUnavailable("held for the test")

    monkeypatch.setattr(AuditLog, "append", fail)
    with pytest.raises(AuditRefused):
        p.of(OID)
    assert not list((tmp_path / "store" / "pseudonyms").glob("*.json"))
