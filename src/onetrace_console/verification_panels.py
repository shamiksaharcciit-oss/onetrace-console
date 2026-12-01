"""Proof's "What was checked and what was not", as screen 10 draws it: "What verification does, and does not,
establish", in two panels, "Supports" and "Does not", from the page's own rows.

The rows are the page's, moved as drawn: the checked rows into "Supports", the not-checked ones into "Does not". Only
where every checked row holds: a row that failed is not something the verification supports, so a record whose
checks don't all hold keeps the section as it was drawn. Drawn before the seal, so the fingerprint covers it.
"""

from __future__ import annotations

import re

from onetrace_console.words import escape

HEAD = "What verification does, and does not, establish"
SUPPORTS = "Supports"
DOES_NOT = "Does not"

CSS = """
.shell .page section[data-section=checked]>.vpanels{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));
  gap:12px;margin:8px 0 12px}
.shell .page .vpanel{padding:12px 14px;border-radius:var(--r-card);border:1px solid var(--line)}
.shell .page .vpanel>h3{margin:0 0 6px;font-size:var(--fs-body)}
.shell .page .vpanel[data-panel=supports]{background:var(--ok-bg);color:var(--ok-ink)}
.shell .page .vpanel[data-panel=does-not]{background:var(--neu-bg);color:var(--neu-ink)}
.shell .page p.limit[data-section=limit]{display:flex;align-items:baseline;gap:6px;font-style:normal;
  font-size:var(--fs-small);color:var(--ink-muted);background:var(--page)}
.shell .page p.limit[data-section=limit]::before{content:"i";display:inline-block;min-width:1.3em;height:1.3em;
  line-height:1.3em;text-align:center;border-radius:50%;border:1px solid var(--line-strong);font-weight:600;
  color:var(--ink-muted);background:var(--surface)}
"""


def _list(section: str, heading: str) -> re.Match[str] | None:
    return re.search(r"<h3>" + re.escape(escape(heading)) + r'</h3>(<ul class="plain">.*?</ul>)', section, re.S)


def with_panels(page: str) -> str:
    """`page`, a run's Proof, with its checked section drawn as the two panels; as it is where it has no such
    section, or where a checked row does not hold."""
    from onetrace_console.sealed import _element
    from onetrace_console.viewer.sentences import template

    m = re.search(r'<section data-section="checked"><h2>[^<]*</h2>', page)
    if m is None:
        return page
    end = _element(page, m.start(), "section")
    section = page[m.start() : end]
    checked = _list(section, template("section.checked_list"))
    unchecked = _list(section, template("section.not_checked_list"))
    if checked is None or unchecked is None or checked.end() > unchecked.start():
        return page
    rows = re.findall(r'<li data-state="([^"]+)"', checked.group(1))
    if not rows or any(state != "pass" for state in rows):
        return page
    panels = (
        '<div class="vpanels">'
        f'<div class="vpanel" data-panel="supports"><h3>{escape(SUPPORTS)}</h3>{checked.group(1)}</div>'
        f'<div class="vpanel" data-panel="does-not"><h3>{escape(DOES_NOT)}</h3>{unchecked.group(1)}</div></div>'
    )
    drawn = (
        f'<section data-section="checked"><h2>{escape(HEAD)}</h2>'
        + section[m.end() : checked.start()]
        + panels
        + section[unchecked.end() :]
    )
    return page[: m.start()] + drawn + page[end:]
