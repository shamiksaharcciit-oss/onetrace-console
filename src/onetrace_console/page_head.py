"""A console page's head and foot as the screens draw them: an eyebrow over the title, in small capitals with the
sidebar's icon for the page's place (`frame.ICONS`), and the line under the page that says what the record can show.
"""

from __future__ import annotations

from onetrace_console.words import escape

#: Under a page that reads the record: what it can and can't show.
TRUTH = "The record shows what was verified and evaluated at the time, not what was ultimately true."


def eyebrow(word: str, icon: str) -> str:
    """`word` over a page's title, with the icon of the sidebar item named `icon`."""
    return f'<p class="eyebrow" data-eyebrow="{escape(icon.lower(), quote=True)}">{escape(word)}</p>'


def truth() -> str:
    return f'<p class="note" data-section="truth">{escape(TRUTH)}</p>'


def _icon(name: str) -> str:
    url = f"/static/icons/{name}.svg"
    return (
        f".cp p.eyebrow[data-eyebrow={name}]::before{{-webkit-mask:url({url}) center/contain no-repeat;"
        f"mask:url({url}) center/contain no-repeat}}\n"
    )


def _css() -> str:
    from onetrace_console.frame import ICONS

    return (
        ".cp>p.eyebrow[data-eyebrow]{display:flex;align-items:center;gap:6px;margin:0 0 4px;font-size:var(--fs-small);\n"
        "  font-weight:600;letter-spacing:.06em;text-transform:uppercase;color:var(--ink-muted);background:var(--page)}\n"
        '.cp>p.eyebrow[data-eyebrow]::before{content:"";width:14px;height:14px;background:currentColor}\n'
        ".cp>p.sub[data-section=what]{font-size:var(--fs-small);color:var(--ink-muted);background:var(--page)}\n"
        ".cp>p.note[data-section=truth]{font-size:var(--fs-small);color:var(--ink-muted);background:var(--page)}\n"
        + "".join(_icon(name) for name in ICONS.values())
    )
