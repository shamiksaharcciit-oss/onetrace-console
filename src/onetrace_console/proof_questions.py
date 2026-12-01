"""A run's Proof page opens on four questions, each a card answered from what the run's own answers say, and linked to
the part of the run's pages that answers it; then, for a run stopped at a step by its own rule, how it was stopped.

- Integrity: the record's state in its integrity line's words (`records.LABEL`).
- Who signed: "Demo key" where the run is signed with the demo key and this console's own check checked it (its line
  the demo key's own, `finding_card.DEMO_KEY_LINE`); otherwise the signature rung's words.
- When: the anchoring rung's words; where it is not anchored, the run page's own line on what that means.
- Outcome: "Refused at <step>" and the reason its receipt records, for a stopped run (`overview.declined`); otherwise
  its last step and the outcome class that step's receipt records.
"""

from __future__ import annotations

import re

from onetrace_console.words import escape

LABELS = {"integrity": "Integrity", "signed": "Who signed", "when": "When", "outcome": "Outcome"}
DEMO_KEY = "Demo key"
LINKS = {
    "integrity": "case.html#integrity",
    "signed": "receipt.html#pills",
    "when": "receipt.html#pills",
    "outcome": "case.html#timeline",
}


def _after_label(line: str) -> str:
    """`line` less its leading "<label>: ", its first word capitalised."""
    rest = line.split(": ", 1)[-1]
    return rest[:1].upper() + rest[1:]


def answers(run, store) -> dict[str, tuple[str, str]]:
    """{question: (its answer, its line)}, each read from the run's own answers."""
    from onetrace_console import finding_card, pages, records
    from onetrace_console.overview import declined
    from onetrace_console.stage_pages import _stage_name, _steps
    from onetrace_console.viewer.sentences import template
    from onetrace_console.views import RUN_PLAIN_NOT_ANCHORED

    got = pages.run_answers(run, store)
    out = {"integrity": (records.LABEL[records.state(run, store)], "")}
    if finding_card._signed_demo(run, store) == finding_card.CHECKED_HERE:
        out["signed"] = (DEMO_KEY, finding_card.DEMO_KEY_LINE)
    else:
        out["signed"] = (template("rung.state." + got["signed"].replace("-", "_")), "")
    anchored = got["anchored"]
    out["when"] = (
        template("rung.state." + anchored.replace("-", "_")),
        #: The run page's own line, less the "Not anchored: " the card's answer already says.
        _after_label(RUN_PLAIN_NOT_ANCHORED) if anchored == "not-anchored" else "",
    )
    stop = declined(run)
    if stop is not None:
        from onetrace_console.viewer.model import name_shown

        out["outcome"] = (template("declined.chip").format(stage=name_shown(stop["stage"])), stop["reason"])
    else:
        steps = _steps(run, store)
        last = steps[-1]["receipt"] if steps else {}
        oc = last.get("outcome") if isinstance(last.get("outcome"), dict) else {}
        said = str(oc.get("class", "")) if oc else ""
        out["outcome"] = (f"{_stage_name(last)}: {said}" if steps and said else template("rung.state.not_checked"), "")
    return out


def html(run, store) -> str:
    """The four cards, then how the run was stopped where it was."""
    from onetrace_console import stopped

    got = answers(run, store)
    cards = "".join(
        f'<a class="question" data-question="{k}" href="{LINKS[k]}"><p class="q-label">{escape(LABELS[k])}</p>'
        f'<p class="q-value">{escape(got[k][0])}</p>'
        + (f'<p class="q-line">{escape(got[k][1])}</p>' if got[k][1] else "")
        + "</a>"
        for k in LABELS
    )
    return f'<section class="questions" data-section="questions">{cards}</section>' + stopped.html(run, store)


def with_questions(page: str, run, store) -> str:
    """`page`, a run's Proof, with the questions under its view's tabs (under its head where it has none)."""
    from onetrace_console.sealed import _element

    for pattern in (r'<(\w+)\b[^>]*data-section="views"', r'<(section) data-section="run-head"'):
        m = re.search(pattern, page)
        if m:
            end = _element(page, m.start(), m.group(1))
            return page[:end] + html(run, store) + page[end:]
    return page


#: Four cards across, two on a tablet, one on a phone; "How it was stopped" a card of its own under them.
CSS = """
.shell .page>section.questions{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;background:none;
  border:0;padding:0;margin:0 0 16px}
.shell .page a.question{display:flex;flex-direction:column;gap:4px;background:var(--surface);border:1px solid var(--line);
  border-radius:var(--r-card);padding:14px 16px;text-decoration:none;color:var(--ink);overflow-wrap:anywhere}
.shell .page a.question p{margin:0}
.shell .page a.question .q-label{font-size:var(--fs-small);letter-spacing:.06em;text-transform:uppercase;
  color:var(--ink-muted);background:var(--surface)}
.shell .page a.question .q-value{font-weight:600;color:var(--ink);background:var(--surface)}
.shell .page a.question .q-line{font-size:var(--fs-small);color:var(--ink-muted);background:var(--surface)}
.shell .page aside.stopped{background:var(--surface);border:1px solid var(--line);border-radius:var(--r-card);
  padding:14px 18px;margin:0 0 16px;font-size:var(--fs-small);overflow-wrap:anywhere}
.shell .page aside.stopped h2{font-size:var(--fs-small);letter-spacing:.06em;text-transform:uppercase;
  color:var(--ink-muted);background:var(--surface)}
@media (max-width:900px){.shell .page>section.questions{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media (max-width:600px){.shell .page>section.questions{grid-template-columns:minmax(0,1fr)}}
"""
