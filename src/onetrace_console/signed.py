"""Signed: the top of a run's page once a decision is made on it -- what was decided, about what, by whom, with which
key and when; the rule that a decision is appended and never edited; and the next run that needs attention, in the
Overview's attention order. The trail's fourth step says the decision in force in one line (`step_4`).

A decision is onetrace's own decision record (`onetrace-decision/0.1`): the records the run was received with and
those this console made for it (`decisions`), read back and checked there by onetrace-verify's own reader, with the
key the Settings card shows (`decisions.signing_key`: the store's own key, or the demo key on the demo's own build) as
the one key that may decide. A sound record by any other key is drawn as signed by a key this console does not trust,
and is not in force; a record that does not hold is drawn as contradicting its record, naming the row that failed.
The record names no baseline as a member of its own, so the panel's line names none.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from onetrace_console.words import escape

#: The run page's section the panel is, which the trail's fourth step links to.
SECTION = "signed-decision"
PAGE = "compared.html"

SIGNED_LINE = "A signed record, appended next to the run. A later decision is appended; nothing is edited."
NEXT = "Next run that needs attention →"
VERDICTS = {"accepted": "Accepted", "rejected": "Rejected", "reversed": "Reversed"}
STEP_SUBJECT = "Step {receipt}: {verdict}"
REVERSES = "Reversed record {n}"
REASON = "Reason: {text}"
#: The key's name on the panel's line where the key is not trusted here.
UNTRUSTED_KEY = "a key not trusted here"
UNTRUSTED = (
    "Signed by a key this console does not trust to decide ({key_id}): the signature is sound, and the decision is "
    "not in force here."
)
NOT_HOLDING = "This decision record does not hold when checked: {check}: {detail}."
NOT_CHECKED = "Its signature couldn't be checked here: {detail}."
IN_FORCE = "In force: {said} (record {n})."
NONE_IN_FORCE = "No decision on this run is in force here."
#: The trail's fourth step, on a page that isn't sealed where the run has a record: the decision in force, or that none is.
STEP_4 = "{said} · signed · {key}"
STEP_4_NOT_IN_FORCE = "No decision in force: {n} record(s), none by a key trusted here"
#: The label the demo's key is shown by, as a decider.
DEMO_KEY = "demo key"

PASS, SIGNED_UNTRUSTED, NOT_RUN = "PASS", "SIGNED-UNTRUSTED", "NOT-RUN"
IN_FORCE_STATE, UNTRUSTED_STATE, BAD_STATE, NOT_CHECKED_STATE = "in-force", "untrusted", "bad", "not-checked"

CSS = """
.cp section.signed-decision{display:flex;align-items:center;justify-content:space-between;gap:10px 20px;flex-wrap:wrap;
  background:var(--surface);border:1px solid var(--line);border-left:4px solid var(--ink);border-radius:var(--r-card);
  padding:12px 16px;margin:0 0 14px}
.cp section.signed-decision[data-state=untrusted],.cp section.signed-decision[data-state=not-checked]{
  border-left-color:var(--ink-muted)}
.cp section.signed-decision[data-state=bad]{border-left-color:var(--bad-ink)}
.cp section.signed-decision p{margin:2px 0}
.cp section.signed-decision .sub{font-size:var(--fs-small);color:var(--ink-muted)}
.cp section.signed-decision a[data-next-run]{display:inline-block;padding:8px 14px;border-radius:var(--r-ctl);
  font-weight:600;text-decoration:none;background:var(--nav-bg);color:var(--nav-on-ink)}
"""


@dataclass(frozen=True)
class Made:
    """One decision record as the panel shows it, with what its check found.

    `state`: in force (every row passed: signed by a key trusted to decide), untrusted (sound, by a key not trusted
    here), bad (a row failed), or not checked (its signature couldn't be checked here). `why` says the failing or
    unchecked row, or the untrusted key; `key_id` is the signing key's id."""

    n: int
    said: str
    reason: str
    by: str
    key: str
    key_id: str
    at: str
    state: str
    why: str = ""


@dataclass(frozen=True)
class Reading:
    """A run's decision records, read and checked: every record in folder order, and the last one in force."""

    made: tuple[Made, ...]
    in_force: Made | None

    @property
    def last(self) -> Made:
        return self.made[-1]


def deciders(store) -> dict:
    """The keys this console trusts to decide, as onetrace-verify's reader takes them: {key_id: (label, verdicts)}.
    The one key the Settings card shows (`decisions.signing_key`), for every verdict; none where it shows none."""
    from onetrace_verify.decision_records import VERDICTS as ALL

    from onetrace_console import decisions

    key = decisions.signing_key(store)
    return {key.key_id: (key.label, frozenset(ALL))} if key is not None else {}


def _said(d) -> str:
    verdict = VERDICTS.get(d.verdict, d.verdict)
    if d.verdict == "reversed":
        #: The reader's own row names the record reversed ("reverses <n>.json").
        named = next((r["detail"] for r in d.rows if r["check"].endswith(": reverses") and r["outcome"] == PASS), "")
        m = re.fullmatch(r"reverses ([1-9][0-9]*)\.json", named)
        if m:
            return REVERSES.format(n=m.group(1))
    if d.subject.startswith("step "):
        return STEP_SUBJECT.format(receipt=d.subject[len("step ") :], verdict=verdict.lower())
    return verdict


def _state(d) -> tuple[str, str]:
    rows = list(d.rows)
    failed = next((r for r in rows if r["outcome"] not in (PASS, SIGNED_UNTRUSTED, NOT_RUN)), None)
    if failed is not None or not rows:
        row = failed or {"check": f"{d.path}: form", "detail": "not read"}
        return BAD_STATE, NOT_HOLDING.format(check=row["check"], detail=row["detail"])
    unchecked = next((r for r in rows if r["outcome"] == NOT_RUN), None)
    if unchecked is not None:
        return NOT_CHECKED_STATE, NOT_CHECKED.format(detail=unchecked["detail"])
    if any(r["outcome"] == SIGNED_UNTRUSTED for r in rows):
        return UNTRUSTED_STATE, UNTRUSTED.format(key_id=d.key_id)
    return IN_FORCE_STATE, ""


def read(run, store) -> Reading | None:
    """The run's decision records as `decisions.records` reads and checks them, each with what its check found; None
    where the run has none."""
    from onetrace_console import decisions

    got = decisions.records(store, run)
    if not got:
        return None
    key = decisions.signing_key(store)
    made = []
    for d in got:
        state, why = _state(d)
        trusted = state == IN_FORCE_STATE and key is not None and d.key_id == key.key_id
        made.append(
            Made(
                n=d.n,
                said=_said(d),
                reason=REASON.format(text=d.reason) if d.reason else "",
                by=d.decided_by,
                key=key.label.lower() if trusted and key is not None else UNTRUSTED_KEY,
                key_id=d.key_id,
                at=d.decided_at,
                state=state,
                why=why,
            )
        )
    in_force = next((m for m in reversed(made) if m.state == IN_FORCE_STATE), None)
    return Reading(made=tuple(made), in_force=in_force)


def next_run(run, store):
    """The run after this one in the Overview's attention order, or the first in it where this run is not there; None
    where no other run needs attention."""
    from onetrace_console import overview

    order = [r for _kind, r in overview.needs_attention(store)]
    keys = [r.key for r in order]
    if run.key in keys:
        at = keys.index(run.key)
        order = order[at + 1 :] + order[:at]
    return next((r for r in order if r.key != run.key), None)


def _chip(slug: str) -> str:
    from onetrace_console import chips

    return chips.chip(next(c for c in chips.CHIPS + chips.LADDER if c.slug == slug))


#: Each state's chip but in force: in force, the Demo key chip for the demo key, none for another trusted key.
_STATE_CHIP = {UNTRUSTED_STATE: "key-not-trusted", BAD_STATE: "contradicts", NOT_CHECKED_STATE: "couldnt-check"}


def panel(reading: Reading, run, store) -> str:
    """The panel: the last record's line with its key's chip, its reason, the rule, what its check found and what is
    in force where it is not in force itself, and the link to the next run that needs attention."""
    made = reading.last
    if made.state == IN_FORCE_STATE:
        chip = _chip("demo-key") if made.key == DEMO_KEY else ""
    else:
        chip = _chip(_STATE_CHIP[made.state])
    line = (
        " · ".join(escape(p) for p in (made.said, f"by {made.by}", made.key))
        + f' · <time datetime="{escape(made.at, quote=True)}">{escape(made.at)}</time>'
    )
    extra = f'<p class="sub" data-decision="reason">{escape(made.reason)}</p>' if made.reason else ""
    extra += f'<p class="sub">{escape(SIGNED_LINE)}</p>'
    if made.state != IN_FORCE_STATE:
        other = reading.in_force
        now = IN_FORCE.format(said=other.said, n=other.n) if other is not None else NONE_IN_FORCE
        extra += (
            f'<p class="sub" data-decision="check">{escape(made.why)}</p>'
            f'<p class="sub" data-decision="in-force">{escape(now)}</p>'
        )
    following = next_run(run, store)
    nxt = (
        f'<p><a href="../{escape(following.key, quote=True)}/{PAGE}" data-next-run>{escape(NEXT)}</a></p>'
        if following is not None
        else ""
    )
    return (
        f'<section class="signed-decision" id="{SECTION}" data-section="{SECTION}" data-state="{made.state}" '
        f'data-record="{made.n}"><div><p>{chip} <strong>{line}</strong></p>{extra}</div>{nxt}</section>'
    )


def with_panel(page: str, run, store) -> str:
    """The run's page with the panel straight under its trail, where the run has a decision record; as it was
    otherwise."""
    start = page.find('<nav class="trail"')
    reading = read(run, store) if start >= 0 else None
    if reading is None:
        return page
    at = page.find("</nav>", start) + len("</nav>")
    return page[:at] + panel(reading, run, store) + page[at:]


def step_4(run, store, *, sealed: bool) -> str:
    """The trail's fourth step's status line: the way to the run's Decide page; on a page that isn't sealed, where the
    run has a decision record, first the last decision in force (or that none is), linked to the panel. A sealed page,
    fixed at sealing, says no decision: the decision may be made or changed after it."""
    from onetrace_console import decisions, trail

    go = f'<a href="{decisions.PAGE}">{escape(trail.DECIDE)}</a>'
    reading = None if sealed else read(run, store)
    if reading is None:
        return go
    made = reading.in_force
    said = (
        STEP_4.format(said=made.said, key=made.key)
        if made is not None
        else STEP_4_NOT_IN_FORCE.format(n=len(reading.made))
    )
    return f'<a href="{PAGE}#{SECTION}">{escape(said)}</a> · {go}'
