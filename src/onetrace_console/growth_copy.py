"""A governed workflow's copy of its growth record, and its anchor (console 1.2, growth approvals; contract 0.1.3).

`govern()` writes a workflow's growth record; the console holds a checked copy of it and computes the anchor from
that copy, never from `govern()`'s word.

- **Registration.** An admin registers a workflow with its replay inputs, as `python -m oneloop replay-inputs`
  derives them from the workflow's policy (root privilege, budgets per rule, catalogue, grown type). The console never
  derives them, nor a ceiling, itself. Registering issues the workflow's first token, shown once and kept only as its
  sha256; it is audited. Registering new inputs for a workflow already registered is allowed only where the whole copy
  still replays under them, since budgets apply to the whole chain; refused otherwise. Audited either way.
- **The anchor**: the number of events the copy holds, the last one's id, and `chain`, the pinned checker's digest of
  the last event without its `record` block (what the next event carries as `record.chain`); None with no events.
- **Taking events** (`take`), all or nothing: an event at a position the copy holds must be identical to it (a retried
  send) and is skipped; the copy's first event is the workflow's genesis, and a different one is refused
  (`different_genesis`); every other event must follow the copy's tip and the whole chain must replay under the
  registered inputs with the pinned checker (`refused_from_copy`, naming the event and the checker's code); after
  them the copy's anchor must equal the one sent (`anchor_mismatch`). A refusal keeps nothing and is audited.
  Steps 3 and 4 (an answer to a request; a propose that is one) are judged by `growth_requests`, before the checker.
- **Requests** (`growth_requests`): a request's record (its decision, its close, whether a final state was reported)
  is kept beside the copy, under the same lock; its state is derived from the copy and that record.

Where it lives: `<store root>/growth/<workflow>/`: `inputs.json`, `token.sha256`, and the events, one file each,
`events/<n>.json`, counted by `HEAD`, which is written last, so a crash between writes leaves the copy as it was;
each request's record in `requests/<request id>.json`.
The pinned checker is the `approvals` extra's oneloop-verify; without it, nothing here runs (`GrowthUnavailable`).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
from contextlib import ExitStack, contextmanager
from pathlib import Path

from onetrace_console.store import _atomic_write

FOLDER = "growth"
#: A workflow's id: what the API's path carries.
WORKFLOW_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
#: The replay inputs' keys, as `python -m oneloop replay-inputs` writes them.
INPUT_KEYS = ("budgets", "catalogue", "format", "grown_type", "root_privilege")
INPUTS_FORMAT = "0.2.0"
LOCK_WAIT_SECONDS = 10.0
#: A call's limits (contract 0.1.3): more is `too_large`, and nothing of it is read further.
MOST_EVENTS = 100
MOST_BYTES = 2 * 1024 * 1024
#: Each error's status, as contract 0.1.3 gives them.
STATUS = {
    "bad_request": 400,
    "unauthorized": 401,
    "unknown_workflow": 404,
    "refused_from_copy": 409,
    "anchor_mismatch": 409,
    "different_genesis": 409,
    "too_large": 413,
    #: The copy can't be written now (the shared database out of reach, or the workflow's lock not had in time):
    #: nothing kept.
    "store_unavailable": 503,
}


#: What every growth endpoint and `admin growth add` say where the `approvals` extra isn't installed.
NOT_INSTALLED = "approvals not installed: install the console's approvals extra (requirements-approvals.lock)"


class GrowthUnavailable(RuntimeError):
    """The pinned checker is not installed: the `approvals` extra."""


class GrowthError(ValueError):
    """A registration or a call refused, with the API's error and the reason."""

    def __init__(self, error: str, reason: str = "", **fields) -> None:
        super().__init__(reason or error)
        self.error, self.reason, self.fields = error, reason, fields

    @property
    def status(self) -> int:
        """The HTTP status the contract gives this error; 400 for one it doesn't name (a registration's)."""
        return STATUS.get(self.error, 400)

    def body(self) -> dict:
        """The response body: the error, and what the contract adds to it (the event, or the copy's anchor)."""
        out: dict = {"error": self.error}
        if self.error == "refused_from_copy":
            out.update({"event_id": self.fields.get("event_id", ""), "reason": self.reason})
        elif self.error == "anchor_mismatch":
            out["anchor"] = self.fields.get("anchor")
        elif self.error == "store_unavailable":
            out["reason"] = self.reason
        return out


def _checker():
    try:
        import oneloop_verify
    except ImportError:
        raise GrowthUnavailable(NOT_INSTALLED) from None
    return oneloop_verify


def _inputs_of(raw) -> dict:
    """The replay inputs, checked for shape: exactly `INPUT_KEYS`, the format the pinned checker reads, the grown type
    in the catalogue."""
    if not isinstance(raw, dict) or sorted(raw) != sorted(INPUT_KEYS):
        raise GrowthError("bad_inputs", f"the inputs must hold exactly {', '.join(INPUT_KEYS)}")
    if raw["format"] != INPUTS_FORMAT:
        raise GrowthError("bad_inputs", f"the inputs' format is {raw['format']!r}; this console reads {INPUTS_FORMAT}")
    if not isinstance(raw["catalogue"], dict) or raw["grown_type"] not in raw["catalogue"]:
        raise GrowthError("bad_inputs", "the grown type is not in the catalogue")
    return raw


def _replay(events: list[dict], inputs: dict) -> dict:
    """The pinned checker's verdict on `events` under `inputs`: {"outcome": "ok"} or the refusal, its code and
    event."""
    check = _checker()
    spec = {"root_privilege": inputs["root_privilege"], "budgets": inputs["budgets"], "events": events}
    return check.replay_fixture(spec, inputs["catalogue"])


def _without_record(event: dict) -> dict:
    return {k: v for k, v in event.items() if k != "record"}


class Workflow:
    """One governed workflow's copy, under `<store_root>/growth/<workflow>/`."""

    def __init__(self, store_root: Path, workflow: str, audit) -> None:
        if not WORKFLOW_ID.fullmatch(workflow):
            raise GrowthError("unknown_workflow", f"{workflow!r} is not a workflow id")
        self.id = workflow
        self.root = Path(store_root) / FOLDER / workflow
        self.audit = audit

    @contextmanager
    def _lock(self):
        """The workflow's file lock, between processes, waited for at most `LOCK_WAIT_SECONDS`. Not had in time:
        `store_unavailable`, naming this workflow's lock, with nothing done (an audit failure inside is its own)."""
        from onetrace_console.audit import AuditUnavailable, _file_lock

        with ExitStack() as held:
            try:
                held.enter_context(_file_lock(self.root.parent / f".{self.id}.lock", LOCK_WAIT_SECONDS))
            except AuditUnavailable:
                raise GrowthError(
                    "store_unavailable",
                    f"another writer held workflow {self.id!r}'s lock for over {LOCK_WAIT_SECONDS:g} seconds; "
                    "nothing was kept",
                ) from None
            yield

    # ------------------------------------------------------------------ reading

    @property
    def registered(self) -> bool:
        return (self.root / "inputs.json").is_file()

    def inputs(self) -> dict:
        from onetrace_console.bounded_json import load_json_bounded

        if not self.registered:
            raise GrowthError("unknown_workflow", f"no workflow {self.id!r} is registered")
        return load_json_bounded((self.root / "inputs.json").read_text("utf-8"), f"{self.id}'s replay inputs")

    def _count(self) -> int:
        try:
            return int((self.root / "HEAD").read_text("ascii").strip() or 0)
        except FileNotFoundError:
            return 0

    def events(self) -> list[dict]:
        """The copy's events, in order: those `HEAD` counts."""
        from onetrace_console.bounded_json import load_json_bounded

        return [
            load_json_bounded((self.root / "events" / f"{n}.json").read_text("utf-8"), f"{self.id}'s event {n}")
            for n in range(1, self._count() + 1)
        ]

    def anchor(self) -> dict | None:
        return _anchor_of(self.events())

    #: Each request's record, named by its id as lower-case hex: an id may hold capitals and ":", which a file system
    #: that ignores case, or Windows' (where ":" names a stream), would read as another file. 1.2 named them by the id
    #: itself under `requests/`: read where no record of the new name stands for it.
    RECORDS = "requests-by-id"
    LEGACY_RECORDS = "requests"

    def _record_path(self, request_id: str) -> Path:
        from onetrace_console.growth_requests import REQUEST_ID

        if not isinstance(request_id, str) or not REQUEST_ID.fullmatch(request_id):
            raise GrowthError("bad_request", "that is not a request id")
        return self.root / self.RECORDS / f"{request_id.encode('utf-8').hex()}.json"

    def _legacy_path(self, request_id: str) -> Path:
        return self.root / self.LEGACY_RECORDS / f"{request_id}.json"

    def record(self, request_id: str) -> dict | None:
        from onetrace_console.bounded_json import load_json_bounded

        path = self._record_path(request_id)
        for where in (path, self._legacy_path(request_id)):
            try:
                text = where.read_text("utf-8")
            except (FileNotFoundError, OSError):
                continue
            return load_json_bounded(text, f"{self.id}'s request {request_id}")
        return None

    def records(self) -> dict[str, dict]:
        from onetrace_console.growth_requests import REQUEST_ID

        ids: list[str] = []
        for p in sorted((self.root / self.RECORDS).glob("*.json")):
            try:
                ids.append(bytes.fromhex(p.stem).decode("utf-8"))
            except ValueError:
                continue
        seen = set(ids)
        legacy = self.root / self.LEGACY_RECORDS
        ids += [p.stem for p in sorted(legacy.glob("*.json")) if p.stem not in seen] if legacy.is_dir() else []
        return {i: rec for i in ids if REQUEST_ID.fullmatch(i) and (rec := self.record(i)) is not None}

    def _write_record(self, request_id: str, record: dict) -> None:
        path = self._record_path(request_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        _atomic_write(path, json.dumps(record, sort_keys=True).encode("utf-8"))

    def request_status(self, request_id: str, *, actor: str) -> dict:
        """`GET .../requests/<id>`: its status; the first time a final state is returned it is marked reported."""
        from onetrace_console.growth_requests import FINAL, status

        with self._lock():
            events, record = self.events(), self.record(request_id)
            out = status(request_id, events, record)
            if out["state"] in FINAL and not out["reported"]:
                self._write_record(request_id, {**(record or {}), "reported": True})
            return out

    def decide(
        self,
        request_id: str,
        *,
        ratifier: str,
        yes: bool,
        shown: dict,
        actor: str,
        note: str = "",
        audit_extra=None,
        presented: dict | None = None,
    ) -> dict:
        """A person's answer to a waiting request: their ratifier string, yes or no, and the digests of what they were
        shown (`shown`: `record_digest`, `evidence_digest`; on screen B also `packet_digest` and `html_digest`), and
        `presented`, growth API 0.2's record of what screen B sent (none from the command line). Refused where it isn't
        waiting. Audited, with
        `audit_extra` (how it was given: the command line's user and host) in the same entry."""

        with self._lock():
            return _decided(
                self,
                request_id,
                ratifier,
                yes,
                shown,
                actor,
                note,
                self.events(),
                self.records(),
                audit_extra,
                presented,
            )

    def _approvers_path(self) -> Path:
        return self.root / "approvers.json"

    def approvers(self) -> list[str]:
        """The people holding the growth-approver role for this workflow, by their whole ratifier strings."""
        from onetrace_console.bounded_json import load_json_bounded

        try:
            got = load_json_bounded(self._approvers_path().read_text("utf-8"), f"{self.id}'s approvers")
        except FileNotFoundError:
            return []
        return sorted(got) if isinstance(got, list) else []

    def set_approver(self, principal: str, *, holds: bool, actor: str, detail: dict) -> bool:
        """Give (`holds`) or take the role; True where that changed anything. Audited either way."""

        if not self.registered:
            raise GrowthError("unknown_workflow", f"no workflow {self.id!r} is registered")
        with self._lock():
            now = set(self.approvers())
            after = now | {principal} if holds else now - {principal}
            self.audit.record(
                actor,
                "growth.approver_added" if holds else "growth.approver_removed",
                self.id,
                {"person": principal, "changed": after != now, **detail},
            )
            if after != now:
                _atomic_write(self._approvers_path(), json.dumps(sorted(after)).encode("utf-8"))
            return after != now

    def close(self, request_id: str, *, why: str, actor: str) -> dict:
        """`POST .../requests/<id>/close`: waiting becomes withdrawn, yes becomes not_written; any other state is
        answered as it is and nothing changes (audited as a no-op)."""

        with self._lock():
            return _closed(self, request_id, why, actor, self.events(), self.record(request_id))

    # ------------------------------------------------------------------ tokens

    def token_matches(self, token: str) -> bool:
        """Whether `token` is this workflow's, compared by its sha256 in constant time."""
        try:
            held = (self.root / "token.sha256").read_text("ascii").strip()
        except FileNotFoundError:
            return False
        return hmac.compare_digest(held, hashlib.sha256(token.encode("utf-8")).hexdigest())

    def authorize(self, token: str | None, *, actor: str) -> None:
        """Let a call through only with this workflow's token; otherwise `unauthorized` (401), audited without the
        value: the audit row names the workflow, never what was sent."""
        if not self.registered:
            raise GrowthError("unknown_workflow", f"no workflow {self.id!r} is registered")
        if token and self.token_matches(token):
            return
        self.audit.record(actor, "growth.unauthorized", self.id, {"token": "missing" if not token else "wrong"})
        raise GrowthError("unauthorized", "the token is missing, wrong, or for another workflow")

    # ------------------------------------------------------------------ registration

    def register(self, raw_inputs, *, actor: str) -> str | None:
        """Register the workflow with its replay inputs; the first token where it is new, shown once (None on a
        re-registration, whose token is unchanged). A re-registration is refused unless the whole copy replays under
        the new inputs. Audited either way."""

        inputs = _inputs_of(raw_inputs)
        _checker()
        with self._lock():
            if self.registered:
                held = self.events()
                _refuse_while_waiting(self, held, self.records(), actor)
                detail = _reregister_refusal(held, inputs)
                if detail is not None:
                    self.audit.record(actor, "growth.inputs_refused", self.id, detail)
                    raise _inputs_refused(held, detail)
                self.audit.record(actor, "growth.inputs_registered", self.id, {"events": len(held)})
                _atomic_write(self.root / "inputs.json", json.dumps(inputs, sort_keys=True).encode("utf-8"))
                return None
            token = secrets.token_urlsafe(32)
            self.audit.record(actor, "growth.registered", self.id, {})
            (self.root / "events").mkdir(parents=True, exist_ok=True)
            #: The token first: `registered` reads inputs.json, so a write cut between the two leaves no registration
            #: (registering again issues a token), never a registration without one.
            _atomic_write(self.root / "token.sha256", hashlib.sha256(token.encode("utf-8")).hexdigest().encode("ascii"))
            _atomic_write(self.root / "inputs.json", json.dumps(inputs, sort_keys=True).encode("utf-8"))
            return token

    # ------------------------------------------------------------------ taking events

    def take(self, sent_anchor: dict, sent: list[dict], *, actor: str, size: int = 0) -> dict:
        """Take `sent`, the last `len(sent)` events of `govern()`'s record, whose reading after them is
        `sent_anchor`: all or nothing, under the workflow's lock, so two writers at one position are taken one after
        the other and the second is judged against the first's events. `size`: the body's bytes. The copy's anchor
        after them; `GrowthError` with the API's error otherwise, audited, and nothing kept."""

        _sized(sent, size)
        inputs = self.inputs()
        with self._lock():
            try:
                return self._take(sent_anchor, sent, inputs)
            except GrowthError as refused:
                _audit_refusal(self.audit, actor, self.id, refused)
                raise

    def _take(self, sent_anchor: dict, sent: list[dict], inputs: dict) -> dict:
        held = self.events()
        new, after = _decide(held, sent_anchor, sent, inputs, self.records())
        for n, event in enumerate(new, start=len(held) + 1):
            _atomic_write(self.root / "events" / f"{n}.json", json.dumps(event, sort_keys=True).encode("utf-8"))
        if new:
            _atomic_write(self.root / "HEAD", str(len(held) + len(new)).encode("ascii"))
        return after


# ---------------------------------------------------------------------- what both stores judge alike


def _anchor_of(events: list[dict]) -> dict | None:
    if not events:
        return None
    last = events[-1]
    return {"events": len(events), "last_event_id": last["event_id"], "chain": _checker().digest(_without_record(last))}


def _sized(sent, size: int) -> None:
    if size > MOST_BYTES or (isinstance(sent, list) and len(sent) > MOST_EVENTS):
        raise GrowthError("too_large", f"at most {MOST_EVENTS} events and {MOST_BYTES} bytes in one call")


def _decide(held: list[dict], sent_anchor, sent, inputs: dict, records: dict | None = None) -> tuple[list[dict], dict]:
    """The events of `sent` the copy `held` doesn't hold yet, and the copy's anchor after them: the contract's checks,
    in order, on the copy as it stands; `GrowthError` on the first that fails. Nothing is written here."""
    if not isinstance(sent_anchor, dict) or not isinstance(sent, list) or not sent:
        raise GrowthError("bad_request", "the body holds an anchor and at least one event")
    count = sent_anchor.get("events")
    if not isinstance(count, int) or count < len(sent):
        raise GrowthError("bad_request", "the anchor's count is less than the events sent")
    first = count - len(sent) + 1
    if first > len(held) + 1:
        raise GrowthError(
            "refused_from_copy",
            f"the events start at {first}, after the copy's {len(held)}: some were never sent",
            event_id=str(sent[0].get("event_id", "")),
        )
    new: list[dict] = []
    for at, event in enumerate(sent, start=first):
        if at <= len(held):
            if event != held[at - 1]:
                if at == 1:
                    raise GrowthError("different_genesis", "the first event differs from the genesis held")
                raise GrowthError(
                    "refused_from_copy",
                    f"event {at} differs from the one the copy holds",
                    event_id=str(event.get("event_id", "")),
                )
            continue
        new.append(event)
    chain = held + new
    if new:
        from onetrace_console.growth_requests import check_answers

        def refuse(event, reason):
            raise GrowthError("refused_from_copy", reason, event_id=str(event.get("event_id", "")))

        check_answers(held, new, records or {}, refuse)
        verdict = _replay(chain, inputs)
        if verdict.get("outcome") != "ok":
            raise GrowthError(
                "refused_from_copy",
                f"the pinned checker refused it: {verdict.get('code', '')}",
                event_id=str(verdict.get("event_id", "")),
                code=str(verdict.get("code", "")),
            )
    after = _anchor_of(chain)
    if after != sent_anchor:
        raise GrowthError("anchor_mismatch", "the copy's anchor after these events differs", anchor=after)
    return new, after  # type: ignore[return-value]  # `chain` holds at least the events sent


def _refuse_while_waiting(copy, held: list, records: dict, actor: str) -> None:
    """New replay inputs are refused while any request waits: its answer would be judged under other budgets."""
    from onetrace_console.growth_requests import requests_in, state_of

    waiting = sorted(r for r in requests_in(held) if state_of(r, held, records.get(r)) == "waiting")
    if waiting:
        copy.audit.record(actor, "growth.inputs_refused", copy.id, {"waiting": waiting})
        raise GrowthError(
            "bad_request",
            f"requests are waiting ({', '.join(waiting)}): new inputs are refused until each is decided or closed",
        )


def _decided(
    copy, request_id, ratifier, yes, shown, actor, note, events, records, audit_extra=None, presented=None
) -> dict:
    import datetime

    from onetrace_console.growth_requests import state_of
    from onetrace_console.pseudonyms import _SHAPE

    state = state_of(request_id, events, records.get(request_id))
    if state != "waiting":
        raise GrowthError("bad_request", f"request {request_id!r} is {state}, not waiting: nothing is decided")
    if not isinstance(ratifier, str) or not _SHAPE.fullmatch(ratifier):
        raise GrowthError("bad_request", "the ratifier is not a person's principal:console:<console id>:<pseudonym>")
    order = 1 + sum(1 for r in records.values() if (r or {}).get("decision"))
    decision = {
        "order": order,
        "yes": bool(yes),
        "ratifier": ratifier,
        "at": datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"),
        "record_digest": str(shown.get("record_digest", "")),
        "evidence_digest": str(shown.get("evidence_digest", "")),
        #: Screen B's: the packet the page was drawn from, and the exact HTML sent where it is kept.
        **{k: str(shown[k]) for k in ("packet_digest", "html_digest") if shown.get(k)},
        **({"presented": dict(presented)} if presented else {}),
    }
    copy.audit.record(
        actor,
        "growth.request_approved" if yes else "growth.request_declined",
        copy.id,
        {
            "request": request_id,
            "order": order,
            "ratifier": ratifier,
            "record_digest": decision["record_digest"],
            **({"note": note} if note and not yes else {}),
            **(audit_extra or {}),
        },
    )
    copy._write_record(request_id, {**(records.get(request_id) or {}), "decision": decision})
    return decision


def _closed(copy, request_id, why, actor, events, record) -> dict:
    import datetime

    from onetrace_console.growth_requests import MOST_WHY, state_of

    if not isinstance(why, str) or not why.strip() or len(why) > MOST_WHY:
        raise GrowthError("bad_request", f"why is text of 1 to {MOST_WHY} characters")
    state = state_of(request_id, events, record)
    if state not in ("waiting", "yes"):
        copy.audit.record(actor, "growth.request_close_unchanged", copy.id, {"request": request_id, "state": state})
        return {"state": state}
    closed = {"why": why, "at": datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"), "after": state}
    copy._write_record(request_id, {**(record or {}), "closed": closed})
    after = "not_written" if state == "yes" else "withdrawn"
    copy.audit.record(actor, "growth.request_closed", copy.id, {"request": request_id, "state": after, "why": why})
    return {"state": after}


def _audit_refusal(audit, actor: str, workflow: str, refused: GrowthError) -> None:
    if refused.error in ("refused_from_copy", "anchor_mismatch", "different_genesis"):
        audit.record(
            actor, "growth.refused", workflow, {"error": refused.error, "reason": refused.reason, **refused.fields}
        )


def _reregister_refusal(held: list[dict], inputs: dict) -> dict | None:
    """Why new inputs can't be taken for a copy `held`: the checker's code and event where the whole copy doesn't
    replay under them; None where it does."""
    verdict = _replay(held, inputs) if held else {"outcome": "ok"}
    if verdict.get("outcome") == "ok":
        return None
    return {"code": verdict.get("code", ""), "event_id": verdict.get("event_id", "")}


def _inputs_refused(held: list[dict], detail: dict) -> GrowthError:
    return GrowthError(
        "inputs_refused",
        f"the copy's {len(held)} events don't replay under these inputs ({detail['code']} at {detail['event_id']}); "
        "a policy the record can't satisfy is a new workflow",
        **detail,
    )


# ---------------------------------------------------------------------- the copy in PostgreSQL

#: The copy where the console's store is shared by more than one instance: each call is one transaction that locks the
#: workflow's row (`SELECT ... FOR UPDATE`) before it reads the copy, so two writers on any machines are taken one after
#: the other, and the second is judged against the first's events.
SCHEMA = (
    "CREATE TABLE IF NOT EXISTS growth_workflows (workflow text PRIMARY KEY, inputs text NOT NULL, "
    "token_sha256 text NOT NULL, events bigint NOT NULL DEFAULT 0)",
    "CREATE TABLE IF NOT EXISTS growth_events (workflow text NOT NULL REFERENCES growth_workflows, n bigint NOT NULL, "
    "event text NOT NULL, PRIMARY KEY (workflow, n))",
    #: The people holding the growth-approver role per workflow, by their whole ratifier strings.
    "CREATE TABLE IF NOT EXISTS growth_approvers (workflow text NOT NULL REFERENCES growth_workflows, "
    "principal text NOT NULL, PRIMARY KEY (workflow, principal))",
    #: Each request's record (`growth_requests`): its decision, its close, whether a final state was reported.
    "CREATE TABLE IF NOT EXISTS growth_requests (workflow text NOT NULL REFERENCES growth_workflows, "
    "request_id text NOT NULL, record text NOT NULL, PRIMARY KEY (workflow, request_id))",
)


class _InTransaction:
    """A request's record written inside the transaction that holds the workflow's row lock."""

    def __init__(self, copy, conn) -> None:
        self.id, self.audit, self._conn = copy.id, copy.audit, conn

    def _write_record(self, request_id: str, record: dict) -> None:
        self._conn.execute(
            "INSERT INTO growth_requests (workflow, request_id, record) VALUES (%s, %s, %s) "
            "ON CONFLICT (workflow, request_id) DO UPDATE SET record = EXCLUDED.record",
            (self.id, request_id, json.dumps(record, sort_keys=True)),
        )


class PgWorkflow:
    """One governed workflow's copy in PostgreSQL (`conninfo`), with the file store's checks (`_decide`)."""

    def __init__(self, conninfo: str, workflow: str, audit) -> None:
        if not WORKFLOW_ID.fullmatch(workflow):
            raise GrowthError("unknown_workflow", f"{workflow!r} is not a workflow id")
        self.id, self.conninfo, self.audit = workflow, conninfo, audit

    def _connect(self):
        from onetrace_console import pg_auth

        #: Through the console's one sign-in (`pg_auth`), as the replicas' table, the state its instances share in the
        #: same database: with Entra ID, the identity's token as the password.
        conn = pg_auth.connect("replicas", self.conninfo)
        with conn.transaction():
            for statement in SCHEMA:
                conn.execute(statement)
        return conn

    def _row(self, conn, *, lock: bool = False):
        sql = "SELECT inputs, token_sha256, events FROM growth_workflows WHERE workflow = %s"
        return conn.execute(sql + (" FOR UPDATE" if lock else ""), (self.id,)).fetchone()

    def _held(self, conn) -> list[dict]:
        from onetrace_console.bounded_json import load_json_bounded

        rows = conn.execute("SELECT n, event FROM growth_events WHERE workflow = %s ORDER BY n", (self.id,)).fetchall()
        return [load_json_bounded(text, f"{self.id}'s event {n}") for n, text in rows]

    @property
    def registered(self) -> bool:
        with self._connect() as conn:
            return self._row(conn) is not None

    def inputs(self) -> dict:
        from onetrace_console.bounded_json import load_json_bounded

        with self._connect() as conn:
            row = self._row(conn)
        if row is None:
            raise GrowthError("unknown_workflow", f"no workflow {self.id!r} is registered")
        return load_json_bounded(row[0], f"{self.id}'s replay inputs")

    def events(self) -> list[dict]:
        with self._connect() as conn:
            return self._held(conn)

    def anchor(self) -> dict | None:
        return _anchor_of(self.events())

    def _records(self, conn) -> dict[str, dict]:
        from onetrace_console.bounded_json import load_json_bounded

        rows = conn.execute("SELECT request_id, record FROM growth_requests WHERE workflow = %s", (self.id,)).fetchall()
        return {rid: load_json_bounded(text, f"{self.id}'s request {rid}") for rid, text in rows}

    def records(self) -> dict[str, dict]:
        with self._connect() as conn:
            return self._records(conn)

    def record(self, request_id: str) -> dict | None:
        return self.records().get(request_id)

    def _locked(self, conn):
        row = self._row(conn, lock=True)
        if row is None:
            raise GrowthError("unknown_workflow", f"no workflow {self.id!r} is registered")
        return row

    def request_status(self, request_id: str, *, actor: str) -> dict:
        from onetrace_console.growth_requests import FINAL, REQUEST_ID, status

        if not isinstance(request_id, str) or not REQUEST_ID.fullmatch(request_id):
            raise GrowthError("bad_request", "that is not a request id")
        with self._connect() as conn:
            with conn.transaction():
                self._locked(conn)
                record = self._records(conn).get(request_id)
                out = status(request_id, self._held(conn), record)
                if out["state"] in FINAL and not out["reported"]:
                    _InTransaction(self, conn)._write_record(request_id, {**(record or {}), "reported": True})
                return out

    def decide(
        self,
        request_id: str,
        *,
        ratifier: str,
        yes: bool,
        shown: dict,
        actor: str,
        note: str = "",
        audit_extra=None,
        presented: dict | None = None,
    ) -> dict:
        from onetrace_console.growth_requests import REQUEST_ID

        if not isinstance(request_id, str) or not REQUEST_ID.fullmatch(request_id):
            raise GrowthError("bad_request", "that is not a request id")
        with self._connect() as conn:
            with conn.transaction():
                self._locked(conn)
                return _decided(
                    _InTransaction(self, conn),
                    request_id,
                    ratifier,
                    yes,
                    shown,
                    actor,
                    note,
                    self._held(conn),
                    self._records(conn),
                    audit_extra,
                    presented,
                )

    def approvers(self) -> list[str]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT principal FROM growth_approvers WHERE workflow = %s ORDER BY principal", (self.id,)
            ).fetchall()
        return [r[0] for r in rows]

    def set_approver(self, principal: str, *, holds: bool, actor: str, detail: dict) -> bool:
        with self._connect() as conn:
            with conn.transaction():
                self._locked(conn)
                if holds:
                    cur = conn.execute(
                        "INSERT INTO growth_approvers (workflow, principal) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                        (self.id, principal),
                    )
                else:
                    cur = conn.execute(
                        "DELETE FROM growth_approvers WHERE workflow = %s AND principal = %s", (self.id, principal)
                    )
                changed = cur.rowcount > 0
                self.audit.record(
                    actor,
                    "growth.approver_added" if holds else "growth.approver_removed",
                    self.id,
                    {"person": principal, "changed": changed, **detail},
                )
                return changed

    def close(self, request_id: str, *, why: str, actor: str) -> dict:
        from onetrace_console.growth_requests import REQUEST_ID

        if not isinstance(request_id, str) or not REQUEST_ID.fullmatch(request_id):
            raise GrowthError("bad_request", "that is not a request id")
        with self._connect() as conn:
            with conn.transaction():
                self._locked(conn)
                return _closed(
                    _InTransaction(self, conn),
                    request_id,
                    why,
                    actor,
                    self._held(conn),
                    self._records(conn).get(request_id),
                )

    def token_matches(self, token: str) -> bool:
        with self._connect() as conn:
            row = self._row(conn)
        return row is not None and hmac.compare_digest(row[1], hashlib.sha256(token.encode("utf-8")).hexdigest())

    def authorize(self, token: str | None, *, actor: str) -> None:
        if not self.registered:
            raise GrowthError("unknown_workflow", f"no workflow {self.id!r} is registered")
        if token and self.token_matches(token):
            return
        self.audit.record(actor, "growth.unauthorized", self.id, {"token": "missing" if not token else "wrong"})
        raise GrowthError("unauthorized", "the token is missing, wrong, or for another workflow")

    def register(self, raw_inputs, *, actor: str) -> str | None:
        inputs = _inputs_of(raw_inputs)
        _checker()
        text = json.dumps(inputs, sort_keys=True)
        refused = None
        with self._connect() as conn:
            with conn.transaction():
                row = self._row(conn, lock=True)
                if row is not None:
                    held = self._held(conn)
                    _refuse_while_waiting(_InTransaction(self, conn), held, self._records(conn), actor)
                    detail = _reregister_refusal(held, inputs)
                    if detail is None:
                        self.audit.record(actor, "growth.inputs_registered", self.id, {"events": len(held)})
                        conn.execute("UPDATE growth_workflows SET inputs = %s WHERE workflow = %s", (text, self.id))
                        return None
                    refused = (held, detail)
                else:
                    token = secrets.token_urlsafe(32)
                    self.audit.record(actor, "growth.registered", self.id, {})
                    conn.execute(
                        "INSERT INTO growth_workflows (workflow, inputs, token_sha256) VALUES (%s, %s, %s)",
                        (self.id, text, hashlib.sha256(token.encode("utf-8")).hexdigest()),
                    )
                    return token
        held, detail = refused
        self.audit.record(actor, "growth.inputs_refused", self.id, detail)
        raise _inputs_refused(held, detail)

    def take(self, sent_anchor: dict, sent: list[dict], *, actor: str, size: int = 0) -> dict:
        """As `Workflow.take`, in one transaction under the workflow's row lock."""
        from onetrace_console.bounded_json import load_json_bounded

        _sized(sent, size)
        try:
            with self._connect() as conn:
                with conn.transaction():
                    row = self._row(conn, lock=True)
                    if row is None:
                        raise GrowthError("unknown_workflow", f"no workflow {self.id!r} is registered")
                    held = self._held(conn)
                    new, after = _decide(
                        held, sent_anchor, sent, load_json_bounded(row[0], f"{self.id}'s inputs"), self._records(conn)
                    )
                    for n, event in enumerate(new, start=len(held) + 1):
                        conn.execute(
                            "INSERT INTO growth_events (workflow, n, event) VALUES (%s, %s, %s)",
                            (self.id, n, json.dumps(event, sort_keys=True)),
                        )
                    conn.execute(
                        "UPDATE growth_workflows SET events = %s WHERE workflow = %s", (len(held) + len(new), self.id)
                    )
                    return after
        except GrowthError as refused:
            _audit_refusal(self.audit, actor, self.id, refused)
            raise


def registered_in_database(*, coordination) -> set[str]:
    """The workflows the shared database holds (none where its table isn't made yet). Reads no copy."""
    from onetrace_console import pg_auth

    with pg_auth.connect("replicas", coordination.dsn) as conn:
        made = conn.execute("SELECT to_regclass('growth_workflows') IS NOT NULL").fetchone()
        if not made or not made[0]:
            return set()
        return {r[0] for r in conn.execute("SELECT workflow FROM growth_workflows").fetchall()}


def registered_count(*, store_root, coordination) -> int:
    """How many governed workflows are registered: in the shared database where replicas are on (0 where its table
    isn't made yet), in the store folder otherwise. Reads no copy and needs no checker."""
    if coordination is None:
        root = Path(store_root) / FOLDER
        return sum(1 for d in root.iterdir() if (d / "inputs.json").is_file()) if root.is_dir() else 0
    from onetrace_console import pg_auth

    with pg_auth.connect("replicas", coordination.dsn) as conn:
        made = conn.execute("SELECT to_regclass('growth_workflows') IS NOT NULL").fetchone()
        if not made or not made[0]:
            return 0
        row = conn.execute("SELECT count(*) FROM growth_workflows").fetchone()
        return int(row[0]) if row else 0
