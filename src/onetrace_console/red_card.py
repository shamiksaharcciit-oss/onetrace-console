"""A run whose record does not hold up, on its "What changed" view, as screen 29 draws it: a red finding card, then
"What the evidence establishes" as its table, its heading said once (the table's scroll label, which names its
region at any width, is not shown under it).

The card says it in one paragraph, its integrity line with its link to Proof, and quotes each failing row the run's
incidents hold, in the report's own words (`incidents.Incident.quoted`), with its rule. The table is Proof's own, its
rows in its order: each rung said of the record itself as Proof states it; each rung read from the record's contents
says it is not shown, as this view withholds what it reads from the contents (`views.split`). Drawn before the seal.

One red card: the view's integrity line, which stood above the card as a red banner, is drawn inside it under the
headline, its words and its link to Proof kept, so nothing red stands above the card.
"""

from __future__ import annotations

import re

from onetrace_console.words import escape

TAG = "Finding from the record · no comparison · no AI summary"
HEADLINE = "This record does not hold up."
#: The rungs said of the record itself, not read from its contents.
SAID_OF_RECORD = ("records-agree", "signed", "anchored")
NOT_SHOWN = "Not shown: the record does not hold up"

CSS = """
.cp section.finding-card.red,.shell .page section.finding-card.red{margin:0 0 16px;padding:14px 16px;
  border:1px solid var(--bad-ink);border-radius:var(--r-card);background:var(--surface);color:var(--ink)}
.shell .page section.finding-card.red .card-tag{margin:0;font-size:var(--fs-small);font-weight:600;letter-spacing:.06em;
  text-transform:uppercase;color:var(--bad-ink);background:var(--surface)}
.shell .page section.finding-card.red .headline{margin:6px 0;font-size:var(--fs-h1);font-weight:600;color:var(--ink);
  background:var(--surface)}
:is(.cp,.shell .page) section.finding-card.red p[data-scroll-label=red-evidence]{display:none}
:is(.cp,.shell .page) section.finding-card.red [data-section=integrity]{margin:0 0 8px;padding:0;border:0;
  border-radius:0;background:none;color:var(--ink);font-weight:400}
.shell .page section.finding-card.red .finding-quote>pre{margin:10px 0 0;padding:8px 10px;white-space:pre-wrap;
  overflow-wrap:anywhere;border-radius:var(--r-ctl);font-size:var(--fs-small);color:var(--nav-on-ink);
  background:var(--nav-bg)}
"""


def _withheld_row(row: re.Match[str]) -> str:
    key, label = row.group(1), row.group(3)
    return f'<tr data-evidence="{key}" data-state="not-shown"><td>{label}</td><td><span>{escape(NOT_SHOWN)}</span></td></tr>'


def _table(proof: str) -> str:
    """Proof's evidence table, each rung read from the record's contents said not to be shown."""
    from onetrace_console.sealed import _element

    m = re.search(r'<section data-section="ladder"', proof)
    if m is None:
        return ""
    ladder = proof[m.start() : _element(proof, m.start(), "section")]
    row = re.compile(r'<tr data-rung="([^"]+)" data-state="([^"]+)"><td>(.*?)</td><td>.*?</td></tr>', re.S)
    table = row.sub(
        lambda r: (
            r.group(0).replace("<tr data-rung=", "<tr data-evidence=", 1)
            if r.group(1) in SAID_OF_RECORD
            else _withheld_row(r)
        ),
        ladder,
    )
    #: Its own names, inside the card: Proof's ladder is still the only one on the run's pages (`views.split`).
    return (
        table.replace('<section data-section="ladder"', '<section data-section="red-evidence"', 1)
        .replace('data-scroll-label="ladder"', 'data-scroll-label="red-evidence"', 1)
        .replace('data-scroll="ladder"', 'data-scroll="red-evidence"', 1)
    )


def with_card(what: str, proof: str, state: str, raised) -> str:
    """`what`, a run's "What changed" view, with the card and the table where its integrity line was, that line inside
    the card under its headline, where its record does not hold up; as it is otherwise."""
    if state != "no" or 'data-section="red-finding"' in what:
        return what
    at = re.search(r'<p data-section="integrity"[^>]*>.*?</p>', what, re.S)
    if at is None:
        return what
    from onetrace_console.incident_pages import _quoted

    #: As the incident's own card quotes it: the report's rows, or its whole output capped where the rows broke apart.
    quoted = "".join(
        f'<div class="finding-quote" data-rule="{escape(i.rule, quote=True)}">{_quoted(i)}</div>'
        for i in raised
        if i.rule == "I-CONTRADICTS"
    )
    card = (
        '<section class="finding-card red" data-section="red-finding">'
        f'<p class="card-tag">{escape(TAG)}</p><p class="headline">{escape(HEADLINE)}</p>'
        f"{at.group(0)}{quoted}{_table(proof)}</section>"
    )
    return what[: at.start()] + card + what[at.end() :]
