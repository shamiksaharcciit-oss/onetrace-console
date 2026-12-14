"""The chip glossary, the page (`glossary.html`): what each chip means, one row per chip of `chips.CHIPS` in its
order, and the six colours under them. Drawn ahead with the other pages; it reads no record.
"""

from __future__ import annotations

from onetrace_console import chips
from onetrace_console import held as holding
from onetrace_console.words import escape, generated_footer

PAGE = "glossary.html"
TITLE = "Chip glossary"
HEADING = "What each chip means"
LEAD = "Every verdict on every page uses one of these, with the same word, icon and colour."
LEGEND = "Colours"
#: The sections after the verdicts: each word a chip may also carry, with its colour and what it says.
MARKS_HEADING = "A comparison's marks"
MARKS_LEAD = "A step in a comparison carries one of these; the step is named beside the chip, never in it."
LADDER_HEADING = "Answers on the evidence ladder"
LADDER_LEAD = (
    "Each line answers its own question in its own words, in its kind's colour. A Yes answers its own question; it is "
    "never Records agree for another."
)
VERIFIER_HEADING = "The verifier's row words"
VERIFIER_LEAD = "The verifier's own words for its rows, in sentence case: never read as a verdict of the record."
INK = "Buttons and links are dark ink, never a verdict colour. The dark panel is used only for the next action."


def _shown() -> tuple[chips.Chip, ...]:
    """The chips the page draws: the table's, all of them, but for a state held in this build (`held.RULE_BROKEN`)."""
    return tuple(c for c in chips.CHIPS if c.slug != "rule-broken" or holding.RULE_BROKEN)


def _section(key: str, heading: str, lead: str, rows) -> str:
    """One of the word sections: its heading and lead, and a row per word, its chip and what it says."""
    body = "".join(f'<tr data-chip="{c.slug}"><td>{chips.chip(c)}</td><td>{escape(c.meaning)}</td></tr>' for c in rows)
    return (
        f'<section data-section="glossary-{key}"><h2>{escape(heading)}</h2><p class="sub">{escape(lead)}</p>'
        f'<table class="glossary"><thead><tr><th scope="col">Chip</th><th scope="col">Meaning</th></tr></thead>'
        f"<tbody>{body}</tbody></table></section>"
    )


def body(generated_at: str | None = None) -> str:
    from onetrace_console import page_head

    rows = "".join(
        f'<tr data-chip="{c.slug}"><td>{chips.chip(c)}</td><td>{escape(c.meaning)}</td></tr>' for c in _shown()
    )
    legend = "".join(
        f'<li><span class="swatch" data-colour="{c}">{escape(words)}</span></li>' for c, words in chips.COLOURS.items()
    )
    #: A chip that shares its colour with another meaning has an entry of its own: its icon, its word and what it says.
    legend += "".join(
        f'<li data-legend="{slug}">{chips.chip(chips.BY_SLUG[slug])} {escape(words)}</li>'
        for slug, words in chips.OWN_LEGEND.items()
        if slug != "rule-broken" or holding.RULE_BROKEN
    )
    return (
        f'<div class="cp" data-view="glossary">{page_head.eyebrow(TITLE, "glossary")}<h1>{escape(HEADING)}</h1>'
        f'<p class="sub" data-section="glossary-lead">{escape(LEAD)}</p>'
        f'<section data-section="glossary"><table class="glossary"><thead><tr><th scope="col">Chip</th>'
        f'<th scope="col">Meaning</th></tr></thead><tbody>{rows}</tbody></table></section>'
        + _section("marks", MARKS_HEADING, MARKS_LEAD, tuple(chips.BY_SLUG[s] for s in chips.MARK_ORDER))
        + _section("ladder", LADDER_HEADING, LADDER_LEAD, chips.LADDER)
        + _section("verifier", VERIFIER_HEADING, VERIFIER_LEAD, chips.VERIFIER)
        + f'<section data-section="colours"><h2>{escape(LEGEND)}</h2><ul class="plain chip-legend">{legend}</ul>'
        f"<p>{escape(INK)}</p></section>{page_head.truth()}"
        f"{generated_footer(generated_at) if generated_at else ''}</div>"
    )


#: The table and the legend, as the glossary screen draws them.
CSS = """
.cp table.glossary{width:100%;border-collapse:collapse;background:var(--surface);border:1px solid var(--line);
  border-radius:var(--r-card);margin:16px 0}
.cp table.glossary :is(th,td){text-align:left;padding:10px 16px;border-top:1px solid var(--line-soft)}
.cp table.glossary th{font-size:var(--fs-small);letter-spacing:.06em;text-transform:uppercase;color:var(--ink-muted);
  background:var(--surface)}
.cp table.glossary td{color:var(--ink);background:var(--surface)}
.cp table.glossary td:first-child{width:32%}
.cp section[data-section=colours]{background:var(--surface);border:1px solid var(--line);border-radius:var(--r-card);
  padding:16px;margin:16px 0}
.cp section[data-section=colours] h2{margin:0 0 8px;font-size:var(--fs-body);color:var(--ink);background:var(--surface)}
.cp section[data-section=colours] p{color:var(--ink-soft);background:var(--surface)}
.cp ul.chip-legend{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 8px;padding:0}
.cp ul.chip-legend>li{margin:0}
"""


def render(store=None, *, generated_at: str | None = None) -> str:
    from onetrace_console.render import _document

    return _document(TITLE, body(generated_at))
