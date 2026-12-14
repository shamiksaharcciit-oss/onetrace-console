"""Flag for follow-up: a person's note that a run needs looking at again, made on the run's own page for it,
`runs/<key>/follow-up`, with a title, a priority of the person's own and the finding, prefilled from the record.

- **What it is not:** a decision about the run. onetrace's decision record (`onetrace-decision/0.1`, kept in the run's
  `decisions/`) has three verdicts, accepted, rejected and reversed, and no member a flag would need. onetrace-verify
  reads every file in a run's `decisions/` as a record: a flag kept there would read as a malformed record, or, written
  as a rejection, change the decision in force. A flag says "look at this again", not "this run is rejected", so it
  is kept apart and changes nothing onetrace-verify reads.
- **Signed:** each entry, when made, with the key the Settings card shows (the decision's key, `decisions`), over
  `message`; each names the entry before it (`prev`). Read back, an entry is checked: an edited or unsigned one reads
  unsound, is drawn so, is not counted open, and a closing that doesn't read sound closes nothing. With no key on the
  card, no flag is made.
- **Where it is kept:** in the console's store, never in the run's record, and it does not travel with the run:
  `follow-ups/<run key>.json`, `{"format", "run", "entries"}`, the entries in the order made. A flag is an entry of
  kind `flag` (`n`, `title`, `priority`, `note`, `against`: the run it was compared with, `by`, `at`, `prev`,
  `signature`); closing one adds an entry of kind `closed` naming it (`closes`). Nothing is edited or taken out.
- **Who flags:** the name the console has for the request (the signed-in person), never a name typed in the form; with
  sign-in off, the console says it has none (`NO_SIGN_IN`).
- **Reading:** `flags` (one run's), `every_flag` (every run the store holds, newest first), `open_flags`,
  `open_count`. A file or an entry that can't be read is skipped, never raised.
"""

from __future__ import annotations

import datetime
import json
import re
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from onetrace_console.words import escape

FOLDER = "follow-ups"
FORMAT = "onetrace-console-follow-up/1"
KIND = "flag"
CLOSED = "closed"
PRIORITIES = ("low", "medium", "high")
LONGEST_TITLE = 200
LONGEST_NOTE = 2000
POST_PATH = "/follow-up"
#: The page's address under a run's folder, as a run's pages link it.
PAGE = "follow-up"

# The page's words.
EYEBROW = "Flag for follow-up"
TITLE = "Flag {run} for follow-up"
TITLE_LABEL = "Title"
PRIORITY_LABEL = "Priority"
PRIORITY_HINT = "your priority, not the verifier's"
NOTE_LABEL = "Finding (from the record)"
AGAINST = "Made against {run}, the run its page is compared with."
BUTTON = "Sign and flag"
KEPT_APART = (
    "Kept by this console, not in the run's record: onetrace-verify doesn't read it, and it changes no decision."
)
#: The key line under the form, as the Settings card names the key (the decision's key).
KEY_DEMO = (
    "Signed when created, with the demo key. It is public, so the signature shows the flag is unchanged, not who "
    "made it. A later note is appended; nothing is edited."
)
KEY_OWN = "Signed when created, with this console's own key, {key_id}. A later note is appended; nothing is edited."
KEY_NONE = "Signing key: none. This console has no signing key on its Settings card, so it makes no flag."
NO_KEY = "this console has no signing key on its Settings card, so it cannot sign a flag and makes none"
SIGNED_WITH = "Signed with {key} ({key_id})"
OTHER_KEY = "another key"
NOT_SOUND = "Does not read sound: {why}"
LIST_HEAD = "This run's follow-ups"
NONE_YET = "This run is not flagged for follow-up."
OPEN = "Open"
CLOSED_WORD = "Closed"
BY = "Flagged by {by}, {at}"
CLOSED_BY = "Closed by {by}, {at}"
CLOSE = "Close"
CLOSE_NOTE = "Note"
FLAGGED = "Flagged for follow-up."
CLOSED_SAID = "Follow-up {n} closed."
NOT_SAVED = "Not saved: {why}."
PUBLIC = "This console draws the run's follow-ups. A run is flagged on a local console."
NO_SIGN_IN = "this console's user (sign-in is off)"
#: The report's line on the comparison the flag is about.
COMPARED_WITH = "Compared with {run}: {headline}"
BACK = "Back to the run"

_lock = threading.Lock()
_KEY = re.compile(r"[0-9a-f]{64}")
_AT = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")


class Refused(ValueError):
    """A flag or a closing that can't be made, and why, in the page's words."""


@dataclass(frozen=True)
class Flag:
    run: str
    n: int
    title: str
    priority: str
    note: str
    against: str | None
    by: str
    at: str
    closed_by: str | None = None
    closed_at: str | None = None
    closed_note: str | None = None
    #: The key that signed it, as the Settings card names it where it is that card's key now ("Demo key", "Your
    #: key"), else "another key"; its key id; whether the entry reads sound, and why not.
    signed_with: str = ""
    key_id: str = ""
    sound: bool = False
    problem: str = ""

    @property
    def open(self) -> bool:
        return self.closed_at is None


def _now() -> str:
    return datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _file(store, key: str) -> Path:
    """Where `key`'s flags are kept: `follow-ups/<key>.json`, a run's own file (a team's view answers for its own runs
    alone); Refused for a key that is not one, or a run this store doesn't hold."""
    if not _KEY.fullmatch(key or ""):
        raise Refused("no such run")
    path = store.kept_path(FOLDER, key, f"{key}.json", kind="run")
    if path is None:
        raise Refused("no such run")
    return Path(path)


def _entries(path: Path, key: str) -> list[dict]:
    """The file's entries as stored; none where it is missing or isn't one of these files."""
    from onetrace_console.bounded_json import load_json_bounded

    try:
        doc = load_json_bounded(path.read_text(encoding="utf-8"), "the follow-ups")
    except (OSError, ValueError, UnicodeDecodeError, RecursionError):
        return []
    if not (isinstance(doc, dict) and doc.get("format") == FORMAT and doc.get("run") == key):
        return []
    got = doc.get("entries")
    return [e for e in got if isinstance(e, dict)] if isinstance(got, list) else []


def _str(v) -> bool:
    return isinstance(v, str)


def message(key: str, entry: dict) -> bytes:
    """What an entry's signature signs: the format's prefix, then the run's key and the entry without `signature`,
    canonical as onetrace's records are, its whole numbers written as decimal strings (the canonical form takes no
    number)."""
    from onetrace_verify.canonicalize import canonicalize

    body = {
        k: (str(v) if isinstance(v, int) and not isinstance(v, bool) else v)
        for k, v in entry.items()
        if k != "signature"
    }
    return (FORMAT + ":").encode("ascii") + canonicalize({"format": FORMAT, "run": key, **body})


def _digest(data: bytes) -> str:
    import hashlib

    return "sha256:" + hashlib.sha256(data).hexdigest()


def _signature_problem(key: str, entry: dict, prev: str) -> tuple[str, bytes | None]:
    """(why `entry` does not read sound, "" where it does; its signed message, None where it has none)."""
    import base64
    import binascii

    from onetrace_verify.signatures import key_id_of

    if entry.get("prev") != prev:
        problem = "it does not follow the entry before it"
    else:
        problem = ""
    try:
        msg = message(key, entry)
    except (ValueError, TypeError):
        return "it can't be read as signed", None
    sig = entry.get("signature")
    if not (isinstance(sig, dict) and sig.get("alg") == "ed25519"):
        return problem or "it is not signed", msg
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

        raw = bytes.fromhex(str(sig.get("public_key")))
        if key_id_of(raw) != sig.get("key_id"):
            return problem or "its key id is not its key's", msg
        Ed25519PublicKey.from_public_bytes(raw).verify(base64.b64decode(str(sig.get("value")), validate=True), msg)
    except (ValueError, TypeError, binascii.Error):
        return problem or "its signature can't be read", msg
    except InvalidSignature:
        return problem or "its signature does not match what it says", msg
    return problem, msg


def _fold(key: str, entries: list[dict], current: str | None = None, label: str = "") -> list[Flag]:
    """The flags the entries make, each checked: signed, its key named, following the entry before it. A closing that
    doesn't read sound closes nothing."""
    flags: dict[int, Flag] = {}
    prev = "-"
    for e in entries:
        problem, msg = _signature_problem(key, e, prev)
        prev = _digest(msg) if msg is not None else "?"
        n = e.get("n")
        if not isinstance(n, int) or isinstance(n, bool) or not (_str(e.get("by")) and _AT.fullmatch(str(e.get("at")))):
            continue
        sig = e.get("signature")
        key_id = str(sig.get("key_id") or "") if isinstance(sig, dict) else ""
        if e.get("kind") == KIND:
            if not (_str(e.get("title")) and e.get("priority") in PRIORITIES and _str(e.get("note"))):
                continue
            against = e.get("against")
            flags[n] = Flag(
                key,
                n,
                e["title"],
                e["priority"],
                e["note"],
                against if _str(against) else None,
                e["by"],
                e["at"],
                signed_with=label if current is not None and key_id == current else OTHER_KEY,
                key_id=key_id,
                sound=not problem,
                problem=problem,
            )
        elif e.get("kind") == CLOSED and not problem:
            closes = e.get("closes")
            target = flags.get(closes) if isinstance(closes, int) else None
            if target is not None and target.open:
                flags[target.n] = Flag(
                    **{
                        **target.__dict__,
                        "closed_by": e["by"],
                        "closed_at": e["at"],
                        "closed_note": e.get("note") if _str(e.get("note")) else "",
                    }
                )
    return list(flags.values())


def _current(store) -> tuple[str | None, str]:
    """(the Settings card's key id, its name), or (None, "") where it shows none."""
    from onetrace_console import decisions

    try:
        k = decisions.signing_key(store)
    except Exception:  # noqa: BLE001 - a key that can't be read is none
        k = None
    return (k.key_id, k.label) if k is not None else (None, "")


def _sign(store, key: str, entry: dict) -> dict:
    """`entry` with its signature by the Settings card's key; Refused where the card shows none."""
    import base64

    from cryptography.hazmat.primitives import serialization

    from onetrace_console import decisions

    card = decisions.signing_key(store)
    if card is None:
        raise Refused(NO_KEY)
    private = serialization.load_pem_private_key(decisions._pem(store), password=None)
    public = private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    value = private.sign(message(key, entry))  # type: ignore[call-arg, union-attr]
    return {
        **entry,
        "signature": {
            "alg": "ed25519",
            "public_key": public.hex(),
            "key_id": card.key_id,
            "value": base64.b64encode(value).decode("ascii"),
        },
    }


def _last_digest(key: str, entries: list[dict]) -> str:
    if not entries:
        return "-"
    try:
        return _digest(message(key, entries[-1]))
    except (ValueError, TypeError):
        return "?"


def flags(store, key: str) -> list[Flag]:
    """One run's flags, in the order made, each with its closing where it has one."""
    try:
        path = _file(store, key)
    except Refused:
        return []
    if not path.is_file():
        return []
    current, label = _current(store)
    return _fold(key, _entries(path, key), current, label)


def every_flag(store) -> list[Flag]:
    """The flags of every run `store` holds (a team's view: its own runs only), newest first."""
    out: list[Flag] = []
    for run in store.runs():
        out += flags(store, run.key)
    return sorted(out, key=lambda f: (f.at, f.run, f.n), reverse=True)


def open_flags(store) -> list[Flag]:
    """The open flags that read sound, newest first."""
    return [f for f in every_flag(store) if f.open and f.sound]


def open_count(store) -> int:
    """How many sound flags are open across the runs `store` holds: the Follow-ups count."""
    return len(open_flags(store))


def _write(store, key: str, entries: list[dict]) -> None:
    from onetrace_console.store import _atomic_write

    doc = {"format": FORMAT, "run": key, "entries": entries}
    _atomic_write(
        _file(store, key), (json.dumps(doc, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")
    )


def _problem(title: str, priority: str, note: str) -> str | None:
    if not title.strip():
        return "a flag needs a title"
    if len(title) > LONGEST_TITLE:
        return f"a title is at most {LONGEST_TITLE} characters"
    if "\n" in title or "\r" in title:
        return "a title is one line"
    if priority not in PRIORITIES:
        return "the priority is Low, Medium or High"
    if len(note) > LONGEST_NOTE:
        return f"the finding is at most {LONGEST_NOTE:,} characters"
    return None


def against_of(run, store):
    """The run `run`'s page is compared with (`what_changed.named`), or None."""
    from onetrace_console import what_changed

    try:
        c = what_changed.named(run, store)
    except Exception:  # noqa: BLE001 - a page with no comparison names none
        return None
    if c is None:
        return None
    other = c.run_a if c.run_a != run.key else c.run_b
    return store.get_run(other)


def add(store, run, form: dict, *, by: str) -> Flag:
    """Flag `run` for follow-up from the form's title, priority and note; Refused, nothing written, where it can't be."""
    title = (form.get("title") or "").strip()
    priority = (form.get("priority") or "").strip().lower()
    note = (form.get("note") or "").replace("\r\n", "\n").strip()
    why = _problem(title, priority, note)
    if why:
        raise Refused(why)
    other = against_of(run, store)
    with _lock:
        entries = _entries(_file(store, run.key), run.key)
        n = len(entries) + 1
        entry = {
            "n": n,
            "kind": KIND,
            "title": title,
            "priority": priority,
            "note": note,
            "against": other.key if other is not None else None,
            "by": by,
            "at": _now(),
            "prev": _last_digest(run.key, entries),
        }
        entries.append(_sign(store, run.key, entry))
        _write(store, run.key, entries)
    return next(f for f in flags(store, run.key) if f.n == n)


def close(store, run, n: int, note: str, *, by: str) -> Flag:
    """Close `run`'s flag `n`, adding an entry that names it; Refused where it is not one, or is closed already."""
    note = (note or "").replace("\r\n", "\n").strip()
    if len(note) > LONGEST_NOTE:
        raise Refused(f"a note is at most {LONGEST_NOTE:,} characters")
    with _lock:
        entries = _entries(_file(store, run.key), run.key)
        target = next((f for f in _fold(run.key, entries) if f.n == n and f.sound), None)
        if target is None:
            raise Refused(f"this run has no follow-up {n}")
        if not target.open:
            raise Refused(f"follow-up {n} is closed already")
        entry = {
            "n": len(entries) + 1,
            "kind": CLOSED,
            "closes": n,
            "note": note,
            "by": by,
            "at": _now(),
            "prev": _last_digest(run.key, entries),
        }
        entries.append(_sign(store, run.key, entry))
        _write(store, run.key, entries)
    return next(f for f in flags(store, run.key) if f.n == n)


#: The title the form opens with, read from the record's values: the pipeline's name (its label where the console
#: gives it none), what the step that first differs did (its name's first word, as a past tense), this run's value
#: there with its unit, and the value in that unit of what the run read before it, named by the file it was kept in.
HEADLINE = "{pipeline} {did} {value} {unit} for {article} {read} {what}"
#: Where the record gives no such pair of values: the first differing field, as the finding card says it.
FIELD_HEADLINE = "{pipeline} at {step}: {path} {b} in this run, {a} in the baseline"
#: A step's first word whose past tense is not that word with "ed" (or "d") put after it.
_IRREGULAR = {
    "buy": "bought",
    "choose": "chose",
    "find": "found",
    "get": "got",
    "give": "gave",
    "make": "made",
    "pay": "paid",
    "put": "put",
    "read": "read",
    "run": "ran",
    "sell": "sold",
    "send": "sent",
    "set": "set",
    "take": "took",
    "write": "wrote",
}
_NUMBER = r"[0-9][0-9,]*(?:\.[0-9]+)?"


def _did(step: str) -> str | None:
    """What a step named verb first (`propose_payment`) did: its first word as a past tense ("proposed"); None where
    the name is one word or its first word is not plain letters."""
    words = re.split(r"[_\-. ]+", step)
    if len(words) < 2 or not re.fullmatch(r"[a-z]{2,}", words[0]):
        return None
    w = words[0]
    if w in _IRREGULAR:
        return _IRREGULAR[w]
    if w.endswith("e"):
        return w + "d"
    if w.endswith("y") and w[-2] not in "aeiou":
        return w[:-1] + "ied"
    return w + "ed"


def _article(number: str) -> str:
    """The article before a number: "an" where it is said with a vowel first (8, 11, 18, 80, 8,000), "a" otherwise."""
    lead = re.split(r"[,.]", number, maxsplit=1)[0]
    return "an" if lead.startswith("8") or lead in ("11", "18") else "a"


def _read_in(run, store, before: str, unit: str) -> tuple[str, str] | None:
    """(the value, the name of the file it was kept in) for the first top-level field whose value is a number in
    `unit` ("40.00 EUR"), in the JSON outputs this run's steps kept before the step `before`, in the chain's order."""
    from onetrace_console import compare_view
    from onetrace_console.stage_pages import _stage_name, _steps

    pattern = re.compile(rf"{_NUMBER} {re.escape(unit)}", re.I)
    for s in _steps(run, store):
        if _stage_name(s["receipt"]) == before:
            return None
        for out in compare_view._outputs(s["receipt"]):
            name = str(out.get("name") or "")
            stem = name[: -len(".json")] if name.endswith(".json") else ""
            if not re.fullmatch(r"[a-z]+(?:[_-][a-z]+)*", stem):
                continue
            got = compare_view._json(compare_view._kept(store, run.key, out.get("digest")))
            for value in got.values() if isinstance(got, dict) else ():
                if isinstance(value, str) and pattern.fullmatch(value):
                    return value, re.sub(r"[_-]", " ", stem)
    return None


def _pipeline_name(run, store) -> str:
    """The pipeline as its pages name it: the demo builder's name where they draw one (`pipeline_pages.name`),
    first letter raised; its label otherwise."""
    from onetrace_console import pipeline_pages
    from onetrace_console.overview import pipelines

    for p in pipelines(store):
        if any(r.key == run.key for r in p.runs):
            n = pipeline_pages.name(p)
            return n[:1].upper() + n[1:] if n else p.label
    return run.run_id


def finding_headline(run, store, comparison) -> str:
    """The finding's headline, from the record's values: `HEADLINE` where the first differing field's name ends in a
    unit (`pay_eur`), this run's value there is a number, and what the run read before that step holds a number in
    the same unit; `FIELD_HEADLINE` where only the field is known; "" where no field is (`finding_card.first_field`)."""
    from onetrace_console.finding_card import first_field

    if comparison is None or comparison.run_b != run.key:
        return ""
    try:
        got = first_field(comparison, store)
    except Exception:  # noqa: BLE001 - a comparison that can't be read names no field
        got = None
    if got is None:
        return ""
    step, path, a, b = got
    pipeline = _pipeline_name(run, store)
    unit = re.split(r"[_\-]", path.rsplit(".", 1)[-1])[-1]
    did = _did(step)
    if did and re.fullmatch(_NUMBER, b) and re.fullmatch(r"[A-Za-z]{3}", unit) and unit.lower() != path.lower():
        read = _read_in(run, store, step, unit)
        if read is not None:
            value, what = read
            amount, spelled = value.rsplit(" ", 1)
            return HEADLINE.format(
                pipeline=pipeline, did=did, value=b, unit=spelled, article=_article(amount), read=value, what=what
            )
    return FIELD_HEADLINE.format(pipeline=pipeline, step=step, path=path, a=a, b=b)


def prefill(run, store) -> tuple[str, str, Any]:
    """(title, finding, the run compared with) the form opens with: what the run's page says of it. Where the
    pipeline's noise fields move the first difference, the finding says where it is with them set aside, in the
    comparison's own words. The title is the finding's headline, read from the record's values
    (`finding_headline`); where it has none, the run's name with the step the noise line names, or with the
    comparison's headline, or alone."""
    from onetrace_console import noise, records, what_changed
    from onetrace_console.compare_view import NOISE_POINTS_TO
    from onetrace_console.render import short_headline

    other = against_of(run, store)
    c = what_changed.named(run, store) if other is not None else None
    headline = (short_headline(c, store) if c is not None else "").replace("`", "")
    try:
        moved = noise.moved(c, store) if c is not None else None
    except Exception:  # noqa: BLE001 - a comparison that can't be read moves nothing
        moved = None
    lines = []
    if other is not None and headline:
        lines.append(COMPARED_WITH.format(run=other.run_id, headline=headline))
    matters = moved[2] if moved is not None else None
    if matters:
        lines.append(f"{NOISE_POINTS_TO} {matters}.")
    lines.append(records.LABEL[records.state(run, store)] + ".")
    #: A title is one line: a recorded value's line breaks and runs of spaces are read as one space.
    title = " ".join(finding_headline(run, store, c).split())
    if not title and matters:
        title = f"{run.run_id}: {NOISE_POINTS_TO[0].lower()}{NOISE_POINTS_TO[1:]} {matters}"
    elif not title:
        title = f"{run.run_id}: {headline}" if headline else run.run_id
    if len(title) > LONGEST_TITLE:
        title = title[: LONGEST_TITLE - 1] + "…"
    return title, "\n".join(lines), other


def parse_n(raw: str) -> int:
    if not re.fullmatch(r"[1-9][0-9]{0,5}", raw or ""):
        raise Refused("no such follow-up")
    return int(raw)


# ------------------------------------------------------------------------------------------------- the page


def key_line(store) -> str:
    """The form's key line: which key signs a flag, as the Settings card names it."""
    from onetrace_console import decisions

    key = decisions.signing_key(store)
    if key is None:
        return KEY_NONE
    return KEY_DEMO if key.kind == "demo" else KEY_OWN.format(key_id=key.key_id)


def _lines(text: str) -> str:
    """`text` escaped line by line, its line breaks kept (`escape` shows a break as a control character)."""
    return "\n".join(escape(line) for line in text.split("\n"))


def _priority_word(p: str) -> str:
    return p.capitalize()


def _flag_row(f: Flag, store, public: bool) -> str:
    from onetrace_console.chips import label
    from onetrace_console.frame import CSRF_SLOT

    #: Open, Closed and the priority are no verdict of the record: plain labels, never a chip.
    state = (
        label(OPEN, attrs=' data-follow-up-state="open"')
        if f.open
        else label(CLOSED_WORD, attrs=' data-follow-up-state="closed"')
    )
    priority = label(_priority_word(f.priority), attrs=f' data-priority="{escape(f.priority)}"')
    other = store.get_run(f.against) if f.against else None
    against = f'<p class="sub">{escape(AGAINST.format(run=other.run_id))}</p>' if other is not None else ""
    note = f'<p class="note-text">{_lines(f.note)}</p>' if f.note else ""
    closed = ""
    if not f.open:
        closed = f'<p class="sub">{escape(CLOSED_BY.format(by=f.closed_by, at=f.closed_at))}</p>'
        if f.closed_note:
            closed += f'<p class="note-text">{_lines(f.closed_note)}</p>'
    form = ""
    if f.open and f.sound and not public:
        form = (
            f'<form method="post" action="{POST_PATH}" data-follow-up-form="close">{CSRF_SLOT}'
            f'<input type="hidden" name="run" value="{escape(f.run)}"><input type="hidden" name="action" value="close">'
            f'<input type="hidden" name="n" value="{f.n}">'
            f'<label class="field">{escape(CLOSE_NOTE)} <input type="text" name="note" value="" autocomplete="off"></label>'
            f'<button class="btn-secondary" type="submit" data-busy="Working…">{escape(CLOSE)}</button></form>'
        )
    if f.sound:
        signed = (
            f'<p class="sub" data-signed="yes">{escape(SIGNED_WITH.format(key=f.signed_with, key_id=f.key_id))}</p>'
        )
    else:
        signed = f'<p class="sub" data-signed="no" role="alert">{escape(NOT_SOUND.format(why=f.problem))}</p>'
    return (
        f'<li data-follow-up="{f.n}"><p class="fu-title"><b>{escape(f.title)}</b> {state} '
        f"{priority}</p>"
        f'{note}<p class="sub">{escape(BY.format(by=f.by, at=f.at))}</p>{signed}{against}{closed}{form}</li>'
    )


def body(run, store, *, public: bool, said: str = "", refused: str = "", form: dict | None = None) -> str:
    from onetrace_console import page_head
    from onetrace_console.frame import CSRF_SLOT

    mine = flags(store, run.key)
    told = f'<p class="said" role="status" data-follow-up="said">{escape(said)}</p>' if said else ""
    if refused:
        told = f'<p class="said" role="alert" data-follow-up="refused">{escape(NOT_SAVED.format(why=refused))}</p>'
    listed = (
        '<ol class="fu-list">' + "".join(_flag_row(f, store, public) for f in mine) + "</ol>"
        if mine
        else f'<p data-follow-up="none">{escape(NONE_YET)}</p>'
    )
    if public:
        make = f'<p data-follow-up="public">{escape(PUBLIC)}</p>'
    else:
        title, note, other = prefill(run, store)
        if form:
            title, note = form.get("title", title), form.get("note", note)
        chosen = (form or {}).get("priority") or "medium"
        choices = "".join(
            f'<label class="fu-choice"><input type="radio" name="priority" value="{p}"'
            f"{' checked' if p == chosen else ''}> {escape(_priority_word(p))}</label>"
            for p in PRIORITIES
        )
        against = f'<p class="sub">{escape(AGAINST.format(run=other.run_id))}</p>' if other is not None else ""
        make = (
            f'<section class="fu-card fu-make" data-section="follow-up-form">'
            f'<form method="post" action="{POST_PATH}" data-follow-up-form="flag">{CSRF_SLOT}'
            f'<input type="hidden" name="run" value="{escape(run.key)}"><input type="hidden" name="action" value="flag">'
            f'<label class="field">{escape(TITLE_LABEL)} <input type="text" name="title" value="{escape(title)}" '
            f'maxlength="{LONGEST_TITLE}" required autocomplete="off"></label>'
            f'<fieldset class="fu-priority"><legend>{escape(PRIORITY_LABEL)} '
            f'<span class="hint">· {escape(PRIORITY_HINT)}</span></legend>{choices}</fieldset>'
            f'<label class="field">{escape(NOTE_LABEL)} <textarea name="note" rows="3" maxlength="{LONGEST_NOTE}">'
            f"{_lines(note)}</textarea></label>{against}"
            f'<p class="note" data-follow-up="key">{escape(key_line(store))}</p>'
            f'<p class="note" data-follow-up="kept-apart">{escape(KEPT_APART)}</p>'
            f'<div class="fu-foot"><a href="case.html">{escape(BACK)}</a>'
            f'<button class="btn-primary" type="submit" data-busy="Working…">{escape(BUTTON)}</button></div>'
            "</form></section>"
        )
    name = escape(run.run_id)
    return (
        f'<p class="crumbs" data-section="crumbs"><a href="/runs">Runs</a> / '
        f'<a href="case.html">{name}</a> / {escape(EYEBROW)}</p>'
        + page_head.eyebrow(EYEBROW, "Runs")
        + f"<h1>{escape(TITLE.format(run=run.run_id))}</h1>{told}{make}"
        f'<section class="fu-card" data-section="follow-ups"><h2>{escape(LIST_HEAD)}</h2>{listed}</section>'
        + page_head.truth()
    )


def page(run, store, *, public: bool, said: str = "", refused: str = "", form: dict | None = None) -> str:
    from onetrace_console.render import _document

    return _document(
        TITLE.format(run=run.run_id),
        f'<div class="cp" data-page="follow-up">{body(run, store, public=public, said=said, refused=refused, form=form)}'
        "</div>",
    )


#: The page's look: its two cards, the form's fields one to a line, the priority as three buttons side by side.
CSS = """
.cp[data-page=follow-up]>section.fu-card{margin:16px 0;padding:16px;border:1px solid var(--line);
  border-radius:var(--r-card);background:var(--surface);color:var(--ink)}
.cp[data-page=follow-up]>section.fu-card h2{margin:0 0 8px;font-size:var(--fs-body)}
.cp[data-page=follow-up] p.sub{margin:4px 0;font-size:var(--fs-small);color:var(--ink-muted)}
.cp[data-page=follow-up] label.field{display:block;margin:0 0 12px;font-weight:600}
.cp[data-page=follow-up] label.field input[type=text],.cp[data-page=follow-up] label.field textarea{display:block;
  width:100%;box-sizing:border-box;margin-top:4px;font-weight:400}
.cp[data-page=follow-up] fieldset.fu-priority{border:0;margin:0 0 12px;padding:0;display:grid;
  grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}
.cp[data-page=follow-up] fieldset.fu-priority legend{font-weight:600;margin-bottom:4px;padding:0}
.cp[data-page=follow-up] fieldset.fu-priority .hint{font-weight:400;color:var(--ink-muted)}
.cp[data-page=follow-up] label.fu-choice{display:flex;justify-content:center;align-items:center;gap:6px;padding:6px;
  border:1px solid var(--ink-faint);border-radius:var(--r-ctl);cursor:pointer}
.cp[data-page=follow-up] label.fu-choice:has(input:checked){background:var(--neu-bg);border-color:var(--ink-muted);
  font-weight:600}
.cp[data-page=follow-up] div.fu-foot{display:flex;justify-content:flex-end;align-items:center;gap:12px}
.cp[data-page=follow-up] ol.fu-list{list-style:none;margin:0;padding:0;display:grid;gap:12px}
.cp[data-page=follow-up] ol.fu-list>li{padding:8px 0;border-top:1px solid var(--line)}
.cp[data-page=follow-up] ol.fu-list p.fu-title{margin:0;display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.cp[data-page=follow-up] ol.fu-list p.note-text{margin:4px 0;white-space:pre-wrap}
.cp[data-page=follow-up] ol.fu-list form{display:flex;flex-wrap:wrap;gap:8px;align-items:flex-end;margin-top:6px}
.cp[data-page=follow-up] ol.fu-list form label.field{flex:1 1 220px;margin:0}
"""
