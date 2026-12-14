"""A run's record page laid out to be read in one or two screens: what the check says and the comparison on the left, what
the evidence establishes on the right; then the steps; then what the recorder could not see; then what can be done with the
run, in cards side by side; then the rest, folded (`full_record`).

Each section moves whole, its tag, words and id as they were: nothing is added but the boxes they stand in and, under the
graph, the declared stages the record holds no step for. Drawn before the seal, so the fingerprint covers the page as it is
served. A record that does not hold up keeps its own order on its record page, where its red card and its evidence lead (`red_card`);
its contents are on "Proof", laid out the same way.
"""

from __future__ import annotations

import re

from onetrace_console.full_record import _top_level
from onetrace_console.sealed import _element
from onetrace_console.words import escape

#: The left of the page's lead, in order, and its right.
SAID = ("integrity", "state", "declined", "what-changed")
EVIDENCE = ("ladder",)
#: Side by side under the steps.
ACTIONS = ("expectations-after", "benchmark")
#: More for the fold: what the head and the lead already say, and the check's rows about decisions.
FOLDED = ("case", "changed", "onedoor-rows")
NO_STEP = "No step recorded"


def _take(page: str, name: str) -> tuple[str, str]:
    """(`page` without its section `name`, that section); the section "" where the page draws none."""
    at = _top_level(page, name)
    return (page, "") if at is None else (page[: at[0]] + page[at[1] :], page[at[0] : at[1]])


def _box(kind: str, parts: list[str]) -> str:
    inner = "".join(f'<div class="{kind}-part">{p}</div>' for p in parts if p)
    return f'<div class="{kind}">{inner}</div>' if inner else ""


def no_step(stages: tuple[str, ...]) -> str:
    """The declared stages the record holds no step for, each in a dashed box: that none is recorded, not whether it ran."""
    from onetrace_console.words import shown_name

    items = "".join(
        f'<li><span class="mono" data-words="record">{escape(shown_name(s))}</span><span>{NO_STEP}</span></li>'
        for s in stages
    )
    return f'<ul class="plain no-step" data-section="no-step">{items}</ul>' if items else ""


def arrange(page: str, missing: tuple[str, ...] = ()) -> str:
    """`page`, the run view that holds its record's contents, in this layout; as it is where it draws no evidence."""
    if 'data-section="red-finding"' in page or _top_level(page, "ladder") is None:
        return page
    first = min(at[0] for n in SAID + EVIDENCE if (at := _top_level(page, n)) is not None)
    before, rest = page[:first], page[first:]
    said: list[str] = []
    evidence: list[str] = []
    actions: list[str] = []
    for names, into in ((SAID, said), (EVIDENCE, evidence), (ACTIONS, actions)):
        for name in names:
            rest, part = _take(rest, name)
            into.append(part)
    #: The check's own strip, which the viewer draws with no name of its own, under what it is about.
    strip = re.search(r'<section class="strip\b[^"]*"[^>]*>(?:(?!<section).)*?</section>', rest, re.S)
    if strip:
        #: With the line that a stage's last attempt failed, which stands directly below it.
        end = strip.end()
        if rest.startswith('<div data-section="last-attempt-failed"', end):
            end = _element(rest, end, "div")
        said.append(rest[strip.start() : end])
        rest = rest[: strip.start()] + rest[end:]
    lead = _box("record-lead", ["".join(said), "".join(evidence)])
    doing = _box("record-actions", actions)
    if missing and (graph := _top_level(rest, "graph")) is not None:
        note = re.search(r'<details data-section="graph-table"|<p data-section="graph-note"', rest[graph[0] : graph[1]])
        cut = graph[0] + (note.start() if note else 0)
        rest = rest[:cut] + no_step(missing) + rest[cut:]
    last = re.search(r'<section class="full-record"|<p\b[^>]*\bdata-section="limit"|</main>', rest)
    cut = last.start() if last else len(rest)
    return before + lead + rest[:cut] + doing + rest[cut:]


CSS = """
.shell .page .record-lead{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);margin:14px 0}
.shell .page :is(.record-lead,.record-actions-part){background:var(--surface);border:1px solid var(--line);border-radius:var(--r-card)}
.shell .page :is(.record-lead-part,.record-actions-part){padding:14px 18px;min-width:0}
.shell .page .record-lead-part+.record-lead-part{border-left:1px solid var(--line)}
.shell .page .record-lead-part section.strip{margin:14px 0 0}
.shell .page:has(p.sealed-line) :is(.record-lead-part,.record-actions-part) p.as-at{margin:0;padding:0;background:none}
.shell .page:has(.record-lead) table.timeline :is(td,td p,td time){font-size:var(--fs-small)}
.shell .page:has(.record-lead) table.timeline td p{margin:0}
.shell .page:has(.record-lead) table.timeline td .step{display:inline;white-space:nowrap;color:var(--ink-muted)}
.shell .page:has(.record-lead) table.timeline td .step:first-of-type::before{content:"\\A";white-space:pre}
.shell .page:has(.record-lead) table.timeline td .step~.step::before{content:" · "}
.shell .page:has(nav.trail[data-lines="2"]) section.full-record details.record-part{margin:0;padding-top:8px;padding-bottom:8px}
.shell .page:has(.record-lead) section.auto h3{font-size:var(--fs-body);margin:14px 0 6px}
.shell .page:has(.record-lead) :is(section.auto,[data-section=graph],[data-section=timeline])>p{font-size:var(--fs-small);margin:6px 0}
.shell .page :is(.record-lead-part,.record-actions-part)>section{margin-top:0}
.shell .page .record-lead-part [data-section=ladder] :is(td,th){font-size:var(--fs-small);padding:7px 6px}
.shell .page .record-lead-part [data-section=ladder] td:first-child{width:42%}
.shell .page .record-lead-part section p{font-size:var(--fs-small)}
.shell .page .record-actions{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px;margin:14px 0}
.shell .page .record-actions section p{font-size:var(--fs-small)}
.shell .page ul.no-step{display:flex;flex-wrap:wrap;gap:8px;margin:8px 0 12px}
.shell .page ul.no-step li{display:flex;flex-direction:column;gap:2px;margin:0;padding:8px 12px;border:1px dashed var(--line-strong);
  border-radius:var(--r-card);font-size:var(--fs-small);color:var(--ink-muted)}
.shell .page ul.no-step .mono{color:var(--ink)}
.shell .page table.auto-boundaries{width:100%;border-collapse:collapse}
.shell .page table.auto-boundaries :is(th,td){text-align:left;vertical-align:top;padding:7px 10px 7px 0;font-size:var(--fs-small);
  border-bottom:1px solid var(--line-soft)}
.shell .page table.auto-boundaries th{color:var(--ink-muted);font-weight:500}
.shell .page table.auto-boundaries td:nth-child(-n+2){white-space:nowrap}
.shell .page table.auto-boundaries summary{list-style:none;cursor:pointer}
.shell .page table.auto-boundaries details:not([open]) .two{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;
  overflow:hidden}
.shell .page svg :is(rect,text).chip{outline:0}
.shell .page:has(nav.trail[data-lines="2"]) li>.pill{display:inline-block;padding:1px 8px;border-radius:999px;font-size:var(--fs-small)}
.shell .page:has(.record-lead) section.onedoor :is(p,li,code,h3){font-size:var(--fs-small)}
.shell .page:has(.record-lead) section.onedoor :is(p,h3){margin:5px 0}
@media (max-width:1023px){.shell .page :is(.record-lead,.record-actions){grid-template-columns:minmax(0,1fr)}
.shell .page .record-lead-part+.record-lead-part{border-left:0;border-top:1px solid var(--line)}
.shell .page table.auto-boundaries{table-layout:fixed}
.shell .page table.auto-boundaries td:nth-child(-n+2){white-space:normal;overflow-wrap:anywhere}}
"""
