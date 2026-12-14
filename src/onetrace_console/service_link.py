"""The cross-service link and its origin: format 0.5's `parent_link`, the manifest's copies (`parent_run`,
`parent_stage`, `origin_run`) and a step's `calls` (onetrace 0.8's `docs/format.md`, "Across services: the
cross-service link"), as a run's record holds them, and onetrace-verify's own `linked runs match` rows.

Where they are drawn:
- the callee's case page gets a section, "Called by": the caller's run id and step and the origin run id, each linked
  where this store holds that run, and a link to every run from the same request (`origin_href`). A `parent_link`
  with `status` alone says the caller's link could not be read, in its status's words. A manifest copy that differs
  from the first receipt's link is not drawn as a link;
- the caller's step page gets a section, "Calls to other services": one item per `calls` entry, its status in its own
  words, and the child run linked where this store holds it;
- `origin-<run id>.html`, one page per origin a linked run names: every stored run whose origin is that run, read
  from the run index (`run_index`);
- where this store holds both runs of a link, onetrace-verify is run on the pair from each side (`--linked-run`), once,
  and kept (`keep_linked_checks`); its `linked runs match` rows are quoted on both runs' pages, as the verifier wrote
  them, NOT-RUN included.

The same link where one process recorded both runs, as a child agent's and its parent's (format 0.6's
`parent_link_in_process` and `calls_in_process`), is read and checked by the same functions (`_link`, `_calls`) and drawn
under headings of its own, "Started by" and "Runs this step started", with the verifier's own words on what it does not
show.

The rules are `step_kinds`': the record's words and the verifier's rows alone; where the run's own check FAILs
`linked runs match`, no link is drawn from its record and the FAIL is shown; each section carries `docs/format.md`'s
"What a link does not show". What a link to another run may show is decided in one place, `link_to`, so that scoping
runs to teams changes it there alone.
"""

from __future__ import annotations

import hashlib
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from onetrace_console import held as holding
from onetrace_console.step_kinds import _fail_block, _line, holds_members, prose
from onetrace_console.viewer.page import fingerprint_html
from onetrace_console.words import escape

#: onetrace 0.8's `docs/format.md`, "What a link does not show".
NON_CLAIMS = (
    "A cross-service link shows that two signed records agree on their parent and child. It does not show the "
    "services ran as recorded, or that the network delivered the request unaltered. The parent link is a claim from "
    "the request's sender until the caller's record is held and agrees. A head returned is one receipt of the "
    "callee's chain at the response's start. It is not the callee's final head, and it says nothing about what the "
    "callee did after. A service that does not record, or a proxy that strips a header, is a gap the record shows as "
    "a gap: `called, head not returned`. A link and a recorded trace id are equality of recorded values. They say "
    "nothing of how one service's work affected the other's. The origin is what the chain of callers sent. Where "
    "every folder is held and agrees, the records agree on where the request started. That does not show the origin "
    "run was not itself called by a service that does not record."
)
CALLED_BY = "Called by"
CALLS = "Calls to other services"
#: The link read in process: onetrace-verify's own words on what it does not show (`onetrace_verify/inprocess_link.py`,
#: NON_CLAIMS; a test holds the two equal), and the headings on the child's page and on the parent's step.
IN_PROCESS_NON_CLAIMS = (
    "an in-process link shows the two records agree on their parent and child, as written by one recorder in one "
    "process; one process signing both sides is not two parties agreeing",
    "it does not show the child ran as recorded",
)
STARTED_BY = "Started by"
CHILD_RUNS = "Runs this step started, in the same process"
PARENT, CALLS_MADE = "parent_link_in_process", "calls_in_process"
#: A head given before the run held any receipt.
NO_RECEIPT_YET = "none: it held no receipt when it was read"
UNREADABLE = "A caller's link was sent and could not be read: {status}"
COPIES_DIFFER = "The manifest's copies of the link differ from the first receipt's link, so no link is drawn."
NOT_HELD = "not held in this store"
SHARED = "{n} runs this store holds share this id, and the link names none of them alone"
ORIGIN_HEADING = "Origin"
ORIGIN_NOT_RECORDED = (
    "origin not recorded: this run is nested in another run's process, and takes that run's origin, which its record "
    "does not carry"
)
SAME_REQUEST = "Every run from this request"
CHECK_LEAD = "onetrace-verify, given both runs' folders"
CHECK_AT = "{verifier}, given both runs' folders, run at {at}"
ORIGIN_TITLE = "Runs from one request"
ORIGIN_WHAT = (
    "Every run this store holds whose origin is {origin}: the run id each linked run names as where its request "
    "started, or a run's own id where it was called by no one."
)
ROW = "linked runs match"
WITHHELD = "The check of this run FAILs on the link, or on the record's integrity, so no link is drawn from it:"
#: The verifier's rows on a record's integrity: the chain, the manifest's agreement with the receipts, and the
#: signature. A FAIL on one makes every member doubtful, a link among them; a FAIL elsewhere does not withhold a link.
INTEGRITY_ROWS = (
    "chain link",
    "digest matches the manifest",
    "manifest: chain head matches the last receipt",
    "the run's signature",
    "trusted signature required",
)
WITHHELD_PAIR = "the check of both runs together FAILs, so this link is not drawn"
KEPT_KIND = "linked_checks"
COPIES = (("parent_run", "run"), ("parent_stage", "stage"), ("origin_run", "origin"))


# ------------------------------------------------------------------------------------------------ what a link shows


def chain_holds(store, key: str, head: str) -> bool:
    """Whether the stored run `key`'s chain holds `head`, a receipt's chain digest as its manifest lists it."""
    run = store.get_run(key) if store is not None else None
    if run is None:
        return False
    _, manifest, _ = context(run, store)
    chain = listed if isinstance(listed := manifest.get("chain"), list) else []
    return any(isinstance(e, dict) and e.get("digest") == head for e in chain)


def pick(run_id: str, held: dict[str, list[str]], head=None, store=None) -> list[str]:
    """The stored runs a link to `run_id` may mean: every run held with that id, narrowed, where more than one is, to
    those whose chain holds the head the link names. More than one left: the link can't say which, and no guess is
    made."""
    keys = list(held.get(run_id) or [])
    if len(keys) > 1 and isinstance(head, str) and head.startswith("sha256:") and store is not None:
        keys = [k for k in keys if chain_holds(store, k, head)] or keys
    return keys


def link_to(run_id: str, held: dict[str, list[str]], up: str, page: str = "case.html", head=None, store=None) -> str:
    """What a page may show of a link to the run `run_id`: its id, linked to its page where this store holds it once,
    or where the head the link names picks one run of several with that id (`pick`); every run it may mean, where
    several share the id and nothing picks one, never one of them alone; "not held in this store" where none is
    held. The one place a link to another run is decided: scoping runs to teams changes this function alone."""
    keys = pick(run_id, held, head, store)
    said = f'<span class="mono" data-words="record">{escape(run_id)}</span>'
    if not keys:
        return f"{said} ({escape(NOT_HELD)})"
    if len(keys) == 1:
        href = escape(f"{up}runs/{keys[0]}/{page}", quote=True)
        return f'<a href="{href}" data-link-run="{escape(keys[0], quote=True)}">{said}</a>'
    each = ", ".join(
        f'<a href="{escape(f"{up}runs/{k}/{page}", quote=True)}" data-link-shared="{escape(k, quote=True)}">'
        f'<span class="mono">{escape(k[:12])}</span></a>'
        for k in keys
    )
    return f'{said} <span data-link="shared">({escape(SHARED.format(n=len(keys)))}: {each})</span>'


def step_link(run_id: str, stage: str, held: dict[str, list[str]], up: str, head=None, store=None) -> str:
    """A step of another run: its name, linked to its page where the link picks one stored run (`pick`) and the run
    index the pages are drawn with names the step once. Through `link_to`, so scoping decides it with the run."""
    from onetrace_console import run_index
    from onetrace_console.stage_pages import stage_page

    said = f'<span class="mono" data-words="record">{escape(stage)}</span>'
    index = run_index.drawn_with()
    name, _, instance = stage.partition("#")
    keys = pick(run_id, held, head, store)
    if index is None or len(keys) != 1 or "data-link-run" not in link_to(run_id, held, up, head=head, store=store):
        return said
    run = next((r for r in index.get("runs") or [] if r.get("key") == keys[0]), None)
    found = [s for s in (run or {}).get("steps") or [] if s.get("name") == stage]
    if instance and not found:
        #: A step that ran more than once is named with its instance (`<stage>#<instance>`), which its receipt holds.
        at = _index_of(store, keys[0], name, instance)
        found = [s for s in (run or {}).get("steps") or [] if s.get("name") == name and str(s.get("index")) == at]
    if len(found) != 1:
        return said
    href = f"{up}runs/{keys[0]}/{stage_page(str(found[0].get('index', '')))}"
    return f'<a href="{escape(href, quote=True)}" data-link-step="{escape(stage, quote=True)}">{said}</a>'


def _index_of(store, key: str, name: str, instance: str) -> str | None:
    """The place in its run of the step `name#instance`, as its one receipt gives it; None where none or several do."""
    run = store.get_run(key) if store is not None else None
    stages = [r.get("stage") for r in context(run, store)[0]] if run is not None else []
    at = [
        str(s.get("index"))
        for s in stages
        if isinstance(s, dict) and (s.get("name"), s.get("instance")) == (name, instance)
    ]
    return at[0] if len(at) == 1 else None


def held_runs(store) -> dict[str, list[str]]:
    """Run id to the keys of every run this store holds with it: from the run index the pages are drawn with, else
    the store."""
    from onetrace_console import run_index

    index = run_index.drawn_with()
    pairs = (
        [(r.get("run_id"), r.get("key")) for r in index.get("runs") or []]
        if index is not None
        else [(r.run_id, r.key) for r in store.runs()]
    )
    out: dict[str, list[str]] = {}
    for run_id, key in pairs:
        if isinstance(run_id, str) and isinstance(key, str) and key not in out.get(run_id, []):
            out.setdefault(run_id, []).append(key)
    return out


def _safe(run_id: str) -> str:
    """A run id as a file name on every host: letters, digits, `.`, `_` and `-` as they are; every other byte of its
    UTF-8 as `~` and two lowercase hex digits. Long ids go by their sha256."""
    out = "".join(
        chr(b) if (chr(b).isascii() and (chr(b).isalnum() or chr(b) in "._-")) else f"~{b:02x}"
        for b in run_id.encode("utf-8")
    )
    return out if len(out) <= 150 else "sha256-" + hashlib.sha256(run_id.encode("utf-8")).hexdigest()


def origin_href(origin: str) -> str:
    """The page of every run from the request that started at run `origin`."""
    return f"origin-{_safe(origin)}.html"


# ------------------------------------------------------------------------------------------------ what a run says


def _first(receipts: list[dict]) -> dict | None:
    first = receipts[0] if receipts and isinstance(receipts[0], dict) else None
    return first if first is not None and holds_members(first) else None


def _link(first: dict | None) -> dict | None:
    """The run's link to its parent: across services, or read in process. A record that holds both has one parent too
    many, which the verifier FAILs: no link is drawn from it."""
    if first is None:
        return None
    #: The in-process link is held in this build (`held.CHILD_LINKS`): not read.
    link = first.get("parent_link") if "parent_link" in first else (first.get(PARENT) if holding.CHILD_LINKS else None)
    return link if isinstance(link, dict) else None


def in_process(first: dict | None) -> bool:
    """Whether the run's link to its parent was read in process."""
    return (
        holding.CHILD_LINKS and first is not None and "parent_link" not in first and isinstance(first.get(PARENT), dict)
    )


def _calls(receipt: dict) -> list[dict]:
    """The runs a step called, across services and then in process, in the order its receipt gives each."""
    if not holds_members(receipt):
        return []
    listed = [receipt.get(m) for m in ("calls", CALLS_MADE) if m == "calls" or holding.CHILD_LINKS]
    return [c for calls in listed if isinstance(calls, list) for c in calls if isinstance(c, dict)]


def copies_differ(link: dict, manifest: dict) -> bool:
    """Whether any of the manifest's copies of the link differs from the first receipt's: such a copy is no link."""
    return any(m in manifest and manifest.get(m) != link.get(f) for m, f in COPIES)


def origin_of(run_id: str, receipts: list[dict], manifest: dict, rows: list[dict]) -> str | None:
    """The run id a run's record names as where its request started: its link's `origin`; its own id where it has no
    link and is not nested in another run; None where it can't be said (a link with `status` alone, a link the
    verifier FAILs, copies that differ, a nested run whose outer run's origin isn't in its record, or an earlier
    format)."""
    first = _first(receipts)
    if first is None or record_fails(rows):
        return None
    link = _link(first)
    if link is None:
        return None if "parent_run" in manifest else run_id
    if record_fails(rows) or copies_differ(link, manifest) or not isinstance(link.get("origin"), str):
        return None
    return link["origin"] or None


def context(run, store) -> tuple[list[dict], dict, list[dict]]:
    """A stored run's receipts, manifest and the verifier's rows of its stored check."""
    from onetrace_console.bounded_json import load_json_bounded
    from onetrace_console.home import _envelope
    from onetrace_console.info_mark import rows_of
    from onetrace_console.stage_pages import _files, _read, _receipts

    receipts = [r["receipt"] for r in _receipts(run, store)]
    try:
        manifest = load_json_bounded(
            (_read(_files(run, store), store, "MANIFEST.json") or b"{}").decode("utf-8"), "MANIFEST.json", "show"
        )
    except (ValueError, UnicodeDecodeError, RecursionError):
        manifest = {}
    return receipts, manifest if isinstance(manifest, dict) else {}, rows_of(_envelope(run, store))


# ------------------------------------------------------------------------------------------------ the kept check


def _pair_key(store, caller: str, callee: str) -> str:
    """A pair's kept check, by both runs' keys and both chain heads: a redraw of the same pair never runs it again."""
    heads = [getattr(store.get_run(k), "chain_head", "") for k in (caller, callee)]
    return hashlib.sha256("\n".join([caller, heads[0], callee, heads[1]]).encode()).hexdigest()


def pairs(store) -> list[tuple]:
    """Each (caller, callee) of stored runs that a stored callee's link, or a stored caller's call, names."""
    runs = list(store.runs())
    held: dict[str, list[str]] = {}
    for r in runs:
        held.setdefault(r.run_id, []).append(r.key)
    by_key = {r.key: r for r in runs}

    def one(run_id, head):
        keys = pick(run_id, held, head, store)
        return by_key[keys[0]] if len(keys) == 1 else None

    found = []
    for r in runs:
        try:
            receipts, manifest, _ = context(r, store)
        except Exception:  # noqa: BLE001 - a run whose record can't be read names no link
            continue
        link = _link(_first(receipts))
        caller = one(link["run"], link.get("head")) if link is not None and isinstance(link.get("run"), str) else None
        if caller is not None:
            found.append((caller, r))
        for receipt in receipts:
            for c in _calls(receipt):
                child = c.get("child_run")
                callee = one(child, c.get("child_head")) if isinstance(child, str) else None
                if callee is not None:
                    found.append((r, callee))
    seen, out = set(), []
    for caller, callee in found:
        if (caller.key, callee.key) not in seen and caller.key != callee.key:
            seen.add((caller.key, callee.key))
            out.append((caller, callee))
    return out


def keep_linked_checks(store) -> int:
    """Run onetrace-verify on each linked pair this store holds, from the caller's side and the callee's, each given
    the other's folder (`--linked-run`), and keep both as the verifier wrote them; once per pair. How many it ran."""
    from onetrace_console.checks import CHECK_TIMEOUT_SECONDS, materialise
    from onetrace_console.viewer.report import _cli_run, installed_verifier

    ran = 0
    for caller, callee in pairs(store):
        key = _pair_key(store, caller.key, callee.key)
        if store.get_kept(KEPT_KIND, key) is not None:
            continue
        with tempfile.TemporaryDirectory(prefix="onetrace-linked-") as tmp:
            a = materialise(caller, store, Path(tmp) / "caller")
            b = materialise(callee, store, Path(tmp) / "callee")
            record = {
                "caller": caller.key,
                "callee": callee.key,
                "caller_head": caller.chain_head,
                "callee_head": callee.chain_head,
                "ran_at": datetime.now(UTC).isoformat(timespec="seconds"),
                **({"verifier": made_by} if (made_by := installed_verifier()) is not None else {}),
                "from_caller": _cli_run(
                    a,
                    "onetrace_verify.cli",
                    "onetrace-verify",
                    ("--json", "--linked-run", "../callee"),
                    "MANIFEST.json",
                    CHECK_TIMEOUT_SECONDS,
                ),
                "from_callee": _cli_run(
                    b,
                    "onetrace_verify.cli",
                    "onetrace-verify",
                    ("--json", "--linked-run", "../caller"),
                    "MANIFEST.json",
                    CHECK_TIMEOUT_SECONDS,
                ),
            }
        store.put_kept(KEPT_KIND, key, record)
        ran += 1
    return ran


def _rows(run_out: dict) -> list[dict]:
    from onetrace_console.bounded_json import load_json_bounded

    try:
        doc = load_json_bounded(str(run_out.get("stdout", "")), "the linked check's rows")
    except (ValueError, RecursionError):
        return []
    rows = doc.get("rows") if isinstance(doc, dict) else None
    return [r for r in rows if isinstance(r, dict) and r.get("name") == ROW] if isinstance(rows, list) else []


def kept_rows(store, caller_key: str, callee_key: str, side: str) -> list[str] | None:
    """The kept linked check's `linked runs match` rows for a pair, from `side` ("from_caller" or "from_callee"), as
    lines; None where the pair has none kept."""
    try:
        record = store.get_kept(KEPT_KIND, _pair_key(store, caller_key, callee_key))
    except Exception:  # noqa: BLE001 - a kept check that can't be read is said as none
        return None
    if not isinstance(record, dict) or not isinstance(record.get(side), dict):
        return None
    return [_line(r) for r in _rows(record[side])]


def kept_at(store, caller_key: str, callee_key: str) -> str:
    """When the pair's kept check ran, as it recorded it; "" where none is kept."""
    try:
        record = store.get_kept(KEPT_KIND, _pair_key(store, caller_key, callee_key))
    except Exception:  # noqa: BLE001 - a kept check that can't be read is said as none
        return ""
    return str(record.get("ran_at", "")) if isinstance(record, dict) else ""


def kept_by(store, caller_key: str, callee_key: str) -> str:
    """The verifier that made the pair's kept check, as the check names it, or that its version was not recorded."""
    from onetrace_console.checks import EARLIER_VERIFIER, checked_by

    try:
        record = store.get_kept(KEPT_KIND, _pair_key(store, caller_key, callee_key))
    except Exception:  # noqa: BLE001 - a kept check that can't be read names no verifier
        record = None
    return checked_by(record) or f"onetrace-verify, {EARLIER_VERIFIER}"


def _quoted(lines: list[str], lead: str) -> str:
    if not lines:
        return ""
    items = "".join(f'<li><span class="mono" data-check-row="quoted">{escape(ln)}</span></li>' for ln in lines)
    return f'<div data-section="link-check"><p>{escape(lead)}:</p><ul class="plain">{items}</ul></div>'


def record_fails(rows: list[dict]) -> list[str]:
    """The FAIL rows of a run's own check that withhold a link drawn from its record, as lines: the link's own row
    (`linked runs match`), and the rows on the record's integrity (`INTEGRITY_ROWS`, a receipt's or the run's). A FAIL
    on any other row leaves the link drawn: the record's FAIL rows show on its pages as they do."""

    def withholds(name: str) -> bool:
        bare = name.split(": ", 1)[1] if name.startswith("receipts/") and ": " in name else name
        return name == ROW or bare in INTEGRITY_ROWS

    return [_line(r) for r in rows if r.get("result") == "FAIL" and withholds(str(r.get("name", "")))]


def _own_rows(rows: list[dict]) -> list[str]:
    return [_line(r) for r in rows if r.get("name") == ROW]


def _in_process_said() -> str:
    return " ".join(f"{words[0].upper()}{words[1:]}." for words in IN_PROCESS_NON_CLAIMS)


def _section(kind: str, title: str, body: str) -> str:
    from onetrace_console import run_index

    said = _in_process_said() if kind in ("started-by", "child-runs") else NON_CLAIMS
    return (
        f'<section data-section="{kind}"><h2>{escape(title)}</h2>{body}{run_index.index_note()}'
        f'<p class="note" data-section="{kind}-non-claims">{prose(said)}</p></section>'
    )


def _head(head) -> str:
    """A head the link gives, or that there was none to give."""
    return escape(NO_RECEIPT_YET) if head == "-" else fingerprint_html(str(head or ""), words="record")


# ------------------------------------------------------------------------------------------------ the pages


def called_by(run, store, up: str = "../../") -> str:
    """The callee's case page: who called it, as its first receipt's link says, or which run started it in its own process.
    Nothing where it records no link."""
    receipts, manifest, rows = context(run, store)
    link = _link(_first(receipts))
    if link is None:
        #: A run nested in-process in another holds no origin of its own: it is its outer run's (format.md, "The
        #: origin a run sends"), which its record does not carry. Said, never left silent.
        if _first(receipts) is not None and "parent_run" in manifest:
            return (
                f'<section data-section="origin"><h2>{escape(ORIGIN_HEADING)}</h2>'
                f'<p data-link="origin-not-recorded">{escape(ORIGIN_NOT_RECORDED)}</p></section>'
            )
        return ""
    kind = ("started-by", STARTED_BY) if in_process(_first(receipts)) else ("called-by", CALLED_BY)
    fails = record_fails(rows)
    own = _quoted([ln for ln in _own_rows(rows) if not ln.startswith("[FAIL")], "The check of this run alone")
    if fails:
        return _section(*kind, f"<p>{escape(WITHHELD)}</p>" + _fail_block(fails) + own)
    if "status" in link and "run" not in link:
        said = UNREADABLE.format(status=str(link.get("status", "")))
        return _section(*kind, f'<p data-link="unreadable">{escape(said)}</p>{own}')
    if copies_differ(link, manifest):
        return _section(*kind, f'<p data-link="copies-differ">{escape(COPIES_DIFFER)}</p>{own}')
    held = held_runs(store)
    caller, stage = str(link.get("run", "")), str(link.get("stage", ""))
    origin = link.get("origin")
    head = link.get("head")
    picked = pick(caller, held, head, store)
    pair = kept_rows(store, picked[0], run.key, "from_callee") if len(picked) == 1 else None
    lead = (
        CHECK_AT.format(verifier=kept_by(store, picked[0], run.key), at=kept_at(store, picked[0], run.key))
        if pair is not None
        else CHECK_LEAD
    )
    if any(ln.startswith("[FAIL") for ln in pair or []):
        body = (
            f'<p data-link="withheld">{escape(WITHHELD_PAIR)}</p>'
            f'<p><span class="mono" data-words="record">{escape(caller)}</span>, at step '
            f'<span class="mono" data-words="record">{escape(stage)}</span></p>'
        )
        return _section(*kind, body + own + _quoted(pair or [], lead))
    body = (
        f'<p data-link="caller">{link_to(caller, held, up, head=head, store=store)}, at step '
        f"{step_link(caller, stage, held, up, head=head, store=store)}</p>"
        #: A fingerprint shown short, the whole value in its fold (`fingerprint_html`): a block, as a fold is never set
        #: inside a paragraph.
        f'<div data-link="head">Given head: {_head(link.get("head"))}</div>'
    )
    if isinstance(origin, str):
        body += (
            f'<p data-link="origin">Origin: {link_to(origin, held, up)} · '
            f'<a href="{escape(up + origin_href(origin), quote=True)}">{escape(SAME_REQUEST)}</a></p>'
        )
    body += own + _quoted(pair or [], lead)
    return _section(*kind, body)


def calls_section(
    receipt: dict, rows: list[dict], held: dict[str, list[str]], run_key: str, store, up: str = "../../"
) -> str:
    """The caller's step page: each call it records to another service, and each run it started in its own process, each
    under its own heading. Nothing where it records none."""
    if not holds_members(receipt):
        return ""
    return _calls_of(receipt, "calls", ("calls", CALLS), rows, held, run_key, store, up) + (
        _calls_of(receipt, CALLS_MADE, ("child-runs", CHILD_RUNS), rows, held, run_key, store, up)
        if holding.CHILD_LINKS
        else ""
    )


def _calls_of(
    receipt: dict,
    member: str,
    kind: tuple[str, str],
    rows: list[dict],
    held: dict[str, list[str]],
    run_key: str,
    store,
    up,
) -> str:
    """One heading's section: the entries of the receipt's `member`."""
    if not isinstance(receipt.get(member), list):
        return ""
    fails = record_fails(rows)
    if fails:
        return _section(*kind, f"<p>{escape(WITHHELD)}</p>" + _fail_block(fails))
    items, quoted = [], ""
    for c in receipt[member]:
        if not isinstance(c, dict):
            continue
        status = str(c.get("status", ""))
        item = f'<span class="mono" data-words="record">{escape(status)}</span>'
        child = c.get("child_run")
        if isinstance(child, str):
            picked = pick(child, held, c.get("child_head"), store)
            pair = kept_rows(store, run_key, picked[0], "from_caller") or [] if len(picked) == 1 and store else []
            if pair:
                quoted += _quoted(
                    pair,
                    CHECK_AT.format(verifier=kept_by(store, run_key, picked[0]), at=kept_at(store, run_key, picked[0])),
                )
            withheld = any(ln.startswith("[FAIL") for ln in pair)
            shown = (
                f'<span class="mono" data-words="record">{escape(child)}</span>'
                if withheld
                else link_to(child, held, up, head=c.get("child_head"), store=store)
            )
            item += f": {shown}, head "
            item += _head(c.get("child_head"))
            if withheld:
                item += f' <span data-link="withheld">({escape(WITHHELD_PAIR)})</span>'
        items.append(f'<li data-call="{escape(status, quote=True)}">{item}</li>')
    stage = receipt.get("stage")
    name = str(stage.get("name", "")) if isinstance(stage, dict) else ""
    if member == CALLS_MADE:
        #: The check of this run alone names each child it was not given, never the step.
        children = [str(c.get("child_run", "")) for c in receipt[member] if isinstance(c, dict)]
        own = [ln for ln in _own_rows(rows) if any(f" -- {child}: " in ln for child in children)]
    else:
        own = [ln for ln in _own_rows(rows) if f" -- {name}: " in ln]
    body = f'<ul class="plain">{"".join(items)}</ul>' + _quoted(own, "The check of this run alone")
    body += quoted
    return _section(*kind, body)


#: The lanes, side by side where they fit and one under another where they don't; the links' table scrolls in its own
#: box on a narrow screen, never the page.
ACROSS_CSS = """
.cp [data-section=across-services] .lanes{display:grid;grid-template-columns:repeat(auto-fit,minmax(14rem,1fr));gap:12px;margin:12px 0}
.cp [data-section=across-services] .lane{border:1px solid var(--line);border-radius:var(--r-card);padding:8px 12px;min-width:0}
.cp [data-section=across-services] .lane h3{margin:0 0 6px;font-size:var(--fs-body);color:var(--ink);overflow-wrap:anywhere}
.cp [data-section=across-services] .lane li{overflow-wrap:anywhere}
.cp [data-section=across-services] table{display:block;overflow-x:auto;max-width:100%}
.cp [data-section=across-services] td{overflow-wrap:break-word;vertical-align:top}
"""
ACROSS = "Across services"
ACROSS_WHAT = (
    "One lane a service, each the pipeline its runs are recorded under, its runs in the order they arrived; then each "
    "link from a step of one run to the run it called, as the callee's record names it."
)
LINK_CHECKED = "checked: onetrace-verify, given both runs' folders, finds the two records match"
LINK_AS_STATED = "as stated: the callee's record names it; not checked from both runs"
LINK_NOT_HELD = "as stated: the callee's record names it; the caller's run is not held in this store"
LINK_FAILS = "not drawn: onetrace-verify, given both runs' folders, FAILs linked runs match"


def _link_said(store, caller_key: str | None, callee_key: str) -> str:
    """How a link is drawn: checked where the pair's kept check PASSes linked runs match from both sides, not drawn
    where it FAILs, else as stated, the record's words alone."""
    if caller_key is None:
        return LINK_NOT_HELD
    sides = [kept_rows(store, caller_key, callee_key, side) or [] for side in ("from_caller", "from_callee")]
    rows = [ln for side in sides for ln in side if "linked runs match" in ln]
    if any(ln.startswith("[FAIL") for ln in rows):
        return LINK_FAILS
    if all(any(ln.startswith("[PASS") and "linked runs match" in ln for ln in side) for side in sides):
        return LINK_CHECKED
    return LINK_AS_STATED


def across_services(store, runs: list[dict], up: str = "") -> str:
    """The section of a request's page that draws it across services: a lane a service (its pipeline), each lane's runs
    in arrival order, then each link from a caller's step to the run it called, said as checked, as stated or not drawn
    (`_link_said`). Only what the records hold: a run whose record names no caller starts the request."""
    held: dict[str, list[str]] = {}
    for r in runs:
        held.setdefault(str(r["run_id"]), []).append(str(r["key"]))
    every: dict[str, list[str]] = {}
    for r in store.runs():
        every.setdefault(r.run_id, []).append(r.key)
    lanes: dict[str, list[dict]] = {}
    for r in sorted(runs, key=lambda r: r["order"]):
        lanes.setdefault(str(r.get("pipeline_label") or r["run_id"]), []).append(r)
    lane_html = "".join(
        f'<div class="lane" data-lane="{escape(label)}"><h3>{escape(label)}</h3><ol class="plain">'
        + "".join(f"<li>{link_to(str(r['run_id']), {str(r['run_id']): [str(r['key'])]}, up)}</li>" for r in members)
        + "</ol></div>"
        for label, members in lanes.items()
    )
    lane_of = {str(r["key"]): str(r.get("pipeline_label") or r["run_id"]) for r in runs}
    rows = []
    for r in sorted(runs, key=lambda r: r["order"]):
        run = store.get_run(str(r["key"]))
        if run is None:
            continue
        receipts, _, _ = context(run, store)
        link = _link(_first(receipts))
        if link is None or not isinstance(link.get("run"), str):
            continue
        picked = pick(link["run"], every, link.get("head"), store)
        caller = picked[0] if len(picked) == 1 else None
        said = _link_said(store, caller, run.key)
        if caller is not None:
            lane = escape(lane_of.get(caller, NOT_HELD))
            frm = f"{link_to(link['run'], every, up, head=link.get('head'), store=store)} ({lane})"
        else:
            frm = f"{escape(link['run'])} ({escape(NOT_HELD)})"
        rows.append(
            f'<tr data-link-said="{escape(said.split(":")[0])}"><td>{frm}</td>'
            f"<td>{escape(str(link.get('stage', '')))}</td>"
            f"<td>{link_to(run.run_id, held, up)} ({escape(lane_of[run.key])})</td><td>{escape(said)}</td></tr>"
        )
    table = (
        '<table data-section="links"><thead><tr><th scope="col">From</th><th scope="col">At step</th>'
        f'<th scope="col">To</th><th scope="col">The link</th></tr></thead><tbody>{"".join(rows)}</tbody></table>'
        if rows
        else ""
    )
    return (
        f'<section data-section="across-services"><h2>{escape(ACROSS)}</h2><p>{escape(ACROSS_WHAT)}</p>'
        f'<div class="lanes" data-section="lanes">{lane_html}</div>{table}</section>'
    )


def link_kinds(store, members: list[dict]) -> set[bool]:
    """For each of `members` (the index's runs) that names a parent: whether its link was read in process."""
    out = set()
    for m in members:
        run = store.get_run(str(m["key"])) if store is not None else None
        first = _first(context(run, store)[0]) if run is not None else None
        if _link(first) is not None:
            out.add(in_process(first))
    return out


def _said_of(store, members: list[dict]) -> str:
    """What the links among `members` do not show: each kind's words where it has such a link."""
    kinds = link_kinds(store, members)
    return " ".join(([] if kinds == {True} else [NON_CLAIMS]) + ([_in_process_said()] if True in kinds else []))


def origin_pages(index: dict, generated_at: str, written: str = "", store=None) -> dict[str, str]:
    """`origin-<run id>.html` for each origin a linked run names: every run in the index with that origin, and, where
    the store is given, the request drawn across services (`across_services`)."""
    from onetrace_console.render import _document
    from onetrace_console.run_index import from_index_html
    from onetrace_console.words import generated_footer

    by_origin: dict[str, list[dict]] = {}
    linked: set[str] = set()
    for r in index.get("runs") or []:
        o = r.get("origin")
        if isinstance(o, str):
            by_origin.setdefault(o, []).append(r)
            if o != r.get("run_id"):
                linked.add(o)
    pages = {}
    for origin in sorted(linked):
        items = "".join(
            f"<li>{link_to(str(r['run_id']), {str(r['run_id']): [str(r['key'])]}, '')}</li>"
            for r in sorted(by_origin[origin], key=lambda r: r["order"])
        )
        body = (
            '<div class="cp"><p class="crumbs" data-section="crumbs"><a href="home.html">Overview</a> / '
            f"{escape(ORIGIN_TITLE)}</p><h1>{escape(ORIGIN_TITLE)}</h1>"
            f'<p data-section="what">{escape(ORIGIN_WHAT.format(origin=origin))}</p>'
            f'<ul class="plain" data-section="origin-runs">{items}</ul>'
            f"{call_tree(store, origin, by_origin[origin]) if store is not None else ''}"
            f"{across_services(store, by_origin[origin]) if store is not None else ''}"
            f'<p class="note" data-section="origin-non-claims">{prose(_said_of(store, by_origin[origin]))}</p>'
            f'<p class="note" data-section="from-index">{from_index_html(index, written)}</p>'
            f"{generated_footer(generated_at)}</div>"
        )
        pages[origin_href(origin)] = _document(ORIGIN_TITLE, body)
    return pages


def index_origin(run, store) -> str | None:
    """The run's origin for the run index (`origin_of`), from its stored record."""
    receipts, manifest, rows = context(run, store)
    origin = origin_of(run.run_id, receipts, manifest, rows)
    link = _link(_first(receipts))
    caller = link.get("run") if link is not None else None
    held: dict[str, list[str]] = {}
    for r in store.runs() if isinstance(caller, str) else []:
        held.setdefault(r.run_id, []).append(r.key)
    picked = pick(caller, held, link.get("head") if link else None, store) if isinstance(caller, str) else []
    #: A link the check of both runs together FAILs names no origin either.
    if len(picked) == 1:
        if any(ln.startswith("[FAIL") for ln in kept_rows(store, picked[0], run.key, "from_callee") or []):
            return None
    return origin


# ------------------------------------------------------------------------------------------------- the call tree

CALL_TREE = "The request as a call tree"
CALL_TREE_WHAT = (
    "The request's first run at the root; under each step that called another service, the run it called, where it "
    "was called. Each run's time is by its own clock and is not compared across services. Each link's check is quoted "
    "as onetrace-verify wrote it, from both sides. A gap the record shows is drawn as a gap."
)
#: The same, where every link of the tree was read in process: a turn and the runs it started.
TURN_TREE = "The turn and the runs it started, as a tree"
TURN_TREE_WHAT = (
    "The first run at the root; under each step that started another run in the same process, that run. Each link's "
    "check is quoted as onetrace-verify wrote it, from both sides. A gap the record shows is drawn as a gap."
)
TOOK = "took {ms} ms by its own clock"
NO_TOOK = "no recorded times"
NO_CHECK = "No check of this link is kept here."
DRAWN_ABOVE = "drawn above"
UNREACHED = "Runs of this request that no call drawn here reaches"
#: Each gap, as the tree says it: where the record shows one, drawn as one.
GAPS = {
    "head-not-returned": "a gap: no run of the service called is in the record. A service that does not record, or "
    "a proxy that strips the header, shows so",
    "not-held": "a gap: not held in this store",
    "call-status": "a gap: the call's status is not one that names a run",
    "origin-not-held": "The request's first run, {origin}, is not held in this store: a gap at the root.",
    "shared": "several runs held here have this id, and the link names none of them alone",
}
RETURNED = "head returned"
READ_IN_PROCESS = "head read in process"

CALL_TREE_CSS = """
.cp .call-tree ul.tree,.cp .call-tree ul.calls{list-style:none;margin:0;padding:0}
.cp .call-tree ul.calls{margin:6px 0 0 8px;padding-left:14px;border-left:2px solid var(--line)}
.cp .call-tree li{margin:6px 0;min-width:0;overflow-wrap:anywhere}
.cp .call-tree [data-took]{color:var(--ink-muted);font-size:var(--fs-small)}
.cp .call-tree li[data-gap]{border:1px dashed var(--line-strong);border-radius:var(--r-ctl);padding:6px 10px}
.cp .call-tree [data-section=link-check]{font-size:var(--fs-small)}
"""


def _took(run, store) -> str:
    from onetrace_console.stage_pages import _steps
    from onetrace_console.timing_page import _at, _ms

    spans = []
    for s in _steps(run, store):
        t = s["receipt"].get("time") if isinstance(s["receipt"].get("time"), dict) else {}
        a, b = _at(t.get("started")), _at(t.get("ended"))
        if a is not None and b is not None and b >= a:
            spans.append((a, b))
    if not spans:
        return f"<span>{escape(NO_TOOK)}</span>"
    ms = _ms(min(a for a, _ in spans), max(b for _, b in spans))
    return f'<span data-took="{ms}">{escape(TOOK.format(ms=ms))}</span>'


def _quoted_at(lines: list[str], at: str, verifier: str) -> str:
    """`_quoted`, its lead's time drawn as every page draws a time (`words.time_html`)."""
    from onetrace_console.words import time_html

    lead = escape(CHECK_AT.replace("{verifier}", verifier)).replace("{at}", time_html(at) if at else "")
    items = "".join(f'<li><span class="mono" data-check-row="quoted">{escape(ln)}</span></li>' for ln in lines)
    return f'<div data-section="link-check"><p>{lead}:</p><ul class="plain">{items}</ul></div>'


def _gap(kind: str, said: str) -> str:
    return f'<li data-gap="{kind}">{said}</li>'


def call_tree(store, origin: str, members: list[dict] | None = None) -> str:
    """The request from `origin` as a call tree: its first run at the root; under each step that called another
    service, the run it called, nested where it was called, with that link's check quoted from both sides; each run's
    time by its own clock; the gaps the record shows drawn as gaps; and `members` (the index's runs of this request)
    that no call here reaches, named apart."""
    from onetrace_console.stage_pages import _stage_name, _steps

    runs = list(store.runs())
    held: dict[str, list[str]] = {}
    for r in runs:
        held.setdefault(r.run_id, []).append(r.key)
    drawn: set[str] = set()

    def one(run) -> str:
        return link_to(run.run_id, {run.run_id: [run.key]}, "")

    def node(run) -> str:
        drawn.add(run.key)
        calls = []
        for step in _steps(run, store):
            receipt = step["receipt"]
            at = f"at step <code>{escape(_stage_name(receipt))}</code>"
            for c in _calls(receipt):
                status, child = str(c.get("status", "")), c.get("child_run")
                quoted = f'<q data-words="record">{escape(status)}</q>'
                if status not in (RETURNED, READ_IN_PROCESS) or not isinstance(child, str):
                    kind = "head-not-returned" if "not returned" in status else "call-status"
                    calls.append(_gap(kind, f"{at}: {quoted}: {escape(GAPS[kind])}"))
                    continue
                keys = pick(child, held, c.get("child_head"), store)
                if not keys:
                    named = f'<span class="mono" data-words="record">{escape(child)}</span>'
                    calls.append(_gap("not-held", f"{at}: calls {named}: {escape(GAPS['not-held'])}"))
                    continue
                if len(keys) > 1:
                    said = link_to(child, held, "", head=c.get("child_head"), store=store)
                    calls.append(f"<li data-call>{at}: {said}: {escape(GAPS['shared'])}</li>")
                    continue
                callee = store.get_run(keys[0])
                if callee is None or callee.key in drawn:
                    calls.append(f"<li data-call>{at}: {one(callee) if callee else escape(child)}, {DRAWN_ABOVE}</li>")
                    continue
                lines = [
                    *(kept_rows(store, run.key, callee.key, "from_caller") or []),
                    *(kept_rows(store, run.key, callee.key, "from_callee") or []),
                ]
                check = (
                    _quoted_at(lines, kept_at(store, run.key, callee.key), kept_by(store, run.key, callee.key))
                    if lines
                    else f"<p>{escape(NO_CHECK)}</p>"
                )
                calls.append(f'<li data-call>{at}{check}<ul class="calls">{node(callee)}</ul></li>')
        inner = f'<ul class="calls">{"".join(calls)}</ul>' if calls else ""
        return f'<li data-node="{escape(run.key, quote=True)}">{one(run)} {_took(run, store)}{inner}</li>'

    roots = pick(origin, held)
    if not roots:
        tree = _gap("origin-not-held", escape(GAPS["origin-not-held"].format(origin=origin)))
    elif len(roots) > 1:
        tree = f"<li data-call>{link_to(origin, held, '')}: {escape(GAPS['shared'])}</li>"
    else:
        tree = node(store.get_run(roots[0]))
    if members is None:
        members = [{"run_id": r.run_id, "key": r.key} for r in runs if index_origin(r, store) == origin]
    left = [m for m in members if str(m.get("key")) not in drawn]
    title, what = (TURN_TREE, TURN_TREE_WHAT) if link_kinds(store, members) == {True} else (CALL_TREE, CALL_TREE_WHAT)
    unreached = (
        f'<div data-section="unreached"><p>{escape(UNREACHED)}:</p><ul class="plain">'
        + "".join(f"<li>{link_to(str(m['run_id']), {str(m['run_id']): [str(m['key'])]}, '')}</li>" for m in left)
        + "</ul></div>"
        if left
        else ""
    )
    return (
        f'<section data-section="call-tree" class="call-tree"><h2>{escape(title)}</h2>'
        f'<p>{escape(what)}</p><ul class="tree">{tree}</ul>{unreached}</section><!--call-tree-->'
    )
