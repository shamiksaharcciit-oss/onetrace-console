"""A run page's sections the run screens don't draw, kept whole and folded: after what the screen draws, one heading,
"The run's full record", and under it each such section in its own closed `<details>`, its heading the summary.

Nothing is removed or reworded: each section moves as it is, its tag untouched, with its "As at sealing" label just
before it (`sealed.as_at`), and keeps any id it has, so every link to it still lands (a browser opens a closed fold its
link points into). Drawn before the seal, so the fingerprint covers the page as it is served.
"""

from __future__ import annotations

import re

from onetrace_console.words import escape

#: The fold's heading.
HEAD = "The run's full record"
#: A pipeline's Memory tab's: its cards the screen doesn't draw (`memory_tab`).
PIPELINE_HEAD = "The pipeline's full record"
#: The sections a run's page draws that no run screen draws, in no order: the page's own order is kept.
FOLDED = ("span-context", "code", "config-compare", "verdict", "run-search", "reproduce")
#: A run whose record does not hold up (screen 29): its card and evidence alone stay open; the blocks below them, the
#: incident it raised and "What changed?", are folded too, whole.
RED_FOLDED = ("incidents-raised", "what-changed")
#: Where the fold goes: before the page's closing lines, or at the end of its body where it has none.
_BEFORE = (r'<p\b[^>]*\bdata-section="limit"', r"</main>")
#: A section with no heading of its own: its summary in the words it shows.
_NO_HEADING = {"run-search": "Search the runs by recorded field"}

CSS = """
:is(.shell .page,.cp) section.full-record{display:flex;flex-direction:column;gap:8px;margin:24px 0 0;background:var(--page)}
:is(.shell .page,.cp) section.full-record>h2{margin:0;font-size:var(--fs-body);color:var(--ink-muted);
  background:var(--page)}
:is(.shell .page,.cp) details.record-part{border:1px solid var(--line);border-radius:var(--r-card);
  background:var(--surface);padding:8px 14px}
:is(.shell .page,.cp) details.record-part>summary{cursor:pointer;font-weight:600;color:var(--ink);
  background:var(--surface)}
@media (max-width:599px){:is(.shell .page,.cp) details.record-part{padding:8px 0}
:is(.shell .page,.cp) details.record-part>summary{padding:0 10px}
:is(.shell .page,.cp) details.record-part table[data-section=graph-nodes]{table-layout:fixed;width:100%}
:is(.shell .page,.cp) details.record-part table[data-section=graph-nodes] :is(th,td){overflow-wrap:anywhere}}
"""


def _top_level(body: str, name: str) -> tuple[int, int] | None:
    """(start, end) of the section named `name`, with its "As at sealing" label where one is just before it."""
    from onetrace_console.sealed import _element

    #: A section, or a paragraph or block the page marks with a name (a pipeline page's row of links), its
    #: `data-section` wherever it sits among the tag's attributes.
    m = re.search(r'<(section|p|div)\b[^>]*\bdata-section="' + re.escape(name) + r'"[^>]*>', body)
    if m is None:
        return None
    start = m.start()
    #: Its label, where the one just before it is its own: a `<p>` that closes where the section opens.
    label = body.rfind(f'<p class="as-at" data-as-at="{name}">', 0, start)
    if label >= 0 and body[label:start].count("</p>") == 1 and body[label:start].endswith("</p>"):
        start = label
    return start, _element(body, m.start(), m.group(1))


def _summary(name: str, section: str, summaries: dict[str, str] | None = None) -> str:
    heading = re.search(r"<h2>(.*?)</h2>", section, re.S)
    return heading.group(1) if heading else escape({**_NO_HEADING, **(summaries or {})}.get(name, name))


def fold(
    page: str,
    names: tuple[str, ...] = FOLDED,
    head: str = HEAD,
    before: tuple[str, ...] = _BEFORE,
    summaries: dict[str, str] | None = None,
) -> str:
    """`page` with each of `names` it draws moved, in its order, into the fold under `head`, placed before the first
    of `before` it holds; as it is where it draws none. `summaries`: the summary of a part with no heading of its own."""
    found = []
    for name in names:
        at = _top_level(page, name)
        if at is not None:
            found.append((at[0], at[1], name))
    if not found:
        return page
    parts = []
    for start, end, name in sorted(found):
        whole = page[start:end]
        #: _top_level found this part, so its opening tag is there; the whole part stands in if it is not.
        opened = re.search(r'<(?:section|p|div)\b[^>]*\bdata-section="' + re.escape(name) + '"', whole)
        section = whole[opened.start() :] if opened is not None else whole
        parts.append(
            f'<details class="record-part" data-part="{name}"><summary>{_summary(name, section, summaries)}</summary>'
            f"{whole}</details>"
        )
    for start, end, _name in sorted(found, reverse=True):
        page = page[:start] + page[end:]
    block = f'<section class="full-record" data-section="full-record"><h2>{escape(head)}</h2>{"".join(parts)}</section>'
    for marker in before:
        found_at = re.search(marker, page)
        if found_at is not None:
            return page[: found_at.start()] + block + page[found_at.start() :]
    raise ValueError("a page with nowhere to put its full record")


def _part(name: str, whole: str) -> str:
    heading = re.search(r"<h2>(.*?)</h2>", whole, re.S)
    summary = heading.group(1) if heading else escape(name)
    return f'<details class="record-part" data-part="{name}"><summary>{summary}</summary>{whole}</details>'


def compared(body: str, comparisons: str) -> str:
    """The run's Investigate page below its Next bar: one heading, the parts' lead line and any failing sealed pages
    as they are, then each part the sealed pages label (`sealed.compared_body`, each under its anchor) and the run's
    comparisons, each in its own closed fold."""
    from onetrace_console.sealed import _element

    first = body.find('<div id="as-at-')
    lead, rest, parts = (body, "", []) if first < 0 else (body[:first], body[first:], [])
    while rest:
        m = re.match(r'<div id="as-at-([a-z-]+)" data-as-at-now="[a-z-]+">', rest)
        if m is None:
            raise ValueError("a part of the run's Investigate page that is not under its anchor")
        end = _element(rest, 0, "div")
        parts.append(_part(m.group(1), rest[:end]))
        rest = rest[end:]
    if comparisons:
        parts.append(_part("comparisons", comparisons))
    return f'<section class="full-record" data-section="full-record"><h2>{escape(HEAD)}</h2>{lead}{"".join(parts)}</section>'
