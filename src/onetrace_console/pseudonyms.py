"""Pseudonyms: who approved or declined, recorded without who they are.

A person's answer to a growth request is recorded, and replayed and shared with its record, so the record names a
per-console pseudonym, never their sign-in id: `principal:console:<console id>:<pseudonym>`.

- **One per person per console, random.** Given once, at the person's first need of one, and the same after. Never
  made from the sign-in id, so a guessed id can't be tested against it; another console gives the same person another.
  The console id is random too, made once.
- **The mapping is the only link**, in the store, so in the store's backup: `<store root>/pseudonyms/`, the console
  id in `CONSOLE_ID` and one file per pseudonym holding the sign-in id (an Entra ID tenant and object id, or a local
  account's name) and the name the person signed in with.
- **Given at a person's first sign-in**, local or OIDC, and the same after; a sign-in whose assignment can't be
  recorded is refused, with no session. A token's caller is not a person and gets none.
- **Assigning is audited once**, as `pseudonym.assigned`, naming the pseudonym; no entry holds the sign-in id. An
  assignment the audit log can't record is not kept. A changed display name is kept and audited as
  `pseudonym.renamed`, naming the pseudonym alone, never either name.
- **The console's own checks compare pseudonyms** (`is_person`) and never resolve the mapping, so nothing is audited.
- **Names**: an admin's page view resolves them in one audited read, `pseudonym.read`, naming the pseudonyms it
  resolved; the person sees their own name; anyone else sees "another approver", and nothing is audited.
- **Erasure** deletes the person's row (audited, `pseudonym.erased`): the pseudonym stays in records, decisions and
  the audit log, and nothing links it to them. Signing in again gives a new one.
- **Another console's pseudonym** is never this console's person; its name says which console it is from.
- **With replicas** (the coordination database), the mapping is in PostgreSQL (`PgPseudonyms`), so every instance
  gives one person one pseudonym and reads one console id. At the first start with it, a folder's rows are copied into
  empty tables once, under an advisory lock, audited once as `pseudonym.imported` with the count; where the tables
  already hold rows and the folder's differ (a pseudonym, a sign-in or the console id), the console refuses to start,
  naming the difference, and never picks one side. The folder is kept as it is, and not read after.
"""

from __future__ import annotations

import json
import re
import secrets
from pathlib import Path

from onetrace_console.bounded_json import load_json_bounded
from onetrace_console.store import _atomic_write

FOLDER = "pseudonyms"
CONSOLE_ID = "CONSOLE_ID"
PREFIX = "principal:console:"
_SHAPE = re.compile(r"principal:console:([0-9a-f]{16}):([0-9a-f]{32})")
#: What a person who isn't an admin sees for anyone but themselves.
ANOTHER = "another approver"
#: A pseudonym whose row was deleted: nothing links it to a person.
ERASED = "a person this console no longer names"
#: A pseudonym of another console, as a record moved here carries it: its person can't be checked here.
AT_CONSOLE = "approved at console {console}"
#: How long an assignment waits for another to finish, in seconds.
LOCK_WAIT_SECONDS = 10.0


class Pseudonyms:
    """The mapping under `<store_root>/pseudonyms/`, its writes and reads recorded through `audit`."""

    def __init__(self, store_root: Path, audit) -> None:
        self.root = Path(store_root) / FOLDER
        self.audit = audit

    # ------------------------------------------------------------------ the console id

    @property
    def console_id(self) -> str:
        """This console's id: random, made once, kept beside the mapping."""
        path = self.root / CONSOLE_ID
        try:
            got = path.read_text("ascii").strip()
        except FileNotFoundError:
            got = ""
        if re.fullmatch(r"[0-9a-f]{16}", got):
            return got
        from onetrace_console.audit import _file_lock

        with _file_lock(self.root / ".lock", LOCK_WAIT_SECONDS):
            try:
                got = path.read_text("ascii").strip()
            except FileNotFoundError:
                got = ""
            if not re.fullmatch(r"[0-9a-f]{16}", got):
                got = secrets.token_hex(8)
                _atomic_write(path, got.encode("ascii"))
        return got

    # ------------------------------------------------------------------ the rows

    def _rows(self) -> dict[str, dict]:
        """Each pseudonym's row, by pseudonym."""
        out: dict[str, dict] = {}
        for f in sorted(self.root.glob("*.json")) if self.root.is_dir() else ():
            try:
                row = load_json_bounded(f.read_text("utf-8"), f"the pseudonym row {f.name}")
            except (OSError, ValueError):
                continue
            if isinstance(row, dict) and re.fullmatch(r"[0-9a-f]{32}", f.stem):
                out[f.stem] = row
        return out

    def _mine(self, sign_in: str) -> str | None:
        """The pseudonym (its last part) of the person signed in as `sign_in`, if they have one."""
        return next((k for k, row in self._rows().items() if row.get("sign_in") == sign_in), None)

    def _here(self, principal: str) -> str | None:
        """The pseudonym's last part where `principal` is one of this console's, else None."""
        m = _SHAPE.fullmatch(principal)
        return m.group(2) if m and m.group(1) == self.console_id else None

    # ------------------------------------------------------------------ what the console uses

    def of(self, sign_in: str, display_name: str = "") -> str:
        """The person's pseudonym, as a principal; given and audited at their first need of one. The name they signed
        in with is kept for the pages that may show it."""
        from onetrace_console.audit import _file_lock

        #: Read before the lock: making the console id takes the same lock.
        cid = self.console_id
        with _file_lock(self.root / ".lock", LOCK_WAIT_SECONDS):
            found = self._mine(sign_in)
            if found is not None:
                path = self.root / f"{found}.json"
                row = load_json_bounded(path.read_text("utf-8"), f"the pseudonym row {path.name}")
                principal = f"{PREFIX}{cid}:{found}"
                if display_name and row.get("display_name") != display_name:
                    before = path.read_bytes()
                    row["display_name"] = display_name
                    _atomic_write(path, json.dumps(row, sort_keys=True).encode("utf-8"))
                    try:
                        #: Naming the pseudonym alone: neither name is written to the audit.
                        self.audit.record("console", "pseudonym.renamed", principal)
                    except Exception:
                        _atomic_write(path, before)
                        raise
                return principal
            new = secrets.token_hex(16)
            principal = f"{PREFIX}{cid}:{new}"
            from onetrace_console.audit import now_iso

            row = {"sign_in": sign_in, "display_name": display_name, "assigned_at": now_iso()}
            path = self.root / f"{new}.json"
            _atomic_write(path, json.dumps(row, sort_keys=True).encode("utf-8"))
            try:
                self.audit.record("console", "pseudonym.assigned", principal)
            except Exception:
                path.unlink(missing_ok=True)
                raise
            return principal

    def known(self, sign_in: str) -> bool:
        """Whether `sign_in` has a pseudonym already (someone has signed in with it, or one was given for it), without
        giving one."""
        return self._mine(sign_in) is not None

    def find(self, sign_in: str, *, viewer: str) -> str | None:
        """An admin's lookup of a person's pseudonym by their sign-in id, as an erasure asks: one audited read naming
        the pseudonym found; None, and nothing audited, where the person has none."""
        found = self._mine(sign_in)
        if found is None:
            return None
        principal = f"{PREFIX}{self.console_id}:{found}"
        self.audit.record(viewer, "pseudonym.read", "pseudonyms", {"pseudonyms": [principal]})
        return principal

    def is_person(self, principal: str, sign_in: str) -> bool:
        """Whether `principal` is the pseudonym of the person signed in as `sign_in`: the person's own pseudonym
        compared, the mapping never resolved, nothing audited."""
        here = self._here(principal)
        return here is not None and here == self._mine(sign_in)

    def names(self, principals: list[str], *, viewer: str, admin: bool) -> dict[str, str]:
        """What a page shows for each pseudonym to `viewer` (their sign-in id): to an admin, each person's name, in
        one audited read naming the pseudonyms resolved; to anyone else, their own name and "another approver"."""
        rows = self._rows()
        out: dict[str, str] = {}
        resolved: list[str] = []
        for principal in principals:
            m = _SHAPE.fullmatch(principal)
            here = self._here(principal)
            if m is None:
                #: Not a person's pseudonym (a propose's `role:growth-approver`): shown as it is.
                out[principal] = principal
            elif here is None:
                out[principal] = AT_CONSOLE.format(console=m.group(1))
            elif here not in rows:
                out[principal] = ERASED
            elif admin:
                row = rows[here]
                out[principal] = str(row.get("display_name") or row.get("sign_in") or "")
                resolved.append(principal)
            elif rows[here].get("sign_in") == viewer:
                out[principal] = str(rows[here].get("display_name") or "you")
            else:
                out[principal] = ANOTHER
        if resolved:
            self.audit.record(viewer, "pseudonym.read", "pseudonyms", {"pseudonyms": sorted(set(resolved))})
        return out

    def erase(self, principal: str, *, actor: str) -> bool:
        """Delete the person's row: their pseudonym stays wherever it was written, and nothing links it to them.
        Audited; False where this console holds no such row."""
        here = self._here(principal)
        if here is None:
            return False
        from onetrace_console.audit import _file_lock

        with _file_lock(self.root / ".lock", LOCK_WAIT_SECONDS):
            path = self.root / f"{here}.json"
            if not path.is_file():
                return False
            self.audit.record(actor, "pseudonym.erased", principal)
            path.unlink()
        return True


# ------------------------------------------------------------------------------------------------- in PostgreSQL

#: The mapping's tables in the coordination database: the console id, one row, and one row per pseudonym.
PG_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS console_identity (one boolean PRIMARY KEY DEFAULT true CHECK (one), "
    "console_id text NOT NULL)",
    "CREATE TABLE IF NOT EXISTS console_pseudonyms (pseudonym text PRIMARY KEY, sign_in text NOT NULL UNIQUE, "
    "display_name text NOT NULL, assigned_at text NOT NULL)",
)
#: The advisory lock every instance takes to make the tables and copy a folder's rows into them.
IMPORT_LOCK = "onetrace-console pseudonyms"


class PseudonymsDiffer(RuntimeError):
    """The store's pseudonyms folder and the database's tables both hold a mapping, and they differ."""


def mapping(store_root: Path, audit, coordination=None):
    """The mapping this console reads: in the coordination database where there is one, else in the store's folder."""
    if coordination is not None:
        return PgPseudonyms(coordination, audit, store_root)
    return Pseudonyms(store_root, audit)


class PgPseudonyms:
    """`Pseudonyms`' mapping in the coordination database: the same principals, the same audit, one per console."""

    def __init__(self, coordination, audit, store_root: Path) -> None:
        self.coordination, self.audit = coordination, audit
        self.folder = Pseudonyms(store_root, audit)

    def _tables(self, conn) -> None:
        for statement in PG_SCHEMA:
            conn.execute(statement)

    # ------------------------------------------------------------------ at start

    def start(self) -> int:
        """At a start with the coordination database: the tables made, and a folder's rows copied into them where both
        tables are empty, once, under the advisory lock, audited once (`pseudonym.imported`, with the count): that count,
        or 0. `PseudonymsDiffer` where the tables hold rows and the folder's differ. The folder is never changed."""
        from onetrace_console.replica_pg import _lock_key

        folder_id = self._folder_console_id()
        folder_rows = {k: str(row.get("sign_in", "")) for k, row in self.folder._rows().items()}
        with self.coordination.connect() as conn, conn.transaction():
            conn.execute("SELECT pg_advisory_xact_lock(%s)", (_lock_key(IMPORT_LOCK),))
            self._tables(conn)
            held_id = conn.execute("SELECT console_id FROM console_identity").fetchone()
            held = dict(conn.execute("SELECT pseudonym, sign_in FROM console_pseudonyms").fetchall())
            if held_id is None and not held:
                if folder_id is None and not folder_rows:
                    return 0
                conn.execute(
                    "INSERT INTO console_identity (console_id) VALUES (%s)", (folder_id or secrets.token_hex(8),)
                )
                for pseudonym, row in sorted(self.folder._rows().items()):
                    conn.execute(
                        "INSERT INTO console_pseudonyms (pseudonym, sign_in, display_name, assigned_at) "
                        "VALUES (%s, %s, %s, %s)",
                        (
                            pseudonym,
                            str(row.get("sign_in", "")),
                            str(row.get("display_name", "")),
                            str(row.get("assigned_at", "")),
                        ),
                    )
                #: Inside the transaction: an import the audit log can't record is not kept.
                self.audit.record("console", "pseudonym.imported", "pseudonyms", {"count": len(folder_rows)})
                return len(folder_rows)
            differ = []
            if folder_id is not None and held_id is not None and folder_id != held_id[0]:
                differ.append("the console id")
            for pseudonym, sign_in in sorted(folder_rows.items()):
                if pseudonym not in held:
                    differ.append(f"pseudonym {pseudonym}, in the folder alone")
                elif held[pseudonym] != sign_in:
                    differ.append(f"pseudonym {pseudonym}'s sign-in")
            if differ:
                raise PseudonymsDiffer(
                    f"the store's {FOLDER} folder and the coordination database's pseudonyms differ: "
                    + "; ".join(differ)
                    + ". The console uses the database's and never picks one side: make them one, then start again"
                )
            return 0

    def _folder_console_id(self) -> str | None:
        try:
            got = (self.folder.root / CONSOLE_ID).read_text("ascii").strip()
        except (FileNotFoundError, UnicodeDecodeError):
            return None
        return got if re.fullmatch(r"[0-9a-f]{16}", got) else None

    # ------------------------------------------------------------------ the console id

    @property
    def console_id(self) -> str:
        with self.coordination.connect() as conn, conn.transaction():
            self._tables(conn)
            conn.execute(
                "INSERT INTO console_identity (console_id) VALUES (%s) ON CONFLICT (one) DO NOTHING",
                (secrets.token_hex(8),),
            )
            return str(conn.execute("SELECT console_id FROM console_identity").fetchone()[0])

    def _here(self, principal: str) -> str | None:
        m = _SHAPE.fullmatch(principal)
        return m.group(2) if m and m.group(1) == self.console_id else None

    # ------------------------------------------------------------------ what the console uses

    def of(self, sign_in: str, display_name: str = "") -> str:
        """As `Pseudonyms.of`: given once, audited once; a changed display name kept and audited by the pseudonym
        alone. Each in one transaction with its audit, so what the audit log can't record is not kept."""
        from onetrace_console.audit import now_iso

        cid = self.console_id
        with self.coordination.connect() as conn, conn.transaction():
            self._tables(conn)
            row = conn.execute(
                "SELECT pseudonym, display_name FROM console_pseudonyms WHERE sign_in = %s FOR UPDATE", (sign_in,)
            ).fetchone()
            if row is not None:
                principal = f"{PREFIX}{cid}:{row[0]}"
                if display_name and row[1] != display_name:
                    conn.execute(
                        "UPDATE console_pseudonyms SET display_name = %s WHERE pseudonym = %s", (display_name, row[0])
                    )
                    #: Naming the pseudonym alone: neither name is written to the audit.
                    self.audit.record("console", "pseudonym.renamed", principal)
                return principal
            new = secrets.token_hex(16)
            made = conn.execute(
                "INSERT INTO console_pseudonyms (pseudonym, sign_in, display_name, assigned_at) VALUES (%s, %s, %s, %s) "
                "ON CONFLICT (sign_in) DO NOTHING RETURNING pseudonym",
                (new, sign_in, display_name, now_iso()),
            ).fetchone()
            if made is None:
                #: Another instance gave this person theirs a moment ago: the same one, read back.
                got = conn.execute("SELECT pseudonym FROM console_pseudonyms WHERE sign_in = %s", (sign_in,)).fetchone()
                return f"{PREFIX}{cid}:{got[0]}"
            principal = f"{PREFIX}{cid}:{new}"
            self.audit.record("console", "pseudonym.assigned", principal)
            return principal

    def _rows(self) -> dict[str, dict]:
        with self.coordination.connect() as conn, conn.transaction():
            self._tables(conn)
            got = conn.execute("SELECT pseudonym, sign_in, display_name FROM console_pseudonyms").fetchall()
        return {p: {"sign_in": s, "display_name": d} for p, s, d in got}

    def _mine(self, sign_in: str) -> str | None:
        return next((k for k, row in self._rows().items() if row["sign_in"] == sign_in), None)

    def known(self, sign_in: str) -> bool:
        """Whether `sign_in` has a pseudonym already (someone has signed in with it, or one was given for it), without
        giving one."""
        return self._mine(sign_in) is not None

    def find(self, sign_in: str, *, viewer: str) -> str | None:
        found = self._mine(sign_in)
        if found is None:
            return None
        principal = f"{PREFIX}{self.console_id}:{found}"
        self.audit.record(viewer, "pseudonym.read", "pseudonyms", {"pseudonyms": [principal]})
        return principal

    def is_person(self, principal: str, sign_in: str) -> bool:
        here = self._here(principal)
        return here is not None and here == self._mine(sign_in)

    def names(self, principals: list[str], *, viewer: str, admin: bool) -> dict[str, str]:
        rows, cid = self._rows(), self.console_id
        out: dict[str, str] = {}
        resolved: list[str] = []
        for principal in principals:
            m = _SHAPE.fullmatch(principal)
            here = m.group(2) if m and m.group(1) == cid else None
            if m is None:
                out[principal] = principal
            elif here is None:
                out[principal] = AT_CONSOLE.format(console=m.group(1))
            elif here not in rows:
                out[principal] = ERASED
            elif admin:
                out[principal] = str(rows[here]["display_name"] or rows[here]["sign_in"] or "")
                resolved.append(principal)
            elif rows[here]["sign_in"] == viewer:
                out[principal] = str(rows[here]["display_name"] or "you")
            else:
                out[principal] = ANOTHER
        if resolved:
            self.audit.record(viewer, "pseudonym.read", "pseudonyms", {"pseudonyms": sorted(set(resolved))})
        return out

    def erase(self, principal: str, *, actor: str) -> bool:
        here = self._here(principal)
        if here is None:
            return False
        with self.coordination.connect() as conn, conn.transaction():
            self._tables(conn)
            gone = conn.execute(
                "DELETE FROM console_pseudonyms WHERE pseudonym = %s RETURNING pseudonym", (here,)
            ).fetchone()
            if gone is None:
                return False
            self.audit.record(actor, "pseudonym.erased", principal)
        return True
