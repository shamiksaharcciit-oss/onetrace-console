"""The admin's commands on the pseudonym mapping: `onetrace-console admin pseudonyms find | names | erase`.

1. `find` prints a person's pseudonym from their sign-in id, in one audited read naming it; `names` prints each
   pseudonym's name, in one audited read; `erase` deletes the row, audited; after it, `names` says the pseudonym names
   no one, and `find` finds nothing. No entry holds the sign-in id.
2. With the audit log off, each is refused and nothing changes.
3. Anything else is the usage line.
"""

from __future__ import annotations

import json

from tests.test_audit_events import _cli, cli_audited  # noqa: F401 - a fixture, requested by name
from tests.test_audit_log import second  # noqa: F401 - a fixture, requested by name

OID = "72f988bf-86f1-41af-91ab-2d7cd011db47/0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d"


def test_find_names_and_erase_each_audited_never_naming_the_sign_in_id(cli_audited, capsys, examined):  # noqa: F811
    from onetrace_console.audit import Audit
    from onetrace_console.pseudonyms import ERASED, Pseudonyms

    log, store_root = cli_audited
    ada = Pseudonyms(store_root, Audit(log)).of(OID, "Ada Example")
    capsys.readouterr()
    assert _cli("admin", "pseudonyms", "find", OID) == 0
    assert capsys.readouterr().out.strip() == ada
    assert _cli("admin", "pseudonyms", "names", ada) == 0
    assert capsys.readouterr().out.strip() == f"{ada}\tAda Example"
    assert _cli("admin", "pseudonyms", "erase", ada) == 0
    assert _cli("admin", "pseudonyms", "names", ada) == 0
    assert capsys.readouterr().out.strip().endswith(f"{ada}\t{ERASED}")
    assert _cli("admin", "pseudonyms", "find", OID) == 1
    got = [(e["actor"], e["event"], e["object"], e.get("detail") or {}) for e in log.entries()]
    examined(len(got), "entries")
    assert [g[:2] for g in got] == [
        ("console", "pseudonym.assigned"),
        ("cli", "pseudonym.read"),
        ("cli", "pseudonym.read"),
        ("cli", "pseudonym.erased"),
    ]
    assert got[1][3] == {"pseudonyms": [ada]} and got[2][3] == {"pseudonyms": [ada]} and got[3][2] == ada
    held = b"".join(f.read_bytes() for f in sorted((store_root / "audit_log").glob("*.jsonl")))
    assert OID.encode() not in held and OID.split("/")[1].encode() not in held


def test_with_the_audit_log_off_each_is_refused_and_nothing_changes(tmp_path, monkeypatch, capsys):
    from onetrace_console.audit import Audit
    from onetrace_console.config import ENV_VAR
    from onetrace_console.pseudonyms import Pseudonyms

    store_root = tmp_path / "data"
    ada = Pseudonyms(store_root, Audit()).of(OID, "Ada Example")
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"store_root": store_root.as_posix(), "sign_in": {"enabled": True}}), encoding="utf-8")
    monkeypatch.setenv(ENV_VAR, str(path))
    for argv in (("find", OID), ("names", ada), ("erase", ada)):
        assert _cli("admin", "pseudonyms", *argv) == 1, argv
        assert "the audit log is off" in capsys.readouterr().err
    assert len(list((store_root / "pseudonyms").glob("*.json"))) == 1


def test_anything_else_is_the_usage_line(capsys):
    from onetrace_console.__main__ import PSEUDONYMS_USAGE

    for argv in ((), ("find",), ("erase", "a", "b"), ("list", "x")):
        assert _cli("admin", "pseudonyms", *argv) == 2, argv
        assert PSEUDONYMS_USAGE in capsys.readouterr().err
