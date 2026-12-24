"""The run's Investigate page's AI reading card, as screen 03 draws it: apart from the record, saying whether Explain is
set up, and on a local console the way to it; and, where the comparison the page names has an explanation the console
shows (on a public console, only those its build kept), the reading itself (screen 13).

On a public console Explain is never set up, and a static export has no console to answer it: there the card says
so, in the words the comparison page already uses, and offers nothing. On a local console it says the state the Settings page shows (`settings_menu.explain_row`) and links to
Explain's page with that page's own words (`settings_page.CARDS`). It reads nothing of the record and sends nothing.

The reading is the comparison page's own explanation (`explain.explanations`), never a second one: its model, the AI
line, its claims in their kinds' order, and a foot saying it is never used in the finding or a decision, with the kinds
of item it read, from the packet the command printed when it prepared what it sent (`explain._packet_kinds`). Nothing
else on the page reads it, and drawing it runs no command.
"""

from __future__ import annotations

from onetrace_console import chips
from onetrace_console.words import escape

TAG = "AI reading · not part of the record"
#: A public console's chip: Explain is never set up there.
NOT_SET_UP = "Explain: not set up"
#: Before a model is picked, on a local console.
OFF_LINE = "Off until you pick a model. Nothing is sent without a click."
#: The reading's model, and its foot.
MODEL = "Explain: {model}"
FOOT = "AI-generated from the fields below, and never used in the finding or in a decision."
FIELDS = "Fields it read: {kinds}."
#: Where the console kept no prepared packet for the reading (a press of one step, or a build's kept reading).
FIELDS_NOT_KEPT = "Fields it read: not kept by this console for this reading."
#: The way to the reading's checks and record: the comparison page's own panel.
ON_THE_COMPARISON = "Its checks and record, on the comparison"

CSS = """
.cp section.ai-card{margin:0 0 16px;padding:14px 16px;border:1px dashed var(--accent);border-radius:var(--r-card);
  background:var(--surface);color:var(--ink)}
.cp section.ai-card .card-tag{margin:0;font-size:var(--fs-small);font-weight:600;letter-spacing:.06em;
  text-transform:uppercase;color:var(--accent);background:var(--surface)}
.cp section.ai-card p{margin:8px 0 0}
.cp section.ai-card ul[data-ai=claims]{margin:8px 0 0;padding-left:18px}
.cp section.ai-card [data-ai=foot]{font-size:var(--fs-small);color:var(--ink-muted)}
"""


def reading(store, comparison, *, public: bool) -> tuple[dict, list[str]] | None:
    """The newest explanation of `comparison` the console shows, and the kinds of item its prepared packet held (none
    where no packet was kept); None where there is none, or the page is drawn for a static export."""
    from onetrace_console import explain

    if comparison is None or explain._NO_PRESSES.get():
        return None
    shown = explain.explanations(store, comparison.key)
    if public:
        held = explain.kept_record(store) or {}
        mine = {k.get("record") for k in held.get("kept", []) if k.get("comparison") == comparison.key}
        shown = [e for e in shown if e.get("record") in mine]
    if not shown:
        return None
    e = explain.withheld_claims(shown[0], comparison, store)
    return e, _kinds_read(store, comparison.key, str(e.get("record", "")))


def _kinds_read(store, key: str, record: str) -> list[str]:
    """The kinds in the packet the command prepared before the press that recorded `record`: the latest prepare before
    it that ended well. None where no such press is kept."""
    from onetrace_console import explain

    tried = explain.attempts(store, key)
    sent = next(
        (
            int(a["n"])
            for a in tried
            for ln in a.get("stdout", "").splitlines()
            if ln.startswith("recorded: ")
            and ln[len("recorded: ") :].strip().replace("\\", "/").rsplit("/", 1)[-1] == record
        ),
        None,
    )
    if sent is None:
        return []
    prepared = [a for a in tried if a.get("kind") == "prepare" and a.get("exit") == "0" and int(a["n"]) < sent]
    return explain._packet_kinds(prepared[-1]) if prepared else []


def _reading_html(comparison, e: dict, kinds: list[str], up: str) -> str:
    from onetrace_console.explain import AI_LINE, ALL_DROPPED, KIND_ORDER, KIND_WORDS

    claims = e.get("claims") or []
    items = "".join(
        f'<li data-claim="{escape(kind)}"><span class="ai-kind">{escape(KIND_WORDS[kind])}</span>: '
        f"{escape(str(c.get('text', '')))}</li>"
        for kind in KIND_ORDER
        for c in claims
        if c.get("kind") == kind
    )
    body = f'<ul data-ai="claims">{items}</ul>' if items else f'<p data-ai="claims">{escape(ALL_DROPPED)}</p>'
    fields = FIELDS.format(kinds=" · ".join(kinds)) if kinds else FIELDS_NOT_KEPT
    return (
        f'<p data-ai="model">{escape(MODEL.format(model=e.get("model", "")))}</p>'
        f'<p data-ai="line"><span class="ai">{escape(AI_LINE)}</span></p>'
        + body
        + f'<p data-ai="foot">{escape(FOOT)} {escape(fields)}</p>'
        f'<p data-ai="action"><a href="{up}diff/{escape(comparison.key)}.html#explain">'
        f"{escape(ON_THE_COMPARISON)}</a></p>"
    )


def html(store, *, public: bool, comparison=None, up: str = "../../") -> str:
    from onetrace_console.explain import _NO_PRESSES, NOT_SET_UP_DEMO

    head = f'<section class="ai-card" data-section="ai-card"><p class="card-tag">{escape(TAG)}</p>'
    got = reading(store, comparison, public=public)
    if got is not None:
        return head + _reading_html(comparison, *got, up) + "</section>"
    if public or _NO_PRESSES.get():
        return (
            head + "<p>" + chips.label(NOT_SET_UP, attrs=' data-ai="state"') + "</p>"
            f'<p data-ai="line">{escape(NOT_SET_UP_DEMO)}</p></section>'
        )
    from onetrace_console.settings_menu import explain_row
    from onetrace_console.settings_page import CARDS, OPEN_PAGE

    row = explain_row(store)
    _title, line, offered = CARDS["explain"]
    buttons = offered or (OPEN_PAGE, OPEN_PAGE)
    said = OFF_LINE if row.state == "off" else line
    words = buttons[0] if row.state == "off" else buttons[1]
    return (
        head + "<p>" + chips.label(row.words, attrs=' data-ai="state"') + "</p>"
        f'<p data-ai="line">{escape(said)}</p>'
        f'<p data-ai="action"><a class="btn-secondary" href="{escape(row.href, quote=True)}">{escape(words)}</a></p>'
        "</section>"
    )
