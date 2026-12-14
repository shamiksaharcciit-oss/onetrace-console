"""Content-addressed, immutable storage for received runs and the reports over them.

    Objects: content-addressed, immutable. Key = sha256 of the bytes.
    Runs: the folder layout preserved as a listing (`path -> object key`), so
    `GET /v1/runs/{id}/bundle` returns a tar that is byte-identical to what was
    delivered.

THE BYTES ARE NEVER TOUCHED
---------------------------
Everything here is received data. Files are read and written in binary, nothing is
decoded on the way in or out, and no path is normalised. A store that "helpfully" fixed a
line ending would destroy the only thing a receipt is for, silently, with a green exit
code. E10, and the reason `.gitattributes` in this repository says `* -text`.

IMMUTABLE MEANS REFUSING, NOT OVERWRITING
-----------------------------------------
Writing an object that already exists is allowed only when the bytes are identical, which
for a content address should be a tautology -- and is checked anyway, because "should be a
tautology" is what a silent corruption sounds like from the inside. A digest collision or
a damaged file makes `put` raise, never overwrite.

NOTHING PARTIAL IS EVER STORED
------------------------------
A run becomes visible when its record is written, and its record is written last. Objects
are content-addressed, so an object written for a run that was then rejected is not a
partial run -- it is unreferenced bytes with a name nobody holds. `ingest` validates
completely before it writes anything at all, so that case needs an interrupted process to
arise, not a rejected delivery.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import threading
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

from onetrace_console import storage
from onetrace_console.bounded_json import load_json_bounded

#: A store id is the sha256 of `run_id\x00chain_head`, so identity is
#: `(run_id, chain_head)` exactly, and the id can be computed
#: from the delivery without asking the store anything.
_KEY_SEPARATOR = b"\x00"

_SHA256 = re.compile(r"^[0-9a-f]{64}$")


#: What a stored run missing one of its objects reads as, everywhere -- the
#: shape of the "couldn't check" lines, never holds or contradicts. {objects}: the record's names
#: for them, in its listing's order.
MISSING_OBJECT = "couldn't check: the stored record is missing {objects}"


class StoreError(RuntimeError):
    """A store operation that cannot be completed honestly. Never silently repaired."""


class SameFileError(RuntimeError):
    """Two of a run's paths name one file on this host, and the second would be written over the
    first. Never an overwrite."""


def create_exclusively(target: Path, data: bytes, *, named: str) -> None:
    """Write a run's file under `target`, refusing if that file already exists.

    Staging and the check runner once wrote with `write_bytes`, which opens a file that
    already exists when a second path reaches it -- on Windows an 8.3 short name, a case variant,
    a trailing dot or space -- so a second member carrying the original bytes was written over an
    altered receipt, and the run was recorded as holding. Every folder a run is laid out in is
    new, so a file already there can only have been written by another of the run's own paths.
    """
    try:
        with open(target, "xb") as fh:
            fh.write(data)
    except FileExistsError:
        raise SameFileError(f"{named!r} names a file another of the run's paths already wrote on this host") from None


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def arrival_order(runs, *, newest_first: bool) -> list:
    """Runs by when they arrived, newest first or oldest first. Arrival is recorded to the second,
    so runs that share one are ordered by run name (run_id, A to Z), and only two runs sharing a
    name by their key. Never by the key first: a key is a digest of the record, which holds its
    recorded times, so the same runs built again get other keys, and a key-first order would
    differ from build to build (tests/test_arrival_ties.py)."""
    out = sorted(runs, key=lambda r: (r.run_id, r.key))
    out.sort(key=lambda r: r.received_at, reverse=newest_first)
    return out


def _team_part(team: str) -> bytes:
    """The team's part of a run's key: with teams, every run is keyed by its team, whether or not
    another team holds the run, so a key's shape tells no team that another holds it. Empty without a team."""
    return _KEY_SEPARATOR + b"team:" + team.encode("utf-8") if team else b""


def run_key(run_id: str, chain_head: str, team: str = "") -> str:
    """A run's key: the digest of its run id and chain head, and, with teams, its team's name."""
    return digest(run_id.encode("utf-8") + _KEY_SEPARATOR + chain_head.encode("utf-8") + _team_part(team))


def folder_key(run_id: str, chain_head: str, folder: str, team: str = "") -> str:
    """The key of a run read from the run folder `folder`, where another run folder carries the
    same run and chain head: runs are folders, not chain heads, so each such folder is a run of
    its own, read on its own, and its key -- the address of its pages -- is its folder's. The same
    folder gets the same key whichever of the two is read first. With teams, the team's part follows the folder's."""
    return digest(
        run_id.encode("utf-8")
        + _KEY_SEPARATOR
        + chain_head.encode("utf-8")
        + _KEY_SEPARATOR
        + b"folder:"
        + folder.encode("utf-8")
        + _team_part(team)
    )


@dataclass(frozen=True, slots=True)
class StoredRun:
    """One received run: what it is, what it is made of, and what was found about it.

    `listing` is `path -> object key` in the order the delivery carried, so the bundle
    can be rebuilt byte-for-byte AND file-for-file in the same order.

    `flags` is `run_id reused` and anything like it: a finding about the
    delivery rather than about the record. It is never a verdict -- verdicts come from the
    check runner reading the verifier's own report.

    The index fields (`pipeline`, `declared_stages`, `stage_count`) are recorded even
    though nothing in this slice reads them. They are cheap now and expensive to backfill:
    a run stored without them cannot be compared later without re-reading every bundle.
    """

    key: str
    run_id: str
    chain_head: str
    format: str
    listing: tuple[tuple[str, str], ...]
    received_at: str
    flags: tuple[str, ...] = ()
    pipeline: str = ""
    #: The stages the receipts declare (their `coverage.declared_stages`, in order, each once),
    #: the first LIST_CAP of them; `stage_count` counts them all, and `declared_digest` is the
    #: sha256 of them all, which is what runs are grouped and matched by.
    declared_stages: tuple[str, ...] = ()
    stage_count: int = 0
    #: The receipts delivered: files the manifest's chain names that the delivery holds, each
    #: counted once.
    recorded_count: int = 0
    #: The declared stages with at least one receipt
    #: delivered, and the retries recorded -- a further receipt of a stage after one of that
    #: stage's receipts failed with an error. Derived when the run is checked (`checks.DERIVED`).
    delivered_stages: int = 0
    retries: int = 0
    #: The declared stages whose last recorded attempt failed with an error, as
    #: JSON [[stage, error type], ...] in the declared order. Derived with the fields above.
    last_failed: str = ""
    #: The step the run stopped at by its own rule (`ingest.declined_at`), as JSON {"stage",
    #: "reason", "left": [...]}, or "null" where it did not stop at one. Derived with the fields above.
    declined: str = ""
    #: Whether the run closed and how it ended (`closing.ending_of`), as JSON {"closed", "ended_by",
    #: "last"}: its close receipt's own `onetrace.ended_by`, or the last step where it has none.
    #: Derived with the fields above.
    ending: str = ""
    #: The kinds and agents a format 0.5 run's steps record (`step_kinds.summary`), as JSON {"kinds", "agents"},
    #: or "" for a run in an earlier format. Derived with the fields above.
    kinds: str = ""
    #: Each step's mark and recorded times (`step_marks.of_attempts`), as JSON [{"step", "mark", "retries", "started",
    #: "ended"}, ...] in recorded order, or "" where not yet derived. Derived with the fields above.
    steps: str = ""
    #: What the run is where it is a re-run or a check's run (`rerun_label.kept`), as JSON, or "" for neither, or
    #: where not yet derived. Derived with the fields above.
    rerun: str = ""
    declared_digest: str = ""
    #: Rung 3, "nothing missing", as the run's own page decides it (`viewer.model.
    #: nothing_missing`), recorded when the run is checked: yes, no, couldnt-check or
    #: not-checked -- or empty, not established, where the viewer could not read the record.
    #: Home counts this, so it and the run's page cannot disagree.
    nothing_missing: str = ""
    #: "Committed by a known time" as the run's own page reads its own check (`viewer.model.
    #: anchor_reading`), recorded when the run is checked: yes, couldnt-check, failed or
    #: not-anchored -- or empty where the page has no own check whose rows it reads. The Overview
    #: counts this, so it and the run's page cannot disagree.
    anchored: str = ""
    #: "Signed by a known recorder" as the run's own page reads its own check (`viewer.model.
    #: signature_reading`), recorded when the run is checked: yes, untrusted, failed, unsigned,
    #: not-installed, couldnt-check or unreadable -- or empty where the page has no own check whose
    #: rows it reads. The Overview counts this.
    signed: str = ""
    #: "Ran as approved" as the run's own page reads it from its own check (`viewer.model.
    #: ran_as_approved`), recorded when the run is checked: approved, departed, edges-mismatch,
    #: no-plan, not-a-graph-run, cant-check, no-paths, does-not-verify or couldnt-check -- or empty where
    #: the page has no own check whose rows it reads. The runs list shows this.
    approved: str = ""
    #: "Records agree" as the run's own page decides rung 1 from its own check (`viewer.model.
    #: records_agree_reading`), recorded when the run is checked: yes, no, couldnt-check or
    #: not-checked -- or empty where the page has no own check it reads. `agree_why` is
    #: `no-outputs` where the check held without the run's output files required. Every page and
    #: count reads these through `records.state` alone.
    agree: str = ""
    agree_why: str = ""
    #: What a list shows of the run (the viewer's `list_row`, or why it refused), and the recorded
    #: digests Home's change markers read, as JSON: kept when the run is checked, so no later
    #: render reads its receipts again (otherwise one upload of three 14 MB receipts made
    #: every later ingest take 40 s). Empty where not yet derived.
    list_row: str = ""
    digests: str = ""
    #: Which derivation the fields above and rung 3 come from (`checks.DERIVED`); a run stored
    #: before it is re-derived at start-up, from its stored bytes.
    derived: str = ""
    #: key of the check runner's report object, and its exit status, once it has run.
    check_report: str = ""
    check_exit: str = ""
    check_verdict: str = ""
    #: Why the check could not be read, when it could not. Home shows the
    #: reason beside the count, because "could not be checked" without a reason
    #: is a number a reader can do nothing with.
    check_note: str = ""
    topology_report: str = ""
    topology_exit: str = ""
    #: Why the topology check was not run, when it was not. The stated reason:
    #: the reference check is shipped by no distribution at the pinned commit.
    #: Stored because `I-COULD-NOT-CHECK` quotes a STATED reason, and a reason
    #: that only ever existed in memory is not something a rule can quote.
    topology_note: str = ""
    #: The run folder it was read from, for a run a folder load delivered (`folder_load`); empty
    #: for a run delivered any other way. Where two folders carry the same run and chain head,
    #: each is stored under its own folder's key (`folder_key`) and pages name the folder.
    folder: str = ""
    #: The team the run belongs to, where `teams` is configured (`team_view`); empty for none. Written only
    #: when set, so a record made before teams reads, and is written back, as it was.
    team: str = ""

    def to_json(self) -> str:
        d = asdict(self)
        if not d["team"]:
            del d["team"]
        d["listing"] = [list(pair) for pair in self.listing]
        d["declared_stages"] = list(self.declared_stages)
        d["flags"] = list(self.flags)
        return json.dumps(d, indent=1, sort_keys=True, ensure_ascii=False) + "\n"

    @staticmethod
    def from_json(text: str) -> StoredRun:
        """Read a run's record, refusing -- with `ValueError`, saying what is wrong -- one whose
        fields are not the types this version writes (an int `received_at` once stopped
        the start, and a verdict with no reason blanked every other run's pages)."""
        d = load_json_bounded(text, "a stored run record")
        if not isinstance(d, dict):
            raise ValueError(f"the record is a {type(d).__name__}, not an object")
        _check_fields(d)
        d["listing"] = tuple((p, k) for p, k in d["listing"])
        d["declared_stages"] = tuple(d["declared_stages"])
        d["flags"] = tuple(d["flags"])
        return StoredRun(**d)


#: The field types a run's record is written in. The verdicts are `checks.VERDICTS` and the rung
#: states `viewer.model`'s own, each with the empty string for "none recorded"; spelled here
#: because `checks` imports this module (tests/test_fourth_review_fixes.py holds them in step).
_VERDICTS = ("", "holds", "contradicts", "rule_broken", "could_not_check")
_RUNG_STATES = ("", "yes", "no", "couldnt-check", "not-checked", "not-reached")
_ANCHOR_READINGS = ("", "yes", "couldnt-check", "failed", "not-anchored")
_SIGNATURE_READINGS = ("", "yes", "untrusted", "failed", "unsigned", "not-installed", "couldnt-check", "unreadable")
_COUNTS = ("stage_count", "recorded_count", "delivered_stages", "retries")
_LISTS = ("flags", "declared_stages")


#: A team's name, as `teams` gives it: lower-case letters, digits and hyphens, starting with a letter. A name a path
#: may be built from, so nothing else is one.
TEAM_NAME = re.compile(r"^[a-z][a-z0-9-]{0,62}$")


def _check_fields(d: dict) -> None:
    for name, value in d.items():
        if name == "listing":
            ok = isinstance(value, list) and all(
                isinstance(p, list) and len(p) == 2 and all(isinstance(x, str) for x in p) for p in value
            )
            want = "a list of [path, key] pairs"
        elif name in _LISTS:
            ok = isinstance(value, list) and all(isinstance(x, str) for x in value)
            want = "a list of strings"
        elif name in _COUNTS:
            ok = isinstance(value, int) and not isinstance(value, bool) and value >= 0
            want = "a whole number"
        else:
            ok = isinstance(value, str)
            want = "a string"
        if not ok:
            raise ValueError(f"`{name}` is {_shown(value)}, not {want}")
    #: Every name a record gives that this console later joins into a path: its own key (the
    #: folder its pages are written under), each listing path (where the run is laid out) and
    #: each object key. Probed: `..\\..\\..\\escaped_key` once wrote pages
    #: outside the pages folder, and `../../escaped.txt` a file outside the store.
    if d.get("team") and not TEAM_NAME.match(d["team"]):
        raise ValueError(f"`team` is {_shown(d['team'])}, not a team's name")
    if "key" in d and not _SHA256.match(d["key"]):
        raise ValueError(f"`key` is {_shown(d['key'])}, not a sha256 run key")
    for path, key in d.get("listing", ()):
        why = _outside(path)
        if why:
            raise ValueError(f"the listing path {_shown(path)} {why}")
        if not _SHA256.match(key):
            raise ValueError(f"the listing's object key {_shown(key)} is not a sha256 key")
    if d.get("check_verdict", "") not in _VERDICTS:
        raise ValueError(f"`check_verdict` is {_shown(d['check_verdict'])}, not one of {list(_VERDICTS[1:])}")
    if d.get("nothing_missing", "") not in _RUNG_STATES:
        raise ValueError(f"`nothing_missing` is {_shown(d['nothing_missing'])}, not one of {list(_RUNG_STATES[1:])}")
    if d.get("signed", "") not in _SIGNATURE_READINGS:
        raise ValueError(f"`signed` is {_shown(d['signed'])}, not one of {list(_SIGNATURE_READINGS[1:])}")
    if d.get("anchored", "") not in _ANCHOR_READINGS:
        raise ValueError(f"`anchored` is {_shown(d['anchored'])}, not one of {list(_ANCHOR_READINGS[1:])}")
    if d.get("check_verdict") == "could_not_check" and not (d.get("check_note") or d.get("topology_note")):
        #: The check runner records a reason with every could_not_check; a record without one
        #: was not written by it, and an incident would have nothing to quote.
        raise ValueError("`check_verdict` is could_not_check with no stated reason")


def _outside(path: str) -> str:
    """Why a stored path would lead out of the folder a run is laid out in, or "", alike on every host (a name Windows
    can't hold is refused where it is written as a file, `checks.unholdable_here`), as `ingest._unsafe_path` asks."""
    if not path or "\\" in path:
        return "is empty or holds a backslash"
    if re.match(r"^[A-Za-z]:", path) or path.startswith("/"):
        return "is an absolute path"
    if ".." in path.split("/"):
        return "steps out with '..'"
    return ""


def _shown(value) -> str:
    text = repr(value)
    return text if len(text) <= 60 else text[:57] + "..."


@dataclass
class Store:
    """Files on disk. No database driver, because the console ships as a container the
    customer runs and every dependency is one more thing that must be present offline.

    No index at all today -- every run's own record is a file, `runs()` reads them all
    directly, and there is nothing yet large enough to need one in front of that. (An
    earlier draft of this docstring said `sqlite3` "when there is something to index";
    corrected, having measured that nothing here has ever imported it.) If an
    index arrives later, the same property should hold: a run's own record stays a file,
    so the store survives its index being deleted, and nothing lives only in the index.
    """

    root: Path
    #: Where the store's records and objects are kept (`storage.Backend`): the folder `root` where none is given, laid
    #: out as console 0.9.x lays it out. The per-run folders (`OWNED_FOLDERS`), noise fields and neighbours' batches
    #: stay under `root`.
    backend: storage.Backend | None = None
    _objects: Path = field(init=False)
    _runs: Path = field(init=False)
    #: The run records the last `runs()` could not read, by file name and what is wrong, and
    #: the same for comparisons -- with the keys their file names carry, so their
    #: old pages can be replaced by pages saying so.
    unreadable_runs: tuple[str, ...] = field(default=(), init=False)
    unreadable_run_keys: tuple[str, ...] = field(default=(), init=False)
    unreadable_comparisons: tuple[str, ...] = field(default=(), init=False)
    unreadable_comparison_keys: tuple[str, ...] = field(default=(), init=False)
    #: Each run and rule whose incidents the last `incidents.derive` could not derive, named
    #: Set there, read by the pages that count incidents.
    underived: tuple[str, ...] = field(default=(), init=False)
    #: This thread's reading scope (`reading`): its depth, and the records read in it.
    _local: threading.local = field(default_factory=threading.local, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        self.root = Path(self.root)
        self._objects = self.root / "objects"
        self._runs = self.root / "runs"
        if self.backend is None:
            self.backend = storage.FolderBackend(self.root)
        if self._folder:
            for d in (self._objects, self._runs):
                d.mkdir(parents=True, exist_ok=True)

    @property
    def _folder(self) -> bool:
        """The store's backend is its own folder, `root`."""
        return isinstance(self.backend, storage.FolderBackend) and self.backend.root == self.root

    @property
    def _b(self) -> storage.Backend:
        assert self.backend is not None
        return self.backend

    def _named(self, folder: str, key: str) -> str:
        """The backend's name of `key`'s record under `folder`; on the folder, the folder is made as 0.9.x made it."""
        if self._folder:
            (self.root / folder).mkdir(parents=True, exist_ok=True)
        return f"{folder}/{key}.json"

    def _records(self, folder: str) -> list[str]:
        """The names of the records directly under `folder`, sorted."""
        return [n for n in storage.names(self._b, f"{folder}/") if n.endswith(".json") and n.count("/") == 1]

    def _read_bytes(self, name: str) -> bytes | None:
        """A name's bytes, or None where it is not held. In a reading (`reading`), a name another process held past
        the bound (`storage.Busy`) is Busy again at once for the rest of the reading: on Windows a record held for
        good costs the bound once per request or build, not once per page that reads it. A write forgets it."""
        read = self._read()
        busy = read.get("busy", {}) if read is not None else {}
        if name in busy:
            raise busy[name]
        try:
            got = self._b.read(name)
        except storage.Busy as e:
            if read is not None:
                read.setdefault("busy", {})[name] = e
            raise
        return None if got is None else got[0]

    # ------------------------------------------------------------------ reading

    @contextmanager
    def reading(self):
        """One request's or one build's reading: within it, on this thread, `runs()` and
        `comparisons()` read the records once and give the same records again, so a page that asks
        for every run reads none of them a second time. Any write through this store forgets what
        was read, so the next read is fresh; outside a reading, every call reads the files, as
        before. Nested readings are one reading. Another thread's reading is its own."""
        local = self._local
        if getattr(local, "depth", 0):
            local.depth += 1
            try:
                yield self
            finally:
                local.depth -= 1
            return
        local.depth, local.read = 1, {}
        try:
            yield self
        finally:
            local.depth, local.read = 0, None

    def _read(self) -> dict | None:
        """This thread's records read in its reading; None outside one."""
        return getattr(self._local, "read", None)

    def _forget(self) -> None:
        """A write: what this thread's reading has read is read again."""
        read = self._read()
        if read is not None:
            read.clear()

    # ------------------------------------------------------------------ objects

    def _object_name(self, key: str) -> str:
        if not _SHA256.match(key):
            raise StoreError(f"not an object key: {key!r}")
        return f"objects/{key[:2]}/{key}"

    def _object_path(self, key: str) -> Path:
        """Where the folder backend keeps the object `key`."""
        return self.root / self._object_name(key)

    def put(self, data: bytes) -> str:
        """Store bytes, return their key. Idempotent; refuses to overwrite differing bytes."""
        key = digest(data)
        try:
            if self._b.create(self._object_name(key), data):
                self._forget()
        except storage.Differs:
            existing = self._read_bytes(self._object_name(key)) or b""
            raise StoreError(
                f"object {key} already holds different bytes ({len(existing)} on disk, "
                f"{len(data)} offered). A content address cannot mean two things; this "
                f"is corruption or a collision and either way it is not repaired here."
            ) from None
        return key

    def get(self, key: str) -> bytes:
        data = self._read_bytes(self._object_name(key))
        if data is None:
            raise StoreError(f"no object {key}")
        got = digest(data)
        if got != key:
            # Read-time verification, because a store that only checks on the way in is a
            # store that tells you about corruption at the worst possible moment.
            raise StoreError(f"object {key} reads back as {got}: the bytes on disk moved")
        return data

    def has(self, key: str) -> bool:
        return storage.exists(self._b, self._object_name(key))

    # --------------------------------------------------------------------- runs

    def _run_name(self, key: str) -> str:
        if not _SHA256.match(key):
            raise StoreError(f"not a run key: {key!r}")
        return f"runs/{key}.json"

    def _run_path(self, key: str) -> Path:
        """Where the folder backend keeps the record of the run `key`."""
        return self.root / self._run_name(key)

    def missing(self, run: StoredRun) -> tuple[str, ...]:
        """The record's names for the objects it lists that this store does not hold, in its
        listing's order."""
        return tuple(path for path, key in run.listing if not self.has(key))

    def put_run(self, run: StoredRun) -> None:
        """Write the run's record. This is the act that makes a run visible -- so it is done only
        once every object the record names is held here ("complete or nothing"): otherwise
        refused, and nothing is written."""
        gone = self.missing(run)
        if gone:
            raise StoreError(
                f"not written: the record of run {run.key} names {', '.join(gone)}, which this store does not hold"
            )
        self._b.replace(self._run_name(run.key), run.to_json().encode("utf-8"))
        self._forget()

    def _as_held(self, run: StoredRun) -> StoredRun:
        """A run whose record names an object this store does not hold reads as could not check,
        on every page and count that reads it -- never its stored verdict. Its record is not
        rewritten: a record is never repaired."""
        gone = self.missing(run)
        if not gone:
            return run
        #: Its stored rung 1 reading goes too: it was read from objects no longer all here.
        return replace(
            run,
            check_verdict="could_not_check",
            check_note=MISSING_OBJECT.format(objects=", ".join(gone)),
            agree="",
            agree_why="",
        )

    def get_run(self, key: str) -> StoredRun | None:
        name = self._run_name(key)
        read = self._read()
        if read is not None:
            #: In a reading: the run as it read it, whether with every run or alone. A key it has
            #: not read -- none such, or a record it could not read -- is looked for on disk, as
            #: before, and a record read alone is kept for the rest of the reading.
            if "runs" in read and "by_key" not in read:
                read["by_key"] = {r.key: r for r in read["runs"][0]}
            for held in (read.get("by_key"), read.get("one")):
                if held is not None and key in held:
                    return held[key]
        data = self._read_bytes(name)
        if data is None:
            return None
        try:
            run = self._as_held(StoredRun.from_json(data.decode("utf-8")))
            if read is not None:
                read.setdefault("one", {})[key] = run
            return run
        except _UNREADABLE as e:
            raise StoreError(f"the stored record {_leaf(name)} cannot be read: {_why(e)}") from None

    def runs(self) -> tuple[StoredRun, ...]:
        """Every stored run, newest delivery first; runs sharing an arrival second by run name, A
        to Z, and two sharing a name by key (`arrival_order`), so the order is the same on every
        host and every build (tests/test_arrival_ties.py).

        A run record this version cannot read -- damaged, wrong-typed, nested past what JSON
        reads, or written by a later version with a field this one does not know -- is left
        out and named in `unreadable_runs`, so Home can say so, instead of stopping every page,
        ingest and start. It is never
        repaired."""
        read = self._read()
        if read is not None and "runs" in read:
            runs, self.unreadable_runs, self.unreadable_run_keys = read["runs"]
            return runs
        out, unreadable, keys = [], [], []
        alone = read.get("one", {}) if read is not None else {}
        for name in self._records("runs"):
            leaf = _leaf(name)
            stem = leaf[: -len(".json")]
            if stem in alone:
                #: Read alone earlier in this reading: that record, not read again.
                out.append(alone[stem])
                continue
            try:
                data = self._read_bytes(name)
                if data is None:
                    continue
                out.append(self._as_held(StoredRun.from_json(data.decode("utf-8"))))
            except _UNREADABLE as e:
                unreadable.append(f"{leaf}: {_why(e)}")
                keys.append(stem)
        self.unreadable_runs, self.unreadable_run_keys = tuple(unreadable), tuple(keys)
        runs = tuple(arrival_order(out, newest_first=True))
        if read is not None:
            read["runs"] = (runs, self.unreadable_runs, self.unreadable_run_keys)
        return runs

    def runs_with_id(self, run_id: str) -> tuple[StoredRun, ...]:
        return tuple(r for r in self.runs() if r.run_id == run_id)

    # -------------------------------------------------------------- comparisons

    def _comparison_name(self, key: str) -> str:
        if not _SHA256.match(key):
            raise StoreError(f"not a comparison key: {key!r}")
        return self._named("comparisons", key)

    def put_comparison(self, comparison) -> None:
        """Write a comparison's record. Separate from runs: a comparison is ABOUT runs.

        Kept in its own directory so that `runs()` cannot accidentally count comparisons —
        Home's numbers are counts of runs, and a count that silently included something else
        would be the exact failure the console's five prohibitions are about.
        """
        self._b.replace(self._comparison_name(comparison.key), comparison.to_json().encode("utf-8"))
        self._forget()

    def comparison_names(self) -> set[str]:
        """The keys of the comparisons held, from their files' names alone."""
        return {_leaf(n)[: -len(".json")] for n in self._records("comparisons")}

    def withdraw_comparison(self, key: str) -> None:
        """Take back a comparison's record just written: its making could not be recorded (`audit`)."""
        self._b.delete(self._comparison_name(key))
        self._forget()

    def withdraw_run(self, key: str) -> None:
        """Take back a run's record just written: its delivery could not be recorded (`audit`). Its objects stay, as
        any object does, kept by their digest."""
        self._b.delete(self._run_name(key))
        self._forget()

    def get_comparison(self, key: str):
        from onetrace_console.compare import StoredComparison

        name = self._comparison_name(key)
        data = self._read_bytes(name)
        if data is None:
            return None
        try:
            return StoredComparison.from_json(data.decode("utf-8"))
        except _UNREADABLE + (AttributeError,) as e:
            #: As `get_run`: a record it holds and cannot read is said as that, never raised bare.
            raise StoreError(f"the stored comparison record {_leaf(name)} cannot be read: {_why(e)}") from None

    def comparisons(self) -> tuple:
        from onetrace_console.compare import StoredComparison

        read = self._read()
        if read is not None and "comparisons" in read:
            comparisons, self.unreadable_comparisons, self.unreadable_comparison_keys = read["comparisons"]
            return comparisons
        if self._folder and not (self.root / "comparisons").is_dir():
            return ()
        #: As `runs`: a comparison record it cannot read is left out, never repaired -- and
        #: named, never dropped without a word.
        out, unreadable, keys = [], [], []
        for name in self._records("comparisons"):
            leaf = _leaf(name)
            try:
                data = self._read_bytes(name)
                if data is None:
                    continue
                out.append(StoredComparison.from_json(data.decode("utf-8")))
            except _UNREADABLE + (AttributeError,) as e:
                unreadable.append(f"{leaf}: {_why(e)}")
                keys.append(leaf[: -len(".json")])
        self.unreadable_comparisons = tuple(unreadable)
        self.unreadable_comparison_keys = tuple(keys)
        if read is not None:
            read["comparisons"] = (tuple(out), self.unreadable_comparisons, self.unreadable_comparison_keys)
        return tuple(out)

    # ------------------------------------------------------------ drift reports

    def _drift_name(self, key: str) -> str:
        if not _SHA256.match(key):
            raise StoreError(f"not a drift report key: {key!r}")
        return self._named("drift", key)

    def put_drift(self, key: str, record: dict) -> None:
        """Keep what `onetrace drift` wrote over a pipeline's runs (`drift.run_drift`). In its own
        directory, as comparisons are: `runs()` never counts it."""
        self._b.replace(
            self._drift_name(key), json.dumps(record, sort_keys=True, separators=(",", ":")).encode("utf-8")
        )

    def get_drift(self, key: str) -> dict | None:
        name = self._drift_name(key)
        data = self._read_bytes(name)
        if data is None:
            return None
        leaf = _leaf(name)
        try:
            record = load_json_bounded(data.decode("utf-8"), leaf)
        except _UNREADABLE as e:
            raise StoreError(f"the stored drift report {leaf} cannot be read: {_why(e)}") from None
        if not isinstance(record, dict):
            raise StoreError(f"the stored drift report {leaf} is not an object")
        return record

    # --------------------------------------------------------- references, verdicts, profiles

    #: What `onetrace reference make`, `onetrace verdict` and `onetrace profile` wrote over stored runs
    #: (`verdicts`), each kind in its own directory, as drift reports are: `runs()` never counts them.
    KEPT_KINDS = ("references", "verdicts", "profiles", "linked_checks")

    def _kept_name(self, kind: str, key: str) -> str:
        if kind not in self.KEPT_KINDS:
            raise StoreError(f"not a kind of kept report: {kind!r}")
        if not _SHA256.match(key):
            raise StoreError(f"not a {kind} key: {key!r}")
        return self._named(kind, key)

    #: The folders beside the store that hold one file or folder per run or per comparison, by its key, and whose:
    #: a benchmark's mark (`benchmarks`), what was kept beside a run (`beside`), expectations declared after a run
    #: (`expectations-after`), a run's decision records (`decisions`), one folder per run, and a comparison's
    #: explanation (`x`). A module reaches them only through `kept_path` and `kept_owners`, which a team's view
    #: (`team_view.TeamView`) answers for its own keys alone.
    OWNED_FOLDERS = {
        "benchmarks": "run",
        "beside": "run",
        "expectations-after": "run",
        #: The checks a run held before it was checked again (`check_again`).
        "checks-earlier": "run",
        "decisions": "run",
        "x": "comparison",
    }

    def kept_path(self, folder: str, owner: str, name: str | None = None, *, kind: str | None = None) -> Path | None:
        """Where `owner`'s (a run's or a comparison's key) record is kept under `folder`: at `name`, or at the
        owner's key itself. A store answers for any owner; a team's view for its own alone, else None. `kind`
        ("run" or "comparison") names whose a folder not in `OWNED_FOLDERS` is, where its module names it."""
        if folder not in self.OWNED_FOLDERS and kind not in ("run", "comparison"):
            raise StoreError(f"{folder!r} is not a folder kept per run or per comparison")
        return self.root / folder / (name if name is not None else owner)

    def kept_names(self, folder: str) -> list[str]:
        """The names of what is kept under `folder`, sorted: each a run's key with its suffix, for a run's
        folder. A team's view lists its own owners' alone."""
        if folder not in self.OWNED_FOLDERS:
            raise StoreError(f"{folder!r} is not a folder kept per run or per comparison")
        where = self.root / folder
        return sorted(p.name for p in where.iterdir()) if where.is_dir() else []

    #: Where a run's old key is kept, by that key, once `run assign` gave the run a team's key: the
    #: map from old key to new, beside the runs, which a page's old address is redirected by.
    MOVED = "moved"

    def moved_to(self, key: str) -> str | None:
        """The key the run once keyed `key` has now, or None for a key no run was moved from."""
        if not _SHA256.match(key):
            return None
        try:
            data = self._read_bytes(f"{self.MOVED}/{key}.json")
            if data is None:
                return None
            got = load_json_bounded(data.decode("utf-8"), "a moved run's key")
        except (OSError, ValueError, UnicodeDecodeError):
            return None
        new = got.get("key") if isinstance(got, dict) else None
        return new if isinstance(new, str) and _SHA256.match(new) else None

    def put_moved(self, old: str, new: str) -> None:
        """Keep that the run keyed `old` is now keyed `new`; every old key that led to `old` now leads to `new`."""
        if not (_SHA256.match(old) and _SHA256.match(new)):
            raise StoreError(f"not a pair of run keys: {old!r}, {new!r}")
        self._named(self.MOVED, old)
        for name in self._records(self.MOVED):
            if self.moved_to(_leaf(name)[: -len(".json")]) == old:
                self._b.replace(name, json.dumps({"key": new}).encode("utf-8"))
        if new != old:
            self._b.replace(f"{self.MOVED}/{old}.json", json.dumps({"key": new}).encode("utf-8"))
        self._b.delete(f"{self.MOVED}/{new}.json")

    def rekey(self, run: StoredRun, new: str, team: str) -> None:
        """`run`, given `team` and the key `new` (`team_assign.assign`): its record, what is kept by its key under
        `OWNED_FOLDERS`, the comparisons and kept records that name it, and the map from its old key to the new. A
        pair's linked check is kept by both runs' keys, so one naming it is let go, to be checked again when next
        drawn."""
        old = run.key
        self.put_run(replace(run, key=new, team=team))
        if new == old:
            return
        self._b.delete(self._run_name(old))
        for folder in ("comparisons", "drift", *self.KEPT_KINDS):
            for name in self._records(folder):
                data = self._read_bytes(name)
                text = "" if data is None else data.decode("utf-8")
                if old not in text:
                    continue
                if folder == "linked_checks":
                    self._b.delete(name)
                else:
                    self._b.replace(name, text.replace(old, new).encode("utf-8"))
        for folder, whose in self.OWNED_FOLDERS.items():
            where = self.root / folder
            if whose != "run" or not where.is_dir():
                continue
            for path in sorted(where.iterdir()):
                if path.name.split(".", 1)[0] != old:
                    continue
                target = where / (new + path.name[len(old) :])
                if path.is_file():
                    _atomic_write(target, path.read_text(encoding="utf-8").replace(old, new).encode("utf-8"))
                    path.unlink()
                else:
                    path.replace(target)
        self.put_moved(old, new)
        self._forget()

    def noise_folder(self) -> Path:
        """Where each pipeline's noise fields are kept (`noise`): a setting of the pipeline, by its stage list's digest,
        for the whole console."""
        return self.root / "noise"

    def neighbours_root(self) -> Path:
        """Where the neighbours' batches are kept: the embeddings of runs' kept inputs. A team's view keeps its own
        under a folder of its own, so no team's inputs are embedded beside another's."""
        from onetrace_console.neighbours import FOLDER

        return self.root / FOLDER

    def has_decision_exports(self) -> bool:
        """Whether any decision export is held: on the folder, as 0.9.x answers it, whether its folder is there."""
        if self._folder:
            return (self.root / "decision_exports").is_dir()
        return bool(self._b.list("decision_exports/", limit=1))

    def put_kept(self, kind: str, key: str, record: dict) -> None:
        self._b.replace(
            self._kept_name(kind, key), json.dumps(record, sort_keys=True, separators=(",", ":")).encode("utf-8")
        )

    def get_kept(self, kind: str, key: str) -> dict | None:
        name = self._kept_name(kind, key)
        data = self._read_bytes(name)
        if data is None:
            return None
        leaf = _leaf(name)
        try:
            record = load_json_bounded(data.decode("utf-8"), leaf)
        except _UNREADABLE as e:
            raise StoreError(f"the stored {kind} record {leaf} cannot be read: {_why(e)}") from None
        if not isinstance(record, dict):
            raise StoreError(f"the stored {kind} record {leaf} is not an object")
        return record

    # --------------------------------------------------------- decision exports

    def _decision_export_name(self, key: str) -> str:
        if not _SHA256.match(key):
            raise StoreError(f"not a decision export key: {key!r}")
        return self._named("decision_exports", key)

    def put_decision_export(self, export) -> None:
        """Write a decision export's record. Separate from `runs/` and `comparisons/`
        for the same reason those are separate from each other: `runs()` must never
        silently start counting something that is not a run.

        This method, like `get_decision_export` and `decision_exports` below, imports
        `onetrace_console.onedoor_ext` -- but only from inside the method body, and
        only when actually called. Nothing at this module's own import time reaches
        into the extension; a disabled console (the extension route never wired up)
        never calls these at all, so `store.py` importing cleanly proves nothing by
        itself -- see `tests/test_onedoor_ext_isolation.py`, which checks the thing
        that actually matters: that the disabled *route* never runs this code.
        """
        self._b.replace(self._decision_export_name(export.key), export.to_json().encode("utf-8"))

    def has_decision_export(self, key: str) -> bool:
        """Whether a record is filed under `key`, without reading it: a malformed record
        must not make a re-delivery fail."""
        return storage.exists(self._b, self._decision_export_name(key))

    def get_decision_export(self, key: str):
        from onetrace_console.onedoor_ext.decisions import StoredDecisionExport

        data = self._read_bytes(self._decision_export_name(key))
        if data is None:
            return None
        return StoredDecisionExport.from_json(data.decode("utf-8"))

    def decision_exports(self) -> tuple:
        from onetrace_console.onedoor_ext.decisions import StoredDecisionExport

        return tuple(
            StoredDecisionExport.from_json((self._read_bytes(n) or b"").decode("utf-8"))
            for n in self._records("decision_exports")
        )

    def decision_export_records(self) -> tuple[tuple[str, bytes], ...]:
        """Every decision record as (its filename's stem, its raw bytes), unparsed. The stem
        is the delivery's content address, which the record's own editable fields are
        checked against; parsing is the caller's, so a malformed record can be reported
        instead of raising here."""
        return tuple((_leaf(n)[: -len(".json")], self._read_bytes(n) or b"") for n in self._records("decision_exports"))


#: What reading a stored record can raise when the record is not one this version wrote.
_UNREADABLE = (OSError, ValueError, UnicodeDecodeError, KeyError, TypeError, RecursionError, storage.Busy)


def _leaf(name: str) -> str:
    """A backend name's last part: a record's file name, as a page names it."""
    return name.rsplit("/", 1)[-1]


def _why(e: BaseException) -> str:
    """What is wrong with a record, in a line: the type, and the words where there are any. For an
    OSError, its reason alone: the record is named by its file name beside this, and a page
    never shows the server's own path to it (nor, so, repr's doubled backslashes)."""
    text = (e.strerror or "") if isinstance(e, OSError) else str(e)
    said = text.splitlines()[0][:200] if text else ""
    return f"{type(e).__name__}: {said}" if said else type(e).__name__


def _atomic_write(path: Path, data: bytes) -> None:
    """Write via a temporary file in the same directory, then replace.

    A half-written object would be a file whose name is a promise about its contents that
    the contents do not keep -- and `get` would raise on it forever afterwards. Replace is
    atomic on the same filesystem, so a reader sees the old bytes or the new ones.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp-")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        storage._held_back(str(path), lambda: os.replace(tmp, path))
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
