"""Decide, the run's fourth step: what should happen with a run. Its page, its choices, and the decision record a
press makes.

A decision is onetrace's own decision record, `onetrace-decision/0.1`, made by onetrace's
`onetrace.decision_record.decide`: a signed statement about the closed run, here that it is accepted, with a reason
naming what was chosen and the run it was compared with. It is signed with the key this console's Settings card
shows (`signing_key`), checked before it is kept, and kept in the console's store beside the run, at
`decisions/<run key>/<n>.json`, never in the run's received folder: the run's own record is unchanged. When the run is
fetched (`ingest.bundle`) its decisions go with it as `decisions/<n>.json`, after any the delivery itself carried, so
onetrace-verify reads them as it reads any decision, `--deciders` and `--require-accepted` included. Every record is
read back through onetrace-verify's own reader (`records`), with this console's key as the one that may decide; a
record changed after it was signed reads as not sound. A later decision is appended; nothing is edited.

The choices: flag for follow-up (its own form, a console record kept apart, not a decision record), close out, mark as
benchmark (a decision, then the benchmark mark the run page's own press makes; not offered for a run whose step was
refused, or for a run that is never a reference), ask for a reading first (the run's page, where its AI reading is),
and re-run up to this step, drawn as planned and doing nothing.

The key: an unencrypted Ed25519 key, PEM, in the store's folder as `decision-key.pem`; otherwise, on the demo's own
build, the demo key (public, so its signature shows the decision is unchanged, not who made it). A console with
neither refuses to decide, and says why. A static export reads its pages with the key the source store's console
trusts, carried as its kind, label and id only (`carry_trust`).

Who may decide: the role that may mark a pipeline's noise fields (`roles`), on a local console; each decision is an
audit entry. A public console draws the page read-only and takes no press.
"""

from __future__ import annotations

import io
import os
import re
import tarfile
import tempfile
from dataclasses import dataclass
from pathlib import Path

from onetrace_console.words import escape

POST_PATH = "/decide"
PAGE = "decide"
#: Where a store keeps its decisions, one folder per run (`Store.OWNED_FOLDERS`), and the key it may sign with.
FOLDER = "decisions"
KEY_FILE = "decision-key.pem"
#: The folder in the store where a decision is made or read (`_scratch`): nothing in it is a record.
MAKING = f".{FOLDER}-making"
ACCEPTED = "accepted"

TITLE = "Decide · {run}"
STEP = "Step 4 of 4"
HEAD = "What should happen with {run}?"
RULE = "Your decision is a signed record of its own, appended next to the run."
AGAINST = "It names the baseline it was made against: {run}."
NO_BASELINE = "This run's pages name no run to compare it with, so a decision names no baseline."
PUBLIC = "This is a public demo: its decisions are read here, and made on a local console."

#: The choices, by the value each press posts or the part each draws.
FLAG, CLOSE_OUT, BENCHMARK, READING, RERUN = "flag", "close-out", "benchmark", "reading", "rerun"
PRESSES = (CLOSE_OUT, BENCHMARK)
CHOICES = {
    FLAG: "Flag for follow-up",
    CLOSE_OUT: "Close out",
    BENCHMARK: "Mark as benchmark",
    READING: "Ask for a reading first",
    RERUN: "Re-run up to this step",
}
CLOSE_OUT_STOPPED = "Close out: stopped by policy"
LINES = {
    FLAG: "Track it on its own form, prefilled with the finding from the record.",
    CLOSE_OUT: "Accept the run as recorded, note the finding and move on.",
    BENCHMARK: "Makes this run the pipeline's benchmark; its reference is made from it.",
    READING: "Opens the run's page, where its AI reading is: labelled, kept apart from the record.",
    RERUN: "A new run is a new observation, not a replay.",
}
CLOSE_OUT_STOPPED_LINE = "The run stopped at {step} by its own rule. Note the finding and move on."
NOT_OFFERED = "Not offered here"
#: A choice only the admin role presses, drawn for someone who can't (a local account is a viewer): no press offered.
ADMIN_ONLY = "Needs the admin role"
NOT_ADMIN = (
    "Closing out and marking a benchmark need the admin role, which your account doesn't hold. You can flag this run "
    "for follow-up, and read its decisions below."
)
BENCHMARK_NOT_OFFERED = "Not offered for a run whose step was refused."
PLANNED = "Planned"
#: The flag's form (Flag for follow-up), relative to a run's page.
FLAG_PAGE = "follow-up"

#: The key line under the choices, as the Settings card names the key.
KEY_DEMO = (
    "Signing key: demo key. It is public, so the signature shows the decision is unchanged, not who made it. "
    "A later decision is appended; nothing is edited."
)
KEY_OWN = "Signing key: this console's own key, {key_id}. A later decision is appended; nothing is edited."
KEY_NONE = "Signing key: none. This console has no signing key on its Settings card, so it makes no decision."

#: Why a press is refused.
NOT_DECIDED = "Not decided: {why}."
NO_KEY = "this console has no signing key on its Settings card, so it cannot sign a decision and makes none"
NO_CHOICE = "no such choice"
NOT_A_BENCHMARK = "a step of this run was refused, so it is no benchmark"
RACED = "another decision on this run was kept at the same moment; nothing of this one was kept, so decide again"

#: What a decision's reason says, by the choice it was made by; the run it was compared with follows.
REASONS = {
    CLOSE_OUT: "Closed out.",
    BENCHMARK: "Marked as this pipeline's benchmark.",
}
REASON_STOPPED = "Closed out: stopped by policy at {step}."
REASON_AGAINST = " Made against {run}."
DECIDED = "Decided: {what}. Kept as {path}, signed with {key}."
DECIDED_WHAT = {CLOSE_OUT: "closed out", BENCHMARK: "marked as benchmark"}
EARLIER = "This run's decisions"
NOT_SOUND = "does not read sound"

#: The Settings card.
CARD_TITLE = "Signing key"
CARD_DEMO = "Signs your decisions. The demo key is public, so it does not show who decided."
CARD_OWN = "Signs your decisions with this console's own key."
CARD_NONE = (
    "No key: this console makes no decision. To sign with your own, put an unencrypted Ed25519 key, PEM, in the "
    "store's folder as decision-key.pem (onetrace keygen makes one)."
)
CARD_BAD = "decision-key.pem is in the store's folder but is not an unencrypted Ed25519 key, so it signs nothing."
CHIP = {"demo": "Demo key", "own": "Your key", "none": "No key"}


class Refused(ValueError):
    """A decision not made, said in the page's words; nothing is kept."""


@dataclass(frozen=True)
class SigningKey:
    """The key the Settings card shows: `kind` "demo" or "own", its label, and its key id as onetrace-verify gives it."""

    kind: str
    label: str
    key_id: str


@dataclass(frozen=True)
class Decision:
    """One decision record of a run, read back and checked."""

    n: int
    path: str
    verdict: str
    subject: str
    reason: str
    choice: str
    decided_by: str
    decided_at: str
    key_id: str
    by_console_key: bool
    kept_by_console: bool
    rows: tuple
    sound: bool
    raw: bytes


# ------------------------------------------------------------------------------------------------------------ the key


def _whole(store):
    """The store itself, where `store` is a team's view of it."""
    return getattr(store, "_store", store)


def _root(store) -> Path:
    return Path(_whole(store).root)


def _own_key(store):
    """The store's own key, loaded, or None (no file, or not an unencrypted Ed25519 key)."""
    try:
        data = (_root(store) / KEY_FILE).read_bytes()
    except OSError:
        return None
    try:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

        key = serialization.load_pem_private_key(data, password=None)
    except (ValueError, TypeError, ImportError):
        return None
    return key if isinstance(key, Ed25519PrivateKey) else None


def _key_id(private) -> str:
    from cryptography.hazmat.primitives import serialization
    from onetrace_verify.signatures import key_id_of

    return key_id_of(private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw))


#: The attribute a store is given where which key may decide was settled from another store (`carry_trust`).
_CARRIED = "_carried_decision_key"


def carry_trust(store, key: SigningKey | None) -> None:
    """Have `store` take `key` (None: no key) as the one key that may decide, in place of its own key file and the demo
    build's check. The static export renders a scratch copy of a store this way, with the key the console serving the
    source store trusts, so each exported page reads a decision as that console does. Only the key's kind, label and
    id are carried, never a private key: a store given its key so signs nothing (`_pem`)."""
    setattr(_whole(store), _CARRIED, (key,))


def _carried(store) -> tuple[SigningKey | None] | None:
    return getattr(_whole(store), _CARRIED, None)


def signing_key(store) -> SigningKey | None:
    """The key this console's Settings card shows, to sign a decision with; None where it shows none. A store given
    its key from another (`carry_trust`) shows that one."""
    from onetrace_console.frame import is_demo_build

    carried = _carried(store)
    if carried is not None:
        return carried[0]
    own = _own_key(store)
    if own is not None:
        return SigningKey("own", CHIP["own"], _key_id(own))
    if is_demo_build(_whole(store)):
        from onetrace_console.demo_store.keys import TRUSTED_SEED, key_id

        return SigningKey("demo", CHIP["demo"], key_id(TRUSTED_SEED))
    return None


def _pem(store) -> bytes:
    from cryptography.hazmat.primitives import serialization

    #: A store given its key from another (`carry_trust`) holds no private key to sign with, and takes none from the
    #: demo's seed either.
    if _carried(store) is not None:
        raise Refused(NO_KEY)
    own = _own_key(store)
    if own is None:
        from onetrace_console.demo_store.keys import TRUSTED_SEED, _private

        own = _private(TRUSTED_SEED)
    return own.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )


# --------------------------------------------------------------------------------------------------- the records


def _folder(store, run) -> Path | None:
    return store.kept_path(FOLDER, run.key)


def _kept(store, run) -> list[tuple[int, bytes]]:
    """The records this console keeps for `run`, by number, as stored."""
    where = _folder(store, run)
    if where is None or not where.is_dir():
        return []
    out = []
    for p in where.iterdir():
        m = re.fullmatch(r"([1-9][0-9]*)\.json", p.name)
        if m and p.is_file() and not p.is_symlink():
            out.append((int(m.group(1)), p.read_bytes()))
    return sorted(out)


def _delivered(store, run) -> list[tuple[int, bytes]]:
    """The records the delivery itself carried, in its `decisions/`, by number."""
    out = []
    for path, key in run.listing:
        m = re.fullmatch(r"decisions/([1-9][0-9]*)\.json", path)
        if m:
            out.append((int(m.group(1)), store.get(key)))
    return sorted(out)


def bundle_files(store, run) -> list[tuple[str, bytes]]:
    """What a fetch or export of `run` adds to the delivery: this console's records, as `decisions/<n>.json`."""
    taken = {n for n, _ in _delivered(store, run)}
    return [(f"{FOLDER}/{n}.json", data) for n, data in _kept(store, run) if n not in taken]


def _manifest(store, run) -> dict:
    from onetrace_console.bounded_json import load_json_bounded

    for path, key in run.listing:
        if path == "MANIFEST.json":
            got = load_json_bounded(store.get(key).decode("utf-8"), "the run's manifest")
            return got if isinstance(got, dict) else {}
    return {}


def _choice_of(reason: str) -> str:
    if reason.startswith("Closed out"):
        return CLOSE_OUT
    if reason.startswith(REASONS[BENCHMARK]):
        return BENCHMARK
    return ""


def _crypto() -> bool:
    try:
        import cryptography  # noqa: F401
    except ImportError:
        return False
    return True


def _member(rec: dict, name: str) -> dict:
    got = rec.get(name)
    return got if isinstance(got, dict) else {}


def _read(store, run) -> tuple[list[Decision], list]:
    from onetrace_verify.decision_records import VERDICTS, decision_rows

    from onetrace_console.bounded_json import load_json_bounded

    delivered, kept = _delivered(store, run), _kept(store, run)
    taken = {n for n, _ in delivered}
    every = sorted([(n, d, False) for n, d in delivered] + [(n, d, True) for n, d in kept if n not in taken])
    if not every:
        return [], []
    key = signing_key(store)
    deciders = {key.key_id: (key.label, frozenset(VERDICTS))} if key is not None else {}
    with tempfile.TemporaryDirectory(prefix="read-", dir=_scratch(store)) as tmp:
        d = Path(tmp) / FOLDER
        d.mkdir()
        for n, data, _mine in every:
            (d / f"{n}.json").write_bytes(data)
        rows, in_force = decision_rows(tmp, _manifest(store, run), _crypto(), deciders)
    out = []
    for n, data, mine in every:
        path = f"{FOLDER}/{n}.json"
        own_rows = tuple(r for r in rows if r["check"].startswith(f"{path}: "))
        try:
            rec = load_json_bounded(data.decode("utf-8"), path)
        except (ValueError, UnicodeDecodeError, RecursionError):
            rec = {}
        rec = rec if isinstance(rec, dict) else {}
        text = _member(rec, "reason").get("text", "")
        text = text if isinstance(text, str) else ""
        sig, subject = _member(rec, "signature"), _member(rec, "subject")
        #: Sound: every row onetrace-verify gives it PASS, its signature valid even where this console's key is not
        #: the one that signed it (signed, not trusted).
        sound = bool(own_rows) and all(
            r["outcome"] == "PASS" or (r["check"].endswith(": signature") and r["outcome"] == "SIGNED-UNTRUSTED")
            for r in own_rows
        )
        out.append(
            Decision(
                n=n,
                path=path,
                verdict=str(rec.get("verdict", "")),
                subject="the run" if subject.get("kind") == "run" else f"step {subject.get('receipt', '')}",
                reason=text,
                choice=_choice_of(text) if mine else "",
                decided_by=str(rec.get("decided_by", "")),
                decided_at=str(rec.get("decided_at", "")),
                key_id=str(sig.get("key_id", "")),
                by_console_key=key is not None and sig.get("key_id") == key.key_id,
                kept_by_console=mine,
                rows=own_rows,
                sound=sound,
                raw=data,
            )
        )
    return out, in_force or []


def records(store, run) -> list[Decision]:
    """Every decision record of `run`, the delivery's and this console's, in their order, each read back and checked by
    onetrace-verify's own reader with this console's key as the one that may decide; [] where there is none."""
    return _read(store, run)[0]


def in_force(store, run) -> list[dict]:
    """onetrace-verify's decision in force for each subject of `run`'s decisions, read as `records` reads them."""
    return _read(store, run)[1]


def last(store, run) -> Decision | None:
    """The latest decision record of `run`, or None."""
    got = records(store, run)
    return got[-1] if got else None


# ----------------------------------------------------------------------------------------------- making one


def run_stopped(run) -> dict | None:
    """The step the run stopped at by its own rule (`overview.declined`), or None."""
    from onetrace_console import overview

    return overview.declined(run)


def baseline(run, store) -> str:
    """The run a decision is made against: the other side of the comparison the run's pages name, or ""."""
    from onetrace_console import what_changed

    comparison = what_changed.named(run, store)
    if comparison is None:
        return ""
    other_key = comparison.run_a if comparison.run_b == run.key else comparison.run_b
    other = store.get_run(other_key)
    return other.run_id if other is not None else other_key[:12]


def _benchmark_refused(run) -> str:
    from onetrace_console.rerun_label import never_reference

    if run_stopped(run) is not None:
        return NOT_A_BENCHMARK
    return never_reference(run) or ""


def plan(run, store, form: dict) -> str:
    """Why a press is refused, or "": checked before anything is made or kept."""
    choice = form.get("choice", "")
    if choice not in PRESSES:
        return NO_CHOICE
    if choice == BENCHMARK and (why := _benchmark_refused(run)):
        return why
    #: A decision is made in a copy of the run unpacked to files (`prepare`): on Windows, a path Windows can't hold
    #: is refused before anything is unpacked, naming it.
    from onetrace_console.checks import unholdable_here

    if why := unholdable_here(run):
        return f"{why}, so this run can't be laid out on this host to make a decision on it"
    if signing_key(store) is None:
        return NO_KEY
    return ""


def reason(run, store, choice: str) -> str:
    """The decision's reason: what was chosen, and the run it was compared with."""
    stopped = run_stopped(run)
    said = REASON_STOPPED.format(step=stopped["stage"]) if choice == CLOSE_OUT and stopped else REASONS[choice]
    against = baseline(run, store)
    return said + (REASON_AGAINST.format(run=against) if against else "")


def _scratch(store) -> Path:
    """A folder in the store's own folder for a decision being made or read, so nothing leaves the store's disk."""
    where = _root(store) / MAKING
    where.mkdir(parents=True, exist_ok=True)
    return where


@dataclass(frozen=True)
class Prepared:
    """A decision made and signed, checked by onetrace's writer, not yet kept: its number and its bytes."""

    n: int
    data: bytes


def prepare(store, run, choice: str, *, decided_by: str) -> Prepared:
    """Make and sign the decision for `choice` on `run` with the Settings card's key, by onetrace's own writer, in a
    copy of the run and the decisions it has: nothing is kept yet. Refused, saying why, where it can't be made."""
    from onetrace.decision_record import DecisionNotConfirmed, DecisionRefused
    from onetrace.decision_record import decide as make

    from onetrace_console.ingest import bundle

    why = plan(run, store, {"choice": choice})
    if why:
        raise Refused(why)
    with tempfile.TemporaryDirectory(prefix="make-", dir=_scratch(store)) as tmp:
        folder = Path(tmp) / "run"
        folder.mkdir()
        with tarfile.open(fileobj=io.BytesIO(bundle(run, store)), mode="r") as tar:
            tar.extractall(folder, filter="data")
        key = Path(tmp) / "key.pem"
        from onetrace_console.private_files import TooOpen, open_private

        try:
            fd = open_private(key)
        except TooOpen as e:
            raise Refused(str(e)) from None
        with os.fdopen(fd, "wb") as f:
            f.write(_pem(store))
        try:
            made = make(
                folder, ACCEPTED, key=key, decided_by=decided_by[:200] or "unnamed", reason=reason(run, store, choice)
            )
        except (DecisionRefused, DecisionNotConfirmed) as e:
            raise Refused(str(e).split("\n", 1)[0]) from None
        finally:
            key.unlink()
        return Prepared(int(made.name[: -len(".json")]), made.read_bytes())


def keep(store, run, prepared: Prepared) -> Decision:
    """Keep a prepared decision beside the run as its next record, never over one, then read it back; Refused where
    another was kept first, or where it does not read back sound (then it is taken back)."""
    where = _folder(store, run)
    if where is None:
        raise Refused(NO_CHOICE)
    where.mkdir(parents=True, exist_ok=True)
    target = where / f"{prepared.n}.json"
    #: Written whole beside it first, then linked to its name: a reader never sees part of a record, and a name already
    #: taken is never written over.
    fd, tmp = tempfile.mkstemp(prefix=".writing-", dir=where)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(prepared.data)
            f.flush()
            os.fsync(f.fileno())
        try:
            os.link(tmp, target)
        except FileExistsError:
            raise Refused(RACED) from None
    finally:
        os.unlink(tmp)
    got = next((d for d in records(store, run) if d.n == prepared.n), None)
    if got is None or not got.sound or got.raw != prepared.data:
        target.unlink()
        raise Refused(f"{FOLDER}/{prepared.n}.json {NOT_SOUND}")
    return got


def decide(store, run, choice: str, *, decided_by: str) -> Decision:
    """Make, sign, keep and read back one decision on `run` (`prepare`, then `keep`)."""
    return keep(store, run, prepare(store, run, choice, decided_by=decided_by))


# ---------------------------------------------------------------------------------------------------- the page


def _press(run, choice: str, title: str, line: str) -> str:
    from onetrace_console.frame import CSRF_SLOT

    return (
        f'<form method="post" action="{POST_PATH}" data-decide="{escape(choice)}">{CSRF_SLOT}'
        f'<input type="hidden" name="run" value="{escape(run.key, quote=True)}">'
        f'<input type="hidden" name="choice" value="{escape(choice)}">'
        f'<button class="btn-secondary decide-choice" type="submit" data-busy="Working…"><b>{escape(title)}</b>'
        f"<span>{escape(line)}</span></button></form>"
    )


def _link(href: str, title: str, line: str) -> str:
    return (
        f'<a class="decide-choice" href="{escape(href, quote=True)}"><b>{escape(title)}</b>'
        f"<span>{escape(line)}</span></a>"
    )


def _off(title: str, tag: str, line: str) -> str:
    return (
        f'<div class="decide-choice"><b>{escape(title)} <span class="decide-tag">{escape(tag)}</span></b>'
        f"<span>{escape(line)}</span></div>"
    )


def _choices(run, store, *, may_decide: bool = True) -> str:
    """The choices; where this person can't decide (`may_decide`), Close out and Benchmark drawn as the admin's, with
    no press, and a line saying so."""
    if not may_decide:
        return _viewers_choices(run)
    stopped = run_stopped(run)
    close_title = CLOSE_OUT_STOPPED if stopped else CHOICES[CLOSE_OUT]
    close_line = CLOSE_OUT_STOPPED_LINE.format(step=stopped["stage"]) if stopped else LINES[CLOSE_OUT]
    bench = (
        f'<li data-decide-choice="{BENCHMARK}" data-state="not-offered">'
        f"{_off(CHOICES[BENCHMARK], NOT_OFFERED, LINES[BENCHMARK] + ' ' + BENCHMARK_NOT_OFFERED)}</li>"
        if _benchmark_refused(run)
        else f'<li data-decide-choice="{BENCHMARK}">{_press(run, BENCHMARK, CHOICES[BENCHMARK], LINES[BENCHMARK])}</li>'
    )
    return (
        '<ul class="plain decide-choices" data-section="decide-choices">'
        f'<li data-decide-choice="{FLAG}">{_link(FLAG_PAGE, CHOICES[FLAG], LINES[FLAG])}</li>'
        f'<li data-decide-choice="{CLOSE_OUT}">{_press(run, CLOSE_OUT, close_title, close_line)}</li>'
        f"{bench}"
        f'<li data-decide-choice="{READING}">{_link("compared.html", CHOICES[READING], LINES[READING])}</li>'
        f'<li data-decide-choice="{RERUN}" data-state="planned">{_off(CHOICES[RERUN], PLANNED, LINES[RERUN])}</li>'
        "</ul>"
    )


def _viewers_choices(run) -> str:
    stopped = run_stopped(run)
    close_title = CLOSE_OUT_STOPPED if stopped else CHOICES[CLOSE_OUT]
    close_line = CLOSE_OUT_STOPPED_LINE.format(step=stopped["stage"]) if stopped else LINES[CLOSE_OUT]
    return (
        f'<p class="sub" data-section="decide-not-admin">{escape(NOT_ADMIN)}</p>'
        '<ul class="plain decide-choices" data-section="decide-choices">'
        f'<li data-decide-choice="{FLAG}">{_link(FLAG_PAGE, CHOICES[FLAG], LINES[FLAG])}</li>'
        f'<li data-decide-choice="{CLOSE_OUT}" data-state="admin-only">{_off(close_title, ADMIN_ONLY, close_line)}</li>'
        f'<li data-decide-choice="{BENCHMARK}" data-state="admin-only">'
        f"{_off(CHOICES[BENCHMARK], ADMIN_ONLY, LINES[BENCHMARK])}</li>"
        f'<li data-decide-choice="{READING}">{_link("compared.html", CHOICES[READING], LINES[READING])}</li>'
        f'<li data-decide-choice="{RERUN}" data-state="planned">{_off(CHOICES[RERUN], PLANNED, LINES[RERUN])}</li>'
        "</ul>"
    )


def key_line(store) -> str:
    """The Decide page's key line: which key signs, as the Settings card names it."""
    key = signing_key(store)
    if key is None:
        return KEY_NONE
    return KEY_DEMO if key.kind == "demo" else KEY_OWN.format(key_id=key.key_id)


def _earlier(got: list[Decision]) -> str:
    if not got:
        return ""
    items = "".join(
        f'<li data-decision="{d.n}" data-sound="{"yes" if d.sound else "no"}"><code>{escape(d.path)}</code> '
        f"{escape(d.verdict)} · {escape(d.reason)} · {escape(d.decided_by)} · {escape(d.decided_at)}"
        f"{'' if d.sound else ' · ' + escape(NOT_SOUND)}</li>"
        for d in got
    )
    return f'<section data-section="decide-records"><h2>{escape(EARLIER)}</h2><ol class="plain">{items}</ol></section>'


def _said(store, refused: str, made: Decision | None) -> str:
    if refused:
        return (
            f'<p class="said" data-section="decide-said" data-state="refused">'
            f"{escape(NOT_DECIDED.format(why=refused))}</p>"
        )
    if made is None:
        return ""
    key = signing_key(store)
    said = DECIDED.format(
        what=DECIDED_WHAT.get(made.choice, made.verdict),
        path=made.path,
        key=f"{key.label} ({made.key_id})" if key is not None else made.key_id,
    )
    return f'<p class="said" data-section="decide-said" data-state="decided">{escape(said)}</p>'


def body(run, store, *, public: bool, refused: str = "", made: Decision | None = None, may_decide: bool = True) -> str:
    """The Decide page: its step, question, rule and baseline, the choices, the key line, what a press did or why it
    was refused, and the run's decisions so far. `may_decide`: whether this person's role presses a decision (the
    console's role table, as the press asks it); where not, the choices only an admin presses are drawn as such."""
    name = run.run_id
    against = baseline(run, store)
    rule = escape(RULE) + " " + (escape(AGAINST.format(run=against)) if against else escape(NO_BASELINE))
    choices = (
        f'<p class="sub" data-section="decide-public">{escape(PUBLIC)}</p>'
        if public
        else _choices(run, store, may_decide=may_decide)
    )
    return (
        f'<div class="cp" data-view="decide"><section class="decide-card" data-section="decide">'
        f'<p class="decide-step">{escape(STEP)}</p>'
        f"<h1>{escape(HEAD.format(run=name))}</h1>"
        f'<p class="sub" data-section="decide-rule">{rule}</p>'
        f"{_said(store, refused, made)}{choices}"
        f'<p class="decide-key" data-section="decide-key">{escape(key_line(store))}</p></section>'
        f"{_earlier(records(store, run))}"
        f'<p><a href="compared.html">Back to {escape(name)}</a></p></div>'
    )


def render(
    run, store, *, public: bool, refused: str = "", made: Decision | None = None, may_decide: bool = True
) -> str:
    from onetrace_console.render import _document

    return _document(
        TITLE.format(run=run.run_id),
        body(run, store, public=public, refused=refused, made=made, may_decide=may_decide),
    )


def settings_card(store) -> str:
    """The Settings page's Signing key card: which key signs this console's decisions, and its key id."""
    from onetrace_console import chips

    key = signing_key(store)
    kind = "none" if key is None else key.kind
    if key is None:
        line = CARD_BAD if (_root(store) / KEY_FILE).exists() else CARD_NONE
    else:
        line = CARD_DEMO if key.kind == "demo" else CARD_OWN
    ident = f"<p><code data-key-id>{escape(key.key_id)}</code></p>" if key is not None else ""
    return (
        f'<li class="setting-card" data-setting="signing-key" data-state="{kind}">'
        f'<div class="card-top"><h2>{escape(CARD_TITLE)}</h2>{chips.label(CHIP[kind], attrs=" data-setting-state")}'
        f"</div><p>{escape(line)}</p>{ident}</li>"
    )


#: The page as one card, as the mockup draws its dialog: the step over the question, each choice a row with its title
#: over its line, the choices not offered faint, and the key line at its foot.
CSS = """
.cp[data-view=decide]>section.decide-card{max-width:560px;margin:16px 0;padding:20px;border:1px solid var(--line);
  border-radius:var(--r-card);background:var(--surface);color:var(--ink)}
.cp section.decide-card p.decide-step{margin:0 0 4px;font-size:var(--fs-small);font-weight:600;letter-spacing:.06em;
  text-transform:uppercase;color:var(--ink-muted)}
.cp section.decide-card h1{margin:0 0 6px}
.cp section.decide-card p.sub{margin:0 0 12px;font-size:var(--fs-small);color:var(--ink-muted)}
.cp ul.decide-choices{display:grid;gap:10px;margin:12px 0}
.cp ul.decide-choices>li{margin:0}
.cp ul.decide-choices form{margin:0}
.cp .decide-choice{display:flex;flex-direction:column;align-items:flex-start;gap:2px;width:100%;box-sizing:border-box;
  padding:12px 14px;border-radius:var(--r-ctl);text-align:left;font:inherit;text-decoration:none}
.cp a.decide-choice,.cp div.decide-choice{border:1px solid var(--line);background:var(--surface);color:var(--ink)}
.cp a.decide-choice{cursor:pointer}
.cp a.decide-choice:hover{border-color:var(--line-strong)}
.cp .decide-choice>span{font-size:var(--fs-small);color:var(--ink-muted)}
.cp li[data-state] .decide-choice,.cp li[data-state] .decide-choice>span{color:var(--ink-faint)}
.cp .decide-tag{margin-left:4px;padding:1px 8px;border-radius:999px;background:var(--neu-bg);color:var(--neu-ink);
  font-size:var(--fs-small);font-weight:500}
.cp section.decide-card p.decide-key{margin:12px 0 0;font-size:var(--fs-small);color:var(--ink-muted)}
.cp section[data-section=decide-records] li{overflow-wrap:anywhere}
"""
