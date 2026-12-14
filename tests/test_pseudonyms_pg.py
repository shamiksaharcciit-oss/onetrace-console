"""The pseudonyms' mapping in PostgreSQL, where the console's instances share the coordination database.

With replicas, every instance must give one person one pseudonym and read one console id, so the mapping is in the
database (`PgPseudonyms`). At the first start with it, a store's folder rows are copied into the empty tables once,
under an advisory lock, and the copy is audited once as `pseudonym.imported` with the count. Where the tables hold rows
and the folder's differ (a pseudonym, a sign-in or the console id), the console refuses to start, naming the
difference, and never picks one side. An empty folder copies nothing. A changed display name is audited as
`pseudonym.renamed`, naming the pseudonym alone.
"""

from __future__ import annotations

import threading

import pytest

from tests.test_audit_events import _audit
from tests.test_audit_log import second  # noqa: F401 - a fixture, by name


@pytest.fixture
def pg_dsn():
    from tests import pg_cluster

    if pg_cluster.available() is not None:
        pytest.skip(str(pg_cluster.available()))
    with pg_cluster.cluster() as server, pg_cluster.database(server) as dsn:
        yield dsn


def _form(name: str):
    """The PostgreSQL form's `name`, asserted present: the mapping in the coordination database."""
    from onetrace_console import pseudonyms

    got = getattr(pseudonyms, name, None)
    assert got is not None, f"with replicas, the pseudonyms' mapping is in the coordination database ({name})"
    return got


def _coordination(dsn: str):
    from onetrace_console import pg_auth
    from onetrace_console.replica_pg import Coordination

    pg_auth._methods.clear()
    return Coordination(dsn)


def _folder(tmp_path, audit):
    """A store's folder mapping with two people in it, made as a console without replicas makes it."""
    from onetrace_console.pseudonyms import Pseudonyms

    folder = Pseudonyms(tmp_path / "store", audit)
    ana = folder.of("tenant/ana", "Ana")
    bo = folder.of("tenant/bo", "Bo")
    return folder, ana, bo


def _events(audit, event: str) -> list[dict]:
    return [e for e in audit.log.entries() if e["event"] == event]


def test_two_instances_starting_together_import_the_folder_once(pg_dsn, tmp_path, second, examined):  # noqa: F811
    PgPseudonyms = _form("PgPseudonyms")

    audit = _audit(tmp_path / "audit_log", second / "heads.jsonl")
    folder, ana, bo = _folder(tmp_path, audit)
    counts: list[int] = []
    starts = [
        threading.Thread(
            target=lambda: counts.append(PgPseudonyms(_coordination(pg_dsn), audit, tmp_path / "store").start())
        )
        for _ in range(2)
    ]
    for t in starts:
        t.start()
    for t in starts:
        t.join(60)
    examined(2, "instances starting at once")
    assert sorted(counts) == [0, 2], counts
    imported = _events(audit, "pseudonym.imported")
    assert [(e["object"], e["detail"]) for e in imported] == [("pseudonyms", {"count": 2})]
    db = PgPseudonyms(_coordination(pg_dsn), audit, tmp_path / "store")
    assert db.console_id == folder.console_id
    assert db.of("tenant/ana") == ana and db.of("tenant/bo") == bo
    assert _events(audit, "pseudonym.assigned")[2:] == [], "the imported people are given nothing new"


def test_a_difference_between_the_folder_and_the_database_refuses_the_start(pg_dsn, tmp_path, second, examined):  # noqa: F811
    import json

    from onetrace_console.pseudonyms import FOLDER

    PgPseudonyms = _form("PgPseudonyms")
    PseudonymsDiffer = _form("PseudonymsDiffer")

    audit = _audit(tmp_path / "audit_log", second / "heads.jsonl")
    _folder(tmp_path, audit)
    PgPseudonyms(_coordination(pg_dsn), audit, tmp_path / "store").start()
    rows = sorted((tmp_path / "store" / FOLDER).glob("*.json"))
    changed = json.loads(rows[0].read_text("utf-8"))
    changed["sign_in"] = "tenant/someone-else"
    rows[0].write_text(json.dumps(changed), "utf-8")
    examined(1, "a folder row changed after the import")
    with pytest.raises(PseudonymsDiffer) as e:
        PgPseudonyms(_coordination(pg_dsn), audit, tmp_path / "store").start()
    said = str(e.value)
    assert f"pseudonym {rows[0].stem}'s sign-in" in said and "never picks one side" in said, said
    assert "tenant/someone-else" not in said and "tenant/ana" not in said, "a sign-in id is never shown"


def test_a_different_console_id_refuses_the_start(pg_dsn, tmp_path, second, examined):  # noqa: F811
    from onetrace_console.pseudonyms import CONSOLE_ID, FOLDER

    PgPseudonyms = _form("PgPseudonyms")
    PseudonymsDiffer = _form("PseudonymsDiffer")

    audit = _audit(tmp_path / "audit_log", second / "heads.jsonl")
    _folder(tmp_path, audit)
    PgPseudonyms(_coordination(pg_dsn), audit, tmp_path / "store").start()
    (tmp_path / "store" / FOLDER / CONSOLE_ID).write_text("0123456789abcdef", "ascii")
    examined(1, "a console id changed after the import")
    with pytest.raises(PseudonymsDiffer, match="the console id"):
        PgPseudonyms(_coordination(pg_dsn), audit, tmp_path / "store").start()


def test_an_empty_folder_imports_nothing(pg_dsn, tmp_path, second, examined):  # noqa: F811
    PgPseudonyms = _form("PgPseudonyms")

    audit = _audit(tmp_path / "audit_log", second / "heads.jsonl")
    db = PgPseudonyms(_coordination(pg_dsn), audit, tmp_path / "store")
    examined(1, "a store with no folder rows")
    assert db.start() == 0
    assert _events(audit, "pseudonym.imported") == []
    assert db._rows() == {}


def test_a_rename_in_the_database_is_audited_by_the_pseudonym_alone(pg_dsn, tmp_path, second, examined):  # noqa: F811
    PgPseudonyms = _form("PgPseudonyms")

    audit = _audit(tmp_path / "audit_log", second / "heads.jsonl")
    db = PgPseudonyms(_coordination(pg_dsn), audit, tmp_path / "store")
    principal = db.of("tenant/ana", "Ana Lopes")
    assert db.of("tenant/ana", "Ana López") == principal
    examined(1, "a rename")
    renamed = _events(audit, "pseudonym.renamed")
    assert [(e["object"], e["detail"]) for e in renamed] == [(principal, {})]
    text = "".join(p.read_text(encoding="utf-8") for p in audit.log.root.glob("*.jsonl"))
    assert "Ana" not in text and "tenant/ana" not in text
