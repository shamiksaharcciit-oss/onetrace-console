"""Settings, the page (`/settings.html`): the gear's four rows, each with its state as the gear gives it and a link to
its own page (`settings_menu.rows`). The gear stays; its menu links here at its foot.

On a public console nothing here is offered: each row says so, in words of its own, never an "off" state, and links
nowhere.
"""

from __future__ import annotations

from onetrace_console.words import escape

PATH = "/settings.html"
TITLE = "Settings"
LEAD = "What this console has set up, each linking to its own page."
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
        items = "".join(
            f'<li data-setting="{r.feature}" data-state="{r.state}"><a href="{escape(r.href, quote=True)}">'
            f"{escape(r.words)}</a></li>"
            for r in settings_menu.rows(store)
        )
        lead = LEAD
    return (
        f'<div class="cp" data-view="settings"><h1>{escape(TITLE)}</h1><p data-section="settings-lead">{escape(lead)}</p>'
        f'<section data-section="settings"><ul class="plain">{items}</ul></section></div>'
    )


def render(store, *, public: bool = False, export: bool = False) -> str:
    from onetrace_console.render import _document

    return _document(TITLE, body(store, public=public, export=export))
