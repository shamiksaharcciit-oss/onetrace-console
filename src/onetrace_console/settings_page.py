"""Settings, the page (`/settings.html`): the gear's four rows, each with its state as the gear gives it and a link to
its own page (`settings_menu.rows`). The gear stays; its menu links here at its foot.

On a public console nothing here is offered: each row says so, in words of its own, never an "off" state, and links
nowhere.
"""

from __future__ import annotations

from onetrace_console import chips
from onetrace_console.words import escape

PATH = "/settings.html"
TITLE = "Settings"
LEAD = "What this console has switched on."
#: Each setting's card on a local console: its title, one line on what it does, and its button's words, off and on.
CARDS = {
    "explain": (
        "Explain",
        "Choose what it sees, then turn it on. Readings are labelled and kept apart from the record.",
        ("Set up Explain", "Explain's settings"),
    ),
    "neighbours": ("Neighbours by input", "Finds runs given the same recorded inputs.", None),
    "tokenizers": ("Tokenizers", "Tokenizers kept by this console for model steps that ask for one.", None),
    "forwarding": (
        "Forwarding traces",
        "Send traces to a destination you add.",
        ("Add a destination", "Its destinations"),
    ),
}
#: Where a card draws no button, its page is still a link away.
OPEN_PAGE = "Open its page"
#: A public console's rows: what each is, and that it isn't offered here.
PUBLIC_ROWS = (
    ("explain", "Explain"),
    ("neighbours", "Neighbours"),
    ("tokenizers", "Tokenizers"),
    ("forwarding", "Forwarding"),
)
NOT_OFFERED = "not offered on a public console"
PUBLIC_LEAD = "This is a public demo: its settings are fixed, and none of them is offered here."
NOT_IN_EXPORT = "not offered in a static export"
EXPORT_LEAD = "This is a static export: its pages are files, and the console that made it keeps its settings."


def body(store, *, public: bool, export: bool = False) -> str:
    from onetrace_console import settings_menu

    if public or export:
        said = NOT_IN_EXPORT if export else NOT_OFFERED
        items = "".join(
            f'<li data-setting="{feature}" data-state="not-offered">{escape(name)}: {escape(said)}</li>'
            for feature, name in PUBLIC_ROWS
        )
        lead = EXPORT_LEAD if export else PUBLIC_LEAD
    else:
        from onetrace_console import decisions

        cards = [_card(r) for r in settings_menu.rows(store)]
        #: The signing key's card second, after Explain's, as the mockup orders them: the key that signs this
        #: console's decisions (`decisions`).
        if store is not None:
            cards.insert(1, decisions.settings_card(store))
        items = "".join(cards)
        lead = LEAD
    from onetrace_console import page_head

    return (
        f'<div class="cp" data-view="settings">{page_head.eyebrow(TITLE, "Settings")}<h1>{escape(TITLE)}</h1>'
        f'<p class="sub" data-section="settings-lead">{escape(lead)}</p>'
        f'<section data-section="settings"><ul class="plain{"" if public or export else " setting-cards"}">{items}</ul>'
        f"</section>{page_head.truth()}</div>"
    )


def _card(r) -> str:
    """A setting's card: its title, its state as a chip (the gear's words for it, after the setting's name), what it
    does, and a button to its page."""
    title, line, buttons = CARDS[r.feature]
    state = r.words.split(": ", 1)[1] if ": " in r.words else r.words
    state = state[:1].upper() + state[1:]
    href = escape(r.href, quote=True)
    if buttons is None:
        action = f'<a class="btn-secondary" href="{href}">{escape(OPEN_PAGE)}</a>'
    else:
        action = f'<a class="btn-primary" href="{href}">{escape(buttons[0] if r.state == "off" else buttons[1])}</a>'
    return (
        f'<li class="setting-card" data-setting="{r.feature}" data-state="{r.state}">'
        f'<div class="card-top"><h2>{escape(title)}</h2>{chips.label(state, attrs=" data-setting-state")}</div>'
        f'<p>{escape(line)}</p><p class="action">{action}</p></li>'
    )


#: The cards: two to a row where they fit, each with its title and chip on one line.
CSS = """
.cp ul.setting-cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:16px;margin:16px 0}
.cp ul.setting-cards>li.setting-card{margin:0;padding:16px;border:1px solid var(--line);border-radius:var(--r-card);
  background:var(--surface);color:var(--ink)}
.cp li.setting-card .card-top{display:flex;justify-content:space-between;align-items:center;gap:8px}
.cp li.setting-card h2{margin:0;font-size:var(--fs-body)}
.cp li.setting-card p{margin:8px 0 0}
"""


def render(store, *, public: bool = False, export: bool = False) -> str:
    from onetrace_console.render import _document

    return _document(TITLE, body(store, public=public, export=export))
