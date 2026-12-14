"""A store and key's lineage, drawn: on a pipeline's Memory tab, above the key's table (`memory_tab`).

From the same rows the table lists (the run index the pages are drawn with), a column a run in their order: the run's
read a circle (dashed where the read found nothing, or where the run read nothing) and its write a square (a dashed
placeholder where it wrote nothing). A write the rule flags "written by a run that didn't hold up" is red; one flagged
only "after untrusted input" amber (`memory_lineage.flags`). Each read of a value is linked by a dashed arrow from the
nearest earlier write of an equal value, by equal digest: equality, not a cause, and it says so beneath. Under each
column, what its run did with the value: the first to write it, or that it read it.

Given the run index, the figure carries a view for each run picked and each hop setting (`memory_lineage.HOPS`): the
runs within that many hops of the picked run along the lineage's edges, either way (`memory_lineage.reach`, from this
store and key's entries alone), drawn full and the rest faded, with the run chips and the hop setting as links to
the other views. By CSS alone: the default view (the picked run the page leads with, `DEFAULT_HOPS`) shows, and a
link to another view's anchor shows that one instead. Up to `VIEWS_CAP` runs, each run can be picked; past it, only
the default run.
"""

from __future__ import annotations

from html import escape

from onetrace_console import memory_lineage as ml

COL = 150
X0 = 90
Y_LABEL, Y_READ, Y_WRITE, Y_CAPTION = 22, 70, 160, 196
HEIGHT = 228
FIRST_WRITER = "first writer"
DIDNT_HOLD_UP = "didn't hold up"
READ_THE_VALUE = "read the value"
LEGEND = {
    "read": "Read",
    "write": "Write",
    "unheld": "Run didn't hold up",
    "inherited": "Inherited flag",
    "untrusted": "After untrusted input",
}
EQUAL_NOTE = "An equal digest means the same bytes: equality, not a cause."
LABEL_CAP = 18
VIEWS_CAP = 6
HOPS_LABEL = "Hops each way"
RUNS_LABEL = "Runs"
SHOWING = "Showing runs within {hops} of {run}. Default {default}."
FADED = "Faded: {runs}, not within {hops}."
ALL_IN_REACH = "Every run is within reach."
#: Each view's three panels for its picked run, by the view's own rule and hops.
EARLIER_HEAD = "Wrote an equal value earlier"
THIS_HEAD = "This run"
LATER_HEAD = "Read an equal value later"
#: Neither panel is cut by hops, so an empty one says only that there is none.
NONE_LISTED = "None."
READ_UNHELD = "Equal to a write by a run that didn't hold up"
READ_INHERITED = "Equal to a write with an inherited flag"
READ_EQUAL = "Read a value equal to an earlier write"
READ_OTHER = "Read a value no earlier write here equals"
READ_NOTHING = "Read nothing"
WROTE_NOTHING = "then did not write"
WROTE = "then wrote"


def _short(run_id: str) -> str:
    """A run's name within the cap: its first six characters and its end, where the runs of one pipeline differ."""
    return run_id if len(run_id) <= LABEL_CAP else run_id[:6] + "…" + run_id[7 - LABEL_CAP :]


def figure(
    store_name: str,
    key: str,
    rows: list[tuple],
    found: dict,
    *,
    index: dict | None = None,
    unheld: set[str] | frozenset[str] = frozenset(),
    n: int = 1,
) -> str:
    """The figure for one store and key, from its rows (`memory_tab._rows`); "" for fewer than two runs. `index`: the
    run index, for the hop views (none without it); `unheld`: the runs that didn't hold up; `n`: the figure's number
    on its page, for its views' anchors."""
    order: list[str] = []
    runs: dict[str, dict] = {}
    reads: dict[str, list[dict]] = {}
    writes: dict[str, list[tuple[dict, dict]]] = {}
    for _at, run, step, side, e in rows:
        k = str(run.get("key"))
        if k not in runs:
            runs[k] = run
            order.append(k)
        if side == "read":
            reads.setdefault(k, []).append(e)
        else:
            writes.setdefault(k, []).append((step, e))
    if len(order) < 2:
        return ""
    x = {k: X0 + i * COL for i, k in enumerate(order)}
    width = X0 + COL * (len(order) - 1) + 80

    def svg(far: set[str], sel: str | None) -> str:
        return _svg(store_name, order, runs, reads, writes, found, far, sel, x, width)

    legend = "".join(f'<li data-legend="{k}">{escape(w)}</li>' for k, w in LEGEND.items())
    tail = f'<ul class="lineage-legend">{legend}</ul><figcaption>{escape(EQUAL_NOTE)}</figcaption></figure>'
    head = (
        f'<figure class="lineage" data-section="lineage-graph" data-key="{escape(store_name + " " + key, quote=True)}">'
    )
    if index is None:
        return head + svg(set(), None) + tail
    sub = _only(index, rows)
    default = next(
        (k for k in reversed(order) if k in unheld and any(r.get("found") != "false" for r in reads.get(k, []))),
        order[-1],
    )
    picks = order if len(order) <= VIEWS_CAP else [default]
    ids = {(k, h): f"lineage-{n}-{order.index(k) + 1}-{h}" for k in picks for h in ml.HOPS}
    views = []
    #: The default view first, so that a page read without its stylesheet opens on it too.
    first = (default, ml.DEFAULT_HOPS)
    for k, h in [first] + [(o, g) for o in picks for g in ml.HOPS if (o, g) != first]:
        #: The graph fades by hops along the lineage's edges (`memory_lineage.reach`); the panels list every run that
        #: wrote an equal value earlier or read one later, at every setting (the mockup's hop control screen).
        near = {k} | set(ml.reach(sub, k, h))
        far = {o for o in order if o not in near}
        up, down = _listed(ml.upstream(sub, k, 1)), ml.later_readers(sub, k)
        is_default = k == default and h == ml.DEFAULT_HOPS
        views.append(
            f'<div class="lineage-view" id="{ids[(k, h)]}" data-pick="{escape(k, quote=True)}" data-hops="{h}"'
            + (" data-default" if is_default else "")
            + ">"
            + _control(order, runs, writes, reads, found, ids, k, h)
            + svg(far, k)
            + _note(order, runs, far, k, h)
            + _neighbours(runs[k], up, down, reads.get(k, []), writes.get(k, []), found, unheld, store_name, h)
            + "</div>"
        )
    return head + f'<div class="lineage-views">{"".join(views)}</div>' + tail


def _svg(store_name, order, runs, reads, writes, found, far, sel, x, width) -> str:
    """One drawing of the columns: `far`, the runs drawn faded; `sel`, the run picked (none: no view)."""
    parts: list[str] = []
    first_digest_writer: dict[str, str] = {}
    for k in order:
        for _step, w in writes.get(k, []):
            first_digest_writer.setdefault(str(w.get("digest")), k)
    #: Each read: from the nearest earlier run (in this order) whose write holds an equal digest.
    for j, k in enumerate(order):
        for r in reads.get(k, []):
            if r.get("found") == "false" or not isinstance(r.get("digest"), str):
                continue
            src = next(
                (
                    order[i]
                    for i in range(j - 1, -1, -1)
                    if any(w.get("digest") == r["digest"] for _s, w in writes.get(order[i], []))
                ),
                None,
            )
            if src is None:
                continue
            x1, x2 = x[src] + 14, x[k] - 18
            cls = "link" + ("" if sel is None else " hop") + (" sel" if sel in (src, k) else "")
            cls += " far" if src in far or k in far else ""
            parts.append(
                f'<path class="{cls}" data-from="{escape(src, quote=True)}" data-to="{escape(k, quote=True)}" '
                f'd="M{x1},{Y_WRITE} C{x1 + 50},{Y_WRITE} {x2 - 50},{Y_READ} {x2},{Y_READ}"/>'
            )
    for k in order:
        run = runs[k]
        cx = x[k]
        label = escape(_short(str(run.get("run_id", ""))))
        parts.append(f'<g class="col{" far" if k in far else ""}" data-col="{escape(k, quote=True)}">')
        parts.append(
            f'<text class="run" data-run="{escape(k, quote=True)}"{" data-sel" if k == sel else ""} x="{cx}" '
            f'y="{Y_LABEL}" text-anchor="middle">'
            f"{label}<title>{escape(str(run.get('run_id', '')))}</title></text>"
        )
        parts.append(f'<line class="stem" x1="{cx}" y1="{Y_READ + 14}" x2="{cx}" y2="{Y_WRITE - 14}"/>')
        my_reads = reads.get(k, [])
        found_value = [r for r in my_reads if r.get("found") != "false"]
        read_cls = "read" + ("" if found_value else " nothing")
        read_flags = set()
        for r in my_reads:
            read_flags |= found.get((k, _step_of(run, r), "read", f"{r.get('store')} {ml._key(r)}"), set())
        if ml.READ_FROM_UNHELD in read_flags:
            read_cls += " unheld"
        elif ml.READ_FROM_INHERITED in read_flags:
            read_cls += " inherited"
        parts.append(
            f'<circle class="{read_cls}" cx="{cx}" cy="{Y_READ}" r="14" data-node="read" '
            f'data-run="{escape(k, quote=True)}"/>'
            f'<text class="node" x="{cx}" y="{Y_READ + 4}" text-anchor="middle">R</text>'
        )
        my_writes = writes.get(k, [])
        if my_writes:
            flags: set[str] = set()
            for step, w in my_writes:
                flags |= found.get((k, str(step.get("index", "")), "write", f"{w.get('store')} {ml._key(w)}"), set())
            cls = "write" + (" " + _look(flags) if _look(flags) else "")
            parts.append(
                f'<rect class="{cls}" x="{cx - 14}" y="{Y_WRITE - 14}" width="28" height="28" rx="4" '
                f'data-node="write" data-run="{escape(k, quote=True)}"/>'
                f'<text class="node" x="{cx}" y="{Y_WRITE + 4}" text-anchor="middle">W</text>'
            )
            first = any(first_digest_writer.get(str(w.get("digest"))) == k for _s, w in my_writes)
            #: Two lines where it is the first writer and didn't hold up: each fits its column.
            caption = (FIRST_WRITER + (f"\n{DIDNT_HOLD_UP}" if ml.WRITTEN_BY_UNHELD in flags else "")) if first else ""
        else:
            parts.append(
                f'<rect class="write none" x="{cx - 14}" y="{Y_WRITE - 14}" width="28" height="28" rx="4" '
                f'data-node="none" data-run="{escape(k, quote=True)}"/>'
                f'<text class="node" x="{cx}" y="{Y_WRITE + 4}" text-anchor="middle">–</text>'
            )
            caption = ""
        if (
            not caption
            and found_value
            and any(first_digest_writer.get(str(r.get("digest"))) not in (None, k) for r in found_value)
        ):
            caption = READ_THE_VALUE
        if caption:
            lines = "".join(
                f'<tspan x="{cx}" dy="{0 if n == 0 else 14}">{escape(line)}</tspan>'
                for n, line in enumerate(caption.split("\n"))
            )
            parts.append(f'<text class="caption" x="{cx}" y="{Y_CAPTION}" text-anchor="middle">{lines}</text>')
        parts.append("</g>")
    return (
        f'<div class="lineage-scroll scroll-x" data-scroll="lineage" tabindex="0" role="region" '
        f'aria-label="{escape(store_name, quote=True)}"><svg class="lineage" viewBox="0 0 {width} {HEIGHT}" width="{width}" height="{HEIGHT}" '
        f'role="img" aria-label="{escape(store_name, quote=True)}: each run\'s read and write, in order">'
        f'<text class="axis" x="10" y="{Y_READ + 4}">Read</text><text class="axis" x="10" y="{Y_WRITE + 4}">Write</text>'
        f"{''.join(parts)}</svg></div>"
    )


def _hops(h: int) -> str:
    return f"{h} hop" + ("" if h == 1 else "s")


def _only(index: dict, rows: list[tuple]) -> dict:
    """The index with only this figure's entries (its rows'), so that a hop is a link of this store and key."""
    mine = {id(e) for *_rest, e in rows}
    return {
        "runs": [
            {
                **run,
                "steps": [
                    {
                        **st,
                        "state_reads": [e for e in st.get("state_reads") or [] if id(e) in mine],
                        "state_writes": [e for e in st.get("state_writes") or [] if id(e) in mine],
                    }
                    for st in run.get("steps") or []
                ],
            }
            for run in index.get("runs") or []
        ]
    }


def _listed(levels) -> list[dict]:
    """The other runs `memory_lineage.upstream` or `downstream` reaches, each once, nearest first."""
    out: dict[str, dict] = {}
    for level in levels:
        for f in level:
            out.setdefault(str(f[2].get("key")), f[2])
    return list(out.values())


def _neighbours(run: dict, up: list, down: list, my_reads: list, my_writes: list, found: dict, unheld, store, h) -> str:
    """The picked run's three panels: the runs that wrote an equal value earlier, this run, and the runs that read an
    equal value later, every such run at every hop setting (only the graph fades by hops); a run that didn't hold up
    says so."""
    from onetrace_console.words import named

    def name(r: dict) -> str:
        return f'<span class="mono" data-words="record">{named(str(r.get("run_id", "")))}</span>'

    def listing(rs: list) -> str:
        if not rs:
            return f'<p class="note">{escape(NONE_LISTED)}</p>'
        return (
            '<ul class="plain">'
            + "".join(
                f"<li>{name(r)}" + (f" · {escape(DIDNT_HOLD_UP)}" if r.get("key") in unheld else "") + "</li>"
                for r in rs
            )
            + "</ul>"
        )

    k = str(run.get("key"))
    flags: set[str] = set()
    for r in my_reads:
        flags |= found.get((k, _step_of(run, r), "read", f"{r.get('store')} {ml._key(r)}"), set())
    valued = [r for r in my_reads if r.get("found") != "false"]
    read = (
        READ_UNHELD
        if ml.READ_FROM_UNHELD in flags
        else READ_INHERITED
        if ml.READ_FROM_INHERITED in flags
        else READ_EQUAL
        if valued and up
        else READ_OTHER
        if valued
        else READ_NOTHING
    )
    wrote = WROTE if my_writes else WROTE_NOTHING
    return (
        '<div class="neighbours" data-section="lineage-neighbours">'
        f'<div class="neighbour" data-neighbour="earlier"><p class="nb-head">{escape(EARLIER_HEAD)}</p>{listing(up)}</div>'
        f'<div class="neighbour" data-neighbour="this"><p class="nb-head">{escape(THIS_HEAD)}</p><p>{name(run)}</p>'
        f"<p>{escape(read)} · {escape(wrote)}</p></div>"
        f'<div class="neighbour" data-neighbour="later"><p class="nb-head">{escape(LATER_HEAD)}</p>{listing(down)}</div>'
        "</div>"
    )


def _look(flags: set[str]) -> str:
    """A write's look from its flags: "unheld" (its run didn't hold up), "inherited" (written after reading a flagged
    value, its own record judged on its own pages), "untrusted" or ""."""
    if ml.WRITTEN_BY_UNHELD in flags:
        return "unheld"
    if ml.INHERITED in flags:
        return "inherited"
    return "untrusted" if ml.AFTER_UNTRUSTED in flags else ""


def _tone(k: str, writes: dict, found: dict) -> str:
    """The look of `k`'s write in the graph (`_look`)."""
    flags: set[str] = set()
    for step, w in writes.get(k, []):
        flags |= found.get((k, str(step.get("index", "")), "write", f"{w.get('store')} {ml._key(w)}"), set())
    return _look(flags)


def _control(order, runs, writes, reads, found, ids, sel: str, h: int) -> str:
    """The view's hop setting and run chips, each a link to its view (a run past `VIEWS_CAP` is no link)."""
    hops = "".join(
        f'<a href="#{ids[(sel, g)]}" data-hops-pick="{g}"' + (' aria-current="true"' if g == h else "") + f">{g}</a>"
        for g in ml.HOPS
    )
    chips = []
    for k in order:
        name = str(runs[k].get("run_id", ""))
        tone = _tone(k, writes, found)
        inner = (
            f'<span class="dot {tone}"></span>' if tone else ""
        ) + f'<span class="mono" data-words="record">{escape(_short(name))}</span>'
        attrs = f' title="{escape(name, quote=True)}" data-run="{escape(k, quote=True)}"'
        if (k, h) in ids:
            chips.append(
                f'<li><a href="#{ids[(k, h)]}"{attrs}'
                + (' aria-current="true"' if k == sel else "")
                + f">{inner}</a></li>"
            )
        else:
            chips.append(f"<li><span{attrs}>{inner}</span></li>")
    return (
        f'<div class="lineage-control"><p class="lineage-hops"><span>{escape(HOPS_LABEL)}</span> '
        f'<span class="seg">{hops}</span></p><ul class="lineage-runs" aria-label="{escape(RUNS_LABEL, quote=True)}">'
        f"{''.join(chips)}</ul></div>"
    )


def _note(order, runs, far: set[str], sel: str, h: int) -> str:
    """What the view shows: the runs within reach of the picked one, and those faded, by name."""
    from onetrace_console.words import named

    def run(k: str) -> str:
        return f'<span class="mono" data-words="record">{named(str(runs[k].get("run_id", "")))}</span>'

    said = escape(SHOWING.format(hops=_hops(h), run="@R@", default=ml.DEFAULT_HOPS)).replace("@R@", run(sel))
    faded = [k for k in order if k in far]
    said += " " + (
        escape(FADED.format(runs="@F@", hops=_hops(h))).replace("@F@", ", ".join(run(k) for k in faded))
        if faded
        else escape(ALL_IN_REACH)
    )
    return f'<p class="lineage-note" data-lineage-note>{said}</p>'


def _step_of(run: dict, e: dict) -> str:
    """The index of `run`'s indexed step whose reads hold `e`."""
    for st in run.get("steps") or []:
        if any(x is e for x in st.get("state_reads") or []):
            return str(st.get("index", ""))
    return ""


#: The graph's marks in the skin's tokens: a flagged write filled in its tone, a link dashed, a nothing dashed. The graph
#: scrolls in a box of its own: a console table's box (`.scroll-x`) stops scrolling on a phone, where its rows stack.
CSS = """
.cp figure.lineage{margin:0 0 12px;min-width:0;max-width:100%}
.cp section[data-memory-key]{min-width:0}
.cp div.lineage-scroll{overflow-x:auto;max-width:100%}
.cp svg.lineage{display:block;max-width:none;font-family:var(--font-mono);font-size:12px}
@media (min-width:1280px){.cp svg.lineage{max-width:100%;height:auto}}
.cp svg.lineage .stem{stroke:var(--line-strong);stroke-width:1.5}
.cp svg.lineage .link{fill:none;stroke:var(--bad-ink);stroke-width:1.5;stroke-dasharray:5 4}
.cp svg.lineage circle.read{fill:var(--surface);stroke:var(--ink-muted);stroke-width:2}
.cp svg.lineage circle.read.unheld{stroke:var(--bad-ink)}
.cp svg.lineage circle.read.nothing{stroke-dasharray:3 3}
.cp svg.lineage rect.write{fill:var(--surface);stroke:var(--ink-muted);stroke-width:2}
.cp svg.lineage rect.write.unheld{fill:var(--bad-bg);stroke:var(--bad-ink)}
.cp svg.lineage rect.write.inherited{fill:var(--surface);stroke:var(--bad-ink);stroke-dasharray:3 3}
.cp svg.lineage circle.read.inherited{stroke:var(--bad-ink);stroke-dasharray:3 3}
.cp svg.lineage rect.write.untrusted{fill:var(--cc-bg);stroke:var(--cc-ink)}
.cp svg.lineage rect.write.none{stroke-dasharray:3 3}
.cp svg.lineage text{fill:var(--ink)}
.cp svg.lineage text.axis,.cp svg.lineage text.caption{fill:var(--ink-muted)}
.cp ul.lineage-legend{display:flex;flex-wrap:wrap;gap:6px 16px;list-style:none;margin:6px 0;padding:0;
  font-size:var(--fs-small);color:var(--ink-muted);background:var(--surface)}
.cp ul.lineage-legend>li::before{content:"";display:inline-block;width:10px;height:10px;margin-right:6px;
  border:2px solid var(--ink-muted);vertical-align:-1px}
.cp ul.lineage-legend>[data-legend=read]::before{border-radius:50%}
.cp ul.lineage-legend>[data-legend=write]::before{border-radius:2px}
.cp ul.lineage-legend>[data-legend=unheld]::before{border-color:var(--bad-ink);background:var(--bad-bg)}
.cp ul.lineage-legend>[data-legend=inherited]::before{border-color:var(--bad-ink);border-style:dashed;
  background:var(--surface)}
.cp ul.lineage-legend>[data-legend=untrusted]::before{border-color:var(--cc-ink);background:var(--cc-bg)}
.cp figure.lineage figcaption{font-size:var(--fs-small);color:var(--ink-muted);background:var(--surface)}
.cp .lineage-views>div.lineage-view:not([data-default]):not(:target){display:none}
.cp .lineage-views:has(>div.lineage-view:target)>div.lineage-view[data-default]:not(:target){display:none}
.cp div.lineage-control{display:flex;flex-wrap:wrap;gap:8px 24px;align-items:center;margin:0 0 8px;
  background:var(--surface);color:var(--ink)}
.cp p.lineage-hops{margin:0;display:flex;gap:8px;align-items:center;font-size:var(--fs-small)}
.cp p.lineage-hops .seg{display:inline-flex;gap:2px;padding:2px;border-radius:6px;background:var(--surface-sunk)}
.cp p.lineage-hops .seg>a{padding:2px 10px;border-radius:4px;color:var(--ink);background:var(--surface-sunk);
  text-decoration:none}
.cp p.lineage-hops .seg>a[aria-current]{background:var(--surface);color:var(--ink);font-weight:700}
.cp ul.lineage-runs{display:flex;flex-wrap:wrap;gap:6px;list-style:none;margin:0;padding:0}
.cp ul.lineage-runs>li>a,.cp ul.lineage-runs>li>span{display:inline-flex;gap:6px;align-items:center;
  padding:2px 10px;border:1px solid var(--line-strong);border-radius:var(--r-pill);font-size:var(--fs-small);
  color:var(--ink);background:var(--surface);text-decoration:none}
.cp ul.lineage-runs>li>a[aria-current]{color:var(--surface);background:var(--ink)}
.cp ul.lineage-runs .dot{width:8px;height:8px;border-radius:50%;background:var(--ink-muted)}
.cp ul.lineage-runs .dot.unheld{background:var(--bad-ink)}
.cp ul.lineage-runs .dot.inherited{background:var(--surface);box-shadow:inset 0 0 0 1.5px var(--bad-ink)}
.cp ul.lineage-runs .dot.untrusted{background:var(--cc-ink)}
.cp svg.lineage g.col.far,.cp svg.lineage .link.far{opacity:.35}
.cp svg.lineage .link.hop{stroke:var(--line-strong);stroke-dasharray:none}
.cp svg.lineage .link.hop.sel{stroke:var(--ink);stroke-dasharray:5 4}
.cp svg.lineage text.run[data-sel]{font-weight:700}
.cp p.lineage-note{margin:4px 0 0;font-size:var(--fs-small);color:var(--ink-muted);background:var(--surface)}
.cp details.event-log{margin:12px 0 0;border-top:1px solid var(--line);background:var(--surface);color:var(--ink)}
.cp details.event-log>summary{display:flex;flex-wrap:wrap;justify-content:space-between;gap:4px 16px;padding:10px 0;
  cursor:pointer;font-weight:600}
.cp details.event-log>summary>.event-order{font-weight:400;font-size:var(--fs-small);color:var(--ink-muted);
  background:var(--surface)}
.cp div.neighbours{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:8px;margin:8px 0}
.cp div.neighbour{padding:8px 12px;border:1px solid var(--line);border-radius:var(--r-ctl);background:var(--surface);
  color:var(--ink)}
.cp div.neighbour p{margin:0 0 4px}
.cp div.neighbour p.nb-head{font-size:var(--fs-small);font-weight:600;letter-spacing:.06em;text-transform:uppercase;
  color:var(--ink-muted);background:var(--surface)}
.cp div.neighbour[data-neighbour=this]{border-color:var(--cc-ink);background:var(--cc-bg);color:var(--ink)}
.cp div.neighbour[data-neighbour=this] p.nb-head{color:var(--cc-ink);background:var(--cc-bg)}
"""
