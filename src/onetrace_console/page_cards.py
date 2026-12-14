"""Cards and folds for the pages that stood as bare text on the ground, or ran long: style for markup those pages already
draw, and one fold (`fold`) for what a page quotes in full, its one line showing what it holds."""

from __future__ import annotations

from onetrace_console.words import escape


def fold(summary: str, inner: str, *, kind: str) -> str:
    return f'<details class="page-fold" data-fold="{escape(kind, quote=True)}"><summary>{summary}</summary>{inner}</details>'


CARD = "background:var(--surface);border:1px solid var(--line);border-radius:var(--r-card);padding:14px 18px"
CSS = f"""
.cp>table[data-keys],.cp>form:is([data-search-box],[data-field-search],[data-jump-form]),.cp>section:is([data-jump],[data-field-list]),
.cp>.scroll-frame:has(:is([data-section=drift-runs],[data-section=drift-nodes],[data-section=bisect-steps],[data-section=bisect-runs],.runs-list)),
.cp>section.page-finding,.cp[data-page=forwarding]>form{{{CARD};margin:14px 0}}
@media (max-width:599px){{.cp>form:is([data-search-box],[data-field-search],[data-jump-form]){{padding:0;border:0;background:none}}}}
.cp>table[data-keys]{{border-collapse:separate;border-spacing:0 6px;width:auto;min-width:min(40rem,100%)}}
.cp>section[data-jump] h2{{margin:0 0 8px}}
.cp>section:is([data-jump=pages],[data-jump=pipelines]) ul{{columns:4 10rem;column-gap:24px}}
.cp>section[data-field-list]{{margin:10px 0}}
.cp>section[data-field-list] h2{{margin:0 0 6px;font-size:var(--fs-body)}}
.cp>section[data-field-list] :is(li,li code,li time,li .mono){{font-size:var(--fs-small)}}
.cp .scroll-frame:has(:is([data-section=drift-runs],[data-section=drift-nodes],[data-section=bisect-steps],[data-section=bisect-runs])) table{{width:100%;border-collapse:collapse}}
.cp :is([data-section=drift-runs],[data-section=drift-nodes],[data-section=bisect-steps],[data-section=bisect-runs]) :is(th,td){{
  text-align:left;vertical-align:top;padding:8px 14px 8px 0;border-bottom:1px solid var(--line-soft);font-size:var(--fs-small)}}
.cp :is([data-section=drift-runs],[data-section=drift-nodes],[data-section=bisect-steps],[data-section=bisect-runs]) :is(td .mono,td a,td code){{font-size:var(--fs-small)}}
.cp>[data-section=drift-command]{{font-size:var(--fs-small);color:var(--ink-muted);overflow-wrap:anywhere}}
.cp>section.page-finding{{border-top:3px solid var(--cc-ink)}}
.cp>section.page-finding>p.finding-tag{{margin:0 0 6px;font-size:var(--fs-small);font-weight:600;letter-spacing:.06em;text-transform:uppercase;
  color:var(--cc-ink);background:var(--surface)}}
.cp>section.page-finding :is(p,div){{margin:0 0 8px}}
.cp>section.page-finding>:nth-child(2){{font-size:var(--fs-body);font-weight:600}}
.cp>section.page-finding>:nth-child(n+3){{font-size:var(--fs-small)}}
.cp details.page-fold>summary{{cursor:pointer;font-size:var(--fs-small);color:var(--ink-muted);padding:4px 0}}
.cp[data-page=forwarding]>p:not(.lead){{font-size:var(--fs-small);margin:6px 0}}
.cp section[data-section=monitor]>details>summary{{cursor:pointer}}
@media (min-width:1180px){{.cp table[data-section=runs-page]{{table-layout:fixed;width:100%}}
.cp table[data-section=runs-page] :is(th,td):nth-child(1){{width:27%}}
.cp table[data-section=runs-page] :is(th,td):nth-child(2){{width:7%}}
.cp table[data-section=runs-page] :is(th,td):nth-child(3){{width:18%}}
.cp table[data-section=runs-page] :is(th,td):nth-child(4){{width:15%}}
.cp table[data-section=runs-page] :is(th,td):nth-child(5){{width:13.5%}}
.cp table[data-section=runs-page] :is(th,td):nth-child(6){{width:13.5%}}
.cp table[data-section=runs-page] :is(th,td):nth-child(7){{width:6%}}}}
.cp section[data-section=monitor]>details>summary>:is(h2,p){{display:inline;margin:0 10px 0 0}}
.cp section[data-section=pipelines] :is(td,td *,th){{font-size:var(--fs-small)}}
.cp section[data-section=pipelines] td.value{{font-family:var(--font-sans);white-space:nowrap}}
.cp section[data-section=pipelines] td[data-words=record]{{width:38%}}
.cp section.first-differ ol.chain:has(>li:nth-child(8)){{grid-template-columns:repeat(auto-fill,minmax(210px,1fr))}}
.cp section.first-differ ol.chain .stage{{overflow-wrap:anywhere;max-width:100%}}
.cp table.usage :is(th,td){{text-align:left;padding:4px 18px 4px 0;font-size:var(--fs-small)}}
.cp section>h2+.scroll-frame:has(table.usage) .scroll-label{{position:absolute;width:1px;height:1px;overflow:hidden;
  clip-path:inset(50%)}}
.cp[data-view=model-call] .io pre{{max-height:26rem;overflow:auto}}
"""
