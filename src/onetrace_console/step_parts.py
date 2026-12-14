"""A step's page in parts, one shown at a time: its inputs and outputs, its store data, its spans, its model call, the steps
inside it, and the same step in other runs, each where the page holds it.

The tabs are links to each part's id and need no script: the page's style shows the part the address points at or into,
and the first where it points at none. So every address into a step's page opens the part that holds it. A browser that
does not know the rule shows every part, one under the other. Every part is in the page, and in print.
"""

from __future__ import annotations

import re

from onetrace_console.sealed import _element

IO = "step-io"
#: Each section's part; one named nowhere here is the step's own, under its inputs and outputs.
PART_OF = {
    "store-state": "step-store",
    "span-context": "step-spans",
    "span-tree": "step-spans",
    "model-call": "step-model",
    "usage": "step-model",
    "nesting": "step-inside",
    "other-runs": "step-other",
}
_OPENING = re.compile(r"<([a-z][a-z0-9]*)\b([^>]*)>")


def split(blocks: str) -> dict[str, str]:
    """Each part's markup, whole and in the order the page drew it."""
    out: dict[str, str] = {}
    at = 0
    while (m := _OPENING.search(blocks, at)) is not None:
        end = _element(blocks, m.start(), m.group(1))
        name = re.search(r'\bdata-section="([^"]+)"', m.group(2))
        part = PART_OF.get(name.group(1), IO) if name else IO
        out[part] = out.get(part, "") + blocks[at:end]
        at = end
    if blocks[at:].strip():
        out[IO] = out.get(IO, "") + blocks[at:]
    return out


def draw(parts: dict[str, str], order) -> str:
    """The parts in the tabs' order, each with its tab's id."""
    return (
        '<div class="step-parts">'
        + "".join(
            f'<div class="step-part" id="{part}">{parts[part]}</div>' for part, _label in order if parts.get(part)
        )
        + "</div>"
    )


def _css(ids) -> str:
    shown = ",".join(f".cp:has(#{i}:target,#{i} :target) nav.step-tabs a[href='#{i}']" for i in ids)
    outputs = ",".join(
        f".cp[data-view=stage] section:has(#output-{n}:target) nav.tabs a[href='#output-{n}']" for n in range(1, 13)
    )
    here = "border-bottom-color:var(--accent);color:var(--ink);font-weight:600"
    return f"""
.cp nav.step-tabs{{display:flex;flex-wrap:wrap;gap:0 22px;border-bottom:1px solid var(--line);margin:16px 0 14px;scroll-margin-top:70px}}
.cp nav.step-tabs a{{padding:9px 2px;text-decoration:none;color:var(--ink-muted);border-bottom:2px solid transparent;margin-bottom:-1px}}
.cp nav.step-tabs a:hover{{color:var(--ink)}}
{shown},.cp:not(:has(.step-part:target,.step-part :target)) nav.step-tabs a:first-child{{{here}}}
.cp .step-part{{scroll-margin-top:340px}}
@media screen{{
@supports selector(:has(:target)){{
.cp .step-parts>.step-part:not(:first-child){{display:none}}
.cp .step-parts:has(>.step-part:target,>.step-part :target)>.step-part{{display:none}}
.cp .step-parts>.step-part:is(:target,:has(:target)){{display:block}}
.cp .step-parts:has(>.step-part:target,>.step-part :target)>.step-part:is(:target,:has(:target)){{display:block}}
.cp[data-view=stage] [data-section=outputs]:has(nav.tabs)>ul>li:not(:first-child){{display:none}}
.cp[data-view=stage] [data-section=outputs]:has(nav.tabs):has(>ul :target)>ul>li{{display:none}}
.cp[data-view=stage] [data-section=outputs]:has(nav.tabs):has(>ul :target)>ul>li:has(:target){{display:block}}
}}}}
{outputs},.cp[data-view=stage] [data-section=outputs]:not(:has(>ul :target)) nav.tabs a:first-child{{border-bottom:2px solid var(--accent);color:var(--ink);font-weight:600}}
.cp[data-view=stage] .io{{grid-template-columns:minmax(0,1fr)}}
.cp[data-view=stage] .io pre{{max-height:26rem;overflow:auto}}
.cp[data-view=stage] .step-part>section{{background:var(--surface);border:1px solid var(--line);border-radius:var(--r-card);
  padding:14px 18px;margin:0 0 14px}}
.cp[data-view=stage] .step-part>section>h2:first-child{{margin-top:0}}
.cp[data-view=stage] .step-part>.io{{margin:0 0 14px}}
.cp[data-view=stage] .step-part>p:first-child{{margin-top:0}}
.cp[data-view=stage] :is([data-section=step-sub],[data-section=step-eyebrow],.notice,.io .fp,.io .fp .mono,[data-section=inputs-table] td){{font-size:var(--fs-small)}}
.cp[data-view=stage] [data-section=step-sub]{{color:var(--ink-muted);margin:4px 0 14px}}
.cp[data-view=stage] h1{{margin:4px 0}}
.cp[data-view=stage] [data-section=other-runs-table] :is(td,td *){{font-size:var(--fs-small)}}
.cp[data-view=stage] [data-section=other-runs-table] td{{vertical-align:top}}
.cp[data-view=stage] [data-section=other-runs-table] td:first-child{{width:28%}}
.cp table[data-section=step-facts] td *{{font-size:var(--fs-small)}}
.cp table[data-section=step-facts],.cp table[data-section=step-facts] tbody{{display:block;border:0;background:none}}
.cp table[data-section=step-facts] tbody{{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:10px}}
.cp table[data-section=step-facts] tr{{display:block;background:var(--surface);border:1px solid var(--line);border-radius:var(--r-card);
  padding:10px 14px}}
.cp table[data-section=step-facts] :is(th,td){{display:block;padding:0;border:0;text-align:left;background:none;font-size:var(--fs-small);
  overflow-wrap:anywhere}}
.cp table[data-section=step-facts] th{{color:var(--ink-muted);font-weight:500;margin-bottom:3px}}
@media (max-width:1023px){{.cp table[data-section=step-facts] tbody{{grid-template-columns:repeat(2,minmax(0,1fr))}}}}
"""


CSS = _css((IO, *dict.fromkeys(PART_OF.values())))
