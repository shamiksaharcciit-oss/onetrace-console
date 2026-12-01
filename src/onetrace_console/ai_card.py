"""The run's Investigate page's AI reading card, as screen 03 draws it: apart from the record, saying whether Explain is
set up, and on a local console the way to it.

On a public console Explain is never set up, and a static export has no console to answer it: there the card says
so, in the words the comparison page already uses, and offers nothing. On a local console it says the state the Settings page shows (`settings_menu.explain_row`) and links to
Explain's page with that page's own words (`settings_page.CARDS`). It reads nothing of the record and sends nothing.
"""

from __future__ import annotations

from onetrace_console.words import escape

TAG = "AI reading · not part of the record"
#: A public console's chip: Explain is never set up there.
NOT_SET_UP = "Explain: not set up"
#: Before a model is picked, on a local console.
OFF_LINE = "Off until you pick a model. Nothing is sent without a click."

CSS = """
.cp section.ai-card{margin:0 0 16px;padding:14px 16px;border:1px dashed var(--accent);border-radius:var(--r-card);
  background:var(--surface);color:var(--ink)}
.cp section.ai-card .card-tag{margin:0;font-size:var(--fs-small);font-weight:600;letter-spacing:.06em;
  text-transform:uppercase;color:var(--accent);background:var(--surface)}
.cp section.ai-card p{margin:8px 0 0}
"""


def html(store, *, public: bool) -> str:
    from onetrace_console.explain import _NO_PRESSES, NOT_SET_UP_DEMO

    head = f'<section class="ai-card" data-section="ai-card"><p class="card-tag">{escape(TAG)}</p>'
    if public or _NO_PRESSES.get():
        return (
            head + f'<p><span class="pill neu" data-ai="state">{escape(NOT_SET_UP)}</span></p>'
            f'<p data-ai="line">{escape(NOT_SET_UP_DEMO)}</p></section>'
        )
    from onetrace_console.settings_menu import explain_row
    from onetrace_console.settings_page import CARDS, OPEN_PAGE, STATE_TONE

    row = explain_row(store)
    _title, line, offered = CARDS["explain"]
    buttons = offered or (OPEN_PAGE, OPEN_PAGE)
    said = OFF_LINE if row.state == "off" else line
    words = buttons[0] if row.state == "off" else buttons[1]
    return (
        head
        + f'<p><span class="pill {STATE_TONE.get(row.state, "neu")}" data-ai="state">{escape(row.words)}</span></p>'
        f'<p data-ai="line">{escape(said)}</p>'
        f'<p data-ai="action"><a class="btn-secondary" href="{escape(row.href, quote=True)}">{escape(words)}</a></p>'
        "</section>"
    )
