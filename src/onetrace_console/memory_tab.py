"""A pipeline's Memory tab: `pipeline-p<N>-memory.html`, where the pipeline's runs record store state.

From the run index the pages are drawn with (`run_index.drawn_with`), never the store's records, as a step page's
lineage is drawn (`store_state._lineage`). For each store and key the pipeline's runs read or wrote, a table: one row
per read or write, in recorded time order (the step receipt's time, `run_index.recorded_at`), with its run and step,
whether it read, wrote or found nothing, the value's digest, the version where the store gave one, and the flags read
from the record (`memory_lineage.flags`). A run's rows are linked to its step's page. Equal digests in one table are
equal recorded values: the page says "equal digest", never "came from".

Above the tables: how many of the runs' inputs carry a recorded, declared trust class, with their store reads apart
(`memory_lineage.coverage`), and, per store, what it reports of its own ids and versions (`STORE_IDS`).
"""

from __future__ import annotations

from html import escape

from onetrace_console import chips

TITLE = "Memory across its runs"
LEAD = (
    "Each store and key this pipeline's runs read or wrote, every read and write in the order its step was recorded. "
    "Rows with an equal digest hold equal recorded values: equality, not a cause."
)
#: The page's head as its screen draws it: the stores in its eyebrow, its title, and one short grey line.
H1 = "Memory across runs"
SUBTITLE = "What each run read and wrote, in order, and which writes deserve a second look."
#: Each key's finding, read from its rows alone: how many values were written, whether the first writer held up, and
#: how many later runs read an equal value.
VALUES = {1: "One value."}
VALUES_MANY = "{n} values."
FIRST_UNHELD = " Its first writer didn't hold up, and {n} later {runs} read {what}."
LATER_READ = " {n} later {runs} read {what}."
WROTE_FIRST_UNHELD = "{run} didn't hold up and wrote the value first."
WROTE_FIRST = "{run} wrote the value first."
A_FLAG = "A flag is a reason to look, not proof the value is wrong."
VALUE_TILE, READERS_TILE, FLAGGED = "Value", "Readers", "{n} flagged"
#: Each key's readers: the runs after its first writer that read an equal value.
READERS_HEAD = "Runs that read the value {run} wrote"
READERS_COUNT = "{n} later {runs} read an equal value"
READERS_NOTE = (
    "A list to check, run by run. An equal digest alone is not grounds for an incident. "
    "That is decided on each run's own record."
)
LINEAGE_HEAD = "Lineage"
LINEAGE_LINE = "Linked by equal digest · oldest first · select a run"
FLAGS_HEAD = "The flags, from the record alone"
FLAGS_KEY = (
    (
        "unheld",
        "Written by a run that didn't hold up",
        "Contradicts its record, failed a check, was refused or is an incident. Later readers inherit the flag.",
    ),
    (
        "inherited",
        "Written after reading a flagged value",
        "The run read a value with a flag, then wrote. Only its writes after that read carry it; its own record is "
        "judged on its own pages.",
    ),
    (
        "untrusted",
        "Written after untrusted input",
        "A step of the same run read input recorded as externally sourced. Not proof the text was copied.",
    ),
    (
        "unknown",
        "Written after input of unknown trust",
        "Weaker: the input carries no recorded class, or one its stage marks undeclared.",
    ),
)
FLAG_NONE = "None in this pipeline."
STORE_NOTE = "A store reached without a hook or a declaration is not seen."
#: How many rows one key's table shows; the most recent are kept, and the page says how many it leaves out.
ROWS = 200
NO_FLAG = "None"
EVENT_LOG = "Event log · {n} reads and writes"
EVENT_ORDER = "In the order each step was recorded"
NOT_INDEXED = "This console's run index holds no store reads or writes for these runs yet."
#: What 0.9.x's Recorder API records where a trust class isn't stated.
RECORDER_09 = (
    "Records made with onetrace 0.9.x's Recorder API record an unstated trust class as operator-authored, unmarked: "
    "such records can over-state trust."
)
#: What each store onetrace-auto 0.9.1 hooks reports of its own ids and versions, by the store's name as recorded.
STORE_IDS = (
    (
        "langgraph:InMemoryStore",
        "its id is the namespace and key, kept by digest in the key; its version is the item's updated_at, on a get",
    ),
    ("langgraph:", "its id is the namespace and key, or the thread, kept by digest in the key"),
    ("mem0:", "its id is the memory's id, kept by digest in the key; its version is updated_at, on a get"),
    ("letta:", "its id is a block's or an agent's, kept by digest in the key; a passage's version is its updated_at"),
    ("zep:", "its id is the thread's, kept by digest in the key; it reports no version"),
)
NO_IDS = "this store reports no id or version of its own here: the link is by equal digest alone"


def _finding(rows: list, found: dict, unheld, store_name: str, key: str) -> str:
    """The key's finding card, from its rows: the values written, the first writer and whether it held up, and the
    later runs that read an equal value, with how many of those reads are flagged."""
    from onetrace_console import memory_lineage as ml
    from onetrace_console.finding_card import TAG
    from onetrace_console.store_state import fingerprint_html
    from onetrace_console.words import named

    writes = [(run, step, e) for _at, run, step, side, e in rows if side != "read" and isinstance(e.get("digest"), str)]
    if not writes:
        return ""
    digests = list(dict.fromkeys(e["digest"] for _r, _s, e in writes))
    first_run, _fs, first = writes[0]
    first_at = next(i for i, r in enumerate(rows) if r[4] is first)
    readers, flagged = {}, set()
    for _at, run, step, side, e in rows[first_at + 1 :]:
        if (
            side == "read"
            and e.get("found") != "false"
            and e.get("digest") in digests
            and run["key"] != first_run["key"]
        ):
            readers[run["key"]] = run
            fl = found.get((run["key"], str(step.get("index", "")), "read", f"{store_name} {key}"), set())
            if fl & {ml.READ_FROM_UNHELD, ml.WRITTEN_BY_UNHELD, ml.READ_FROM_INHERITED, ml.INHERITED}:
                flagged.add(run["key"])
    n, r = len(digests), len(readers)
    what = "the same value" if n == 1 else "an equal value"
    head = VALUES.get(n, VALUES_MANY.format(n=n)) + (FIRST_UNHELD if first_run["key"] in unheld else LATER_READ).format(
        n=r, runs="run" if r == 1 else "runs", what=what
    )
    who = f'<span class="mono" data-words="record">{named(str(first_run.get("run_id", "")))}</span>'
    line = escape(WROTE_FIRST_UNHELD if first_run["key"] in unheld else WROTE_FIRST).replace("{run}", who)
    return (
        f'<section class="memory-finding" data-section="memory-finding"><p class="finding-tag">{escape(TAG)}</p>'
        f'<h2>{escape(head.strip())}</h2><p>{line} {escape(A_FLAG)}</p><div class="tiles">'
        f'<div class="tile" data-tile="value"><span>{escape(VALUE_TILE)}</span>{fingerprint_html(digests[0], words="record")}</div>'
        f'<div class="tile" data-tile="readers"><span>{escape(READERS_TILE)}</span>'
        f"<strong{' class="bad"' if flagged else ''}>{escape(FLAGGED.format(n=len(flagged)))}</strong></div></div></section>"
    )


def _readers(rows: list, store_name: str, key: str) -> str:
    """The key's readers card: the runs after its first writer that read a value equal to one written here."""
    from onetrace_console.words import named

    writes = [(run, e) for _at, run, _step, side, e in rows if side != "read" and isinstance(e.get("digest"), str)]
    if not writes:
        return ""
    first_run, first = writes[0]
    digests = {e["digest"] for _r, e in writes}
    at = next(i for i, r in enumerate(rows) if r[4] is first)
    readers: dict[str, dict] = {}
    for _at, run, _step, side, e in rows[at + 1 :]:
        if (
            side == "read"
            and e.get("found") != "false"
            and e.get("digest") in digests
            and run["key"] != first_run["key"]
        ):
            readers.setdefault(run["key"], run)
    if not readers:
        return ""
    n = len(readers)
    who = f'<span class="mono" data-words="record">{named(str(first_run.get("run_id", "")))}</span>'
    chips = "".join(
        f'<li class="reader" data-run="{escape(k, quote=True)}"><span class="mono" data-words="record">'
        f"{named(str(r.get('run_id', '')))}</span></li>"
        for k, r in readers.items()
    )
    return (
        f'<section class="memory-readers" data-section="memory-readers"><h4>{escape(READERS_HEAD).replace("{run}", who)}</h4>'
        f'<p><strong class="count">{n}</strong> {escape(READERS_COUNT.format(n=n, runs="run" if n == 1 else "runs")[len(str(n)) + 1 :])}</p>'
        f'<ul class="readers">{chips}</ul><p class="note">{escape(READERS_NOTE)}</p></section>'
    )


def _flags_key(found: dict) -> str:
    from onetrace_console import memory_lineage as ml

    seen = set().union(*found.values()) if found else set()
    flag_of = {
        "unheld": ml.WRITTEN_BY_UNHELD,
        "inherited": ml.INHERITED,
        "untrusted": ml.AFTER_UNTRUSTED,
        "unknown": ml.AFTER_UNKNOWN,
    }
    items = "".join(
        f'<li data-flag-key="{k}"><b>{escape(t)}</b> {escape(w)}'
        + ("" if flag_of[k] in seen else f' <span class="note">{escape(FLAG_NONE)}</span>')
        + "</li>"
        for k, t, w in FLAGS_KEY
    )
    return f'<section class="flags-key" data-section="flags-key"><h2>{escape(FLAGS_HEAD)}</h2><ul class="plain">{items}</ul></section>'


#: The download of each run's memory-flags file (`memory_flags`): written beside the pages, at the default hops.
DOWNLOADS_HEAD = "Download the flags"
DOWNLOADS_LINE = (
    "For each run here, its memory-flags file (onetrace-console-memory-flags/1, JSON): the runs within {hops} hops "
    "up and down that the console judged, and each flagged write with what the flag rests on. A run the file doesn't "
    "list was not judged."
)


def runs_with_state(pipeline, index: dict) -> list[dict]:
    """The pipeline's runs that read or wrote a store, in the index's order: the runs the tab offers a file for."""
    keys = {r.key for r in pipeline.runs}
    return [
        r
        for r in index.get("runs") or []
        if r.get("key") in keys and any(s.get("state_reads") or s.get("state_writes") for s in r.get("steps") or [])
    ]


def _downloads(pipeline, index: dict) -> str:
    from onetrace_console import memory_flags
    from onetrace_console import memory_lineage as ml

    items = "".join(
        f'<li><a href="{escape(memory_flags.href(r["key"]), quote=True)}" download data-memory-flags="{escape(r["key"], quote=True)}">'
        f'<span class="mono">{escape(str(r.get("run_id", "")))}</span></a></li>'
        for r in runs_with_state(pipeline, index)
    )
    return (
        f'<section data-section="memory-flags-download"><h2>{escape(DOWNLOADS_HEAD)}</h2>'
        f'<p class="sub">{escape(DOWNLOADS_LINE.format(hops=ml.DEFAULT_HOPS))}</p><ul class="plain">{items}</ul></section>'
    )


def page_href(label: str) -> str:
    return f"pipeline-{label.lower()}-memory.html"


def _store_ids(store_name: str) -> str:
    return next((said for prefix, said in STORE_IDS if store_name.startswith(prefix)), NO_IDS)


def holds_state(pipeline, index: dict | None) -> bool:
    """Whether any of the pipeline's runs, as the index holds them, read or wrote a store."""
    if not index:
        return False
    keys = {r.key for r in pipeline.runs}
    return any(
        step.get("state_reads") or step.get("state_writes")
        for run in index.get("runs") or []
        if run.get("key") in keys
        for step in run.get("steps") or []
    )


def _rows(pipeline, index: dict) -> dict[tuple[str, str], list[tuple]]:
    """(store, key) -> each (recorded, run, step, side, entry), in recorded time order."""
    from onetrace_console import memory_lineage as ml

    keys = {r.key for r in pipeline.runs}
    out: dict[tuple[str, str], list[tuple]] = {}
    for run in index.get("runs") or []:
        if run.get("key") not in keys:
            continue
        for step in run.get("steps") or []:
            for side, member in (("read", "state_reads"), ("write", "state_writes")):
                for e in step.get(member) or []:
                    if isinstance(e, dict) and isinstance(e.get("store"), str):
                        out.setdefault((e["store"], ml._key(e)), []).append(
                            (e.get("recorded") or "", run, step, side, e)
                        )
    for rows in out.values():
        rows.sort(key=lambda r: (r[0] == "", r[0]))
    return out


def _said(side: str, e: dict) -> str:
    if side == "read":
        return "read, found nothing" if e.get("found") == "false" else "read"
    return "wrote"


def render(pipeline, store, *, generated_at: str, unheld: set[str] | None = None) -> str:
    """The pipeline's Memory tab. `unheld`: the runs that didn't hold up, read from `store` where not given."""
    from onetrace_console import memory_graph_svg, run_index
    from onetrace_console import memory_lineage as ml
    from onetrace_console.pipeline_pages import _tag, named, with_tabs
    from onetrace_console.pipeline_pages import page_href as pipeline_href
    from onetrace_console.render import _document
    from onetrace_console.stage_pages import stage_page
    from onetrace_console.store_state import fingerprint_html
    from onetrace_console.words import generated_footer, scroll_region, time_html

    index = run_index.drawn_with()
    head = (
        f'<p class="crumbs" data-section="crumbs"><a href="pipelines.html">Pipelines</a> / '
        f'<a href="{_tag(pipeline_href(pipeline.label))}">{named(pipeline)}</a> / {escape(TITLE)}</p>'
        f'<h1>{named(pipeline)} · {escape(TITLE)}</h1><p data-section="what">{escape(LEAD)}</p>'
    )
    if index is None or index.get(run_index.LINEAGE) != "state_writes":
        body = head + f'<p data-memory-tab="not-indexed">{escape(NOT_INDEXED)}</p>' + generated_footer(generated_at)
        return with_tabs(
            _document(f"{pipeline.label} · {TITLE}", f'<div class="cp" data-view="memory-tab">{body}</div>'),
            pipeline,
            "Memory",
        )
    cov = ml.coverage(index, [r.key for r in pipeline.runs])
    unheld = ml.didnt_hold_up(store) if unheld is None else unheld
    found = ml.flags(index, unheld)
    coverage = (
        f'<section data-section="memory-coverage"><h2>Trust classes</h2>'
        f'<p data-coverage="inputs">Inputs with a recorded trust class: {cov["classified"]} of {cov["inputs"]}'
        + (f" ({cov['unknown']} of unknown trust: none recorded, or marked undeclared)" if cov["unknown"] else "")
        + "."
        + "</p>"
        f'<p data-coverage="store-reads">Store reads: {cov["store_reads"]}. A store read carries no trust class in the '
        "record's format; its trust is its writer's, by lineage.</p>"
        f'<p class="nonclaim" data-coverage="recorder-09">{escape(RECORDER_09)}</p></section>'
    )
    tables: list[str] = []
    stores_seen: dict[str, None] = {}
    for (store_name, key), rows in sorted(_rows(pipeline, index).items()):
        stores_seen[store_name] = None
        shown = rows[-ROWS:]
        trs = []
        for at, run, step, side, e in shown:
            flags = sorted(found.get((run["key"], str(step.get("index", "")), side, f"{store_name} {key}"), ()))
            href = f"runs/{run['key']}/{stage_page(str(step.get('index', '')))}"
            value = (
                fingerprint_html(str(e["digest"]), words="record")
                if isinstance(e.get("digest"), str)
                else '<span data-words="record">no digest recorded</span>'
            )
            #: A version that is a time (a store's updated_at) in `<time>`, as every time a page shows.
            said = str(e.get("version", "not recorded"))
            version = chips.not_observed(said) or time_html(said)
            trs.append(
                f'<tr data-memory-row="{escape(side, quote=True)}" data-run="{escape(run["key"], quote=True)}">'
                f"<td>{time_html(at) if at else 'not recorded'}</td>"
                f'<td><a href="{escape(href, quote=True)}"><span class="mono">{escape(str(run.get("run_id", "")))}'
                f"</span></a>, step {escape(str(step.get('index', '')))}</td>"
                f"<td>{escape(_said(side, e))}</td><td>{value}</td><td>{version}</td>"
                f"<td>{'<br>'.join(f'<span data-flag>{escape(f)}</span>' for f in flags) or escape(NO_FLAG)}</td></tr>"
            )
        left = len(rows) - len(shown)
        tables.append(
            f'<section data-memory-key="{escape(store_name + " " + key, quote=True)}"><h3>'
            f'<span class="mono">{escape(store_name)}</span>, key {fingerprint_html(key, words="record")}</h3>'
            + _finding(rows, found, unheld, store_name, key)
            #: The lineage, and beside it at wide widths (screen 17's right column) the readers card and, by the first
            #: key, the flags key; stacked under it when narrow.
            + '<div class="lineage-grid"><div class="lineage-main">'
            + f'<h3 class="lineage-head">{escape(LINEAGE_HEAD)}</h3><p class="sub">{escape(LINEAGE_LINE)}</p>'
            #: Drawn first: each run's read and write of this key, in order, linked by equal digest.
            + memory_graph_svg.figure(store_name, key, shown, found, index=index, unheld=unheld, n=len(tables) + 1)
            + '</div><aside class="lineage-side" data-section="lineage-side">'
            + _readers(rows, store_name, key)
            + ("" if tables else _flags_key(found))
            + "</aside></div>"
            #: The reads and writes themselves, folded: the graph above says what they show.
            + f'<details class="event-log" data-section="event-log"><summary>{escape(EVENT_LOG.format(n=len(rows)))}'
            + f'<span class="event-order">{escape(EVENT_ORDER)}</span></summary>'
            + scroll_region(
                '<table class="board" data-section="memory-key"><thead><tr><th>Recorded</th><th>Run and step</th>'
                "<th>Read or wrote</th><th>Value</th><th>Version</th><th>Flags</th></tr></thead>"
                f"<tbody>{''.join(trs)}</tbody></table>",
                f"{store_name}, every read and write",
                "memory-key",
            )
            + (f'<p data-memory-left="{left}">The {left} earliest not shown.</p>' if left else "")
            + "</details>"
            + "</section>"
        )
    ids = "".join(
        f'<li data-store-ids="{escape(s, quote=True)}"><span class="mono">{escape(s)}</span>: {escape(_store_ids(s))}'
        "</li>"
        for s in stores_seen
    )
    from onetrace_console import page_head

    head = head.replace(
        f"<h1>{named(pipeline)} · {escape(TITLE)}</h1>",
        page_head.eyebrow(" · ".join(stores_seen) or TITLE, "Pipelines") + f"<h1>{escape(H1)}</h1>",
    ).replace(
        f'<p data-section="what">{escape(LEAD)}</p>', f'<p class="sub" data-section="what">{escape(SUBTITLE)}</p>'
    )
    body = (
        head
        #: The download first, above the tables: one file for each run here, whatever the tables show of it.
        + _downloads(pipeline, index)
        + f'<section data-section="memory-keys"><h2>Each store and key</h2>{"".join(tables)}</section>'
        #: The flags key sits in the first key's side column; a pipeline with no key keeps it here.
        + ("" if tables else _flags_key(found))
        + coverage
        + f'<section data-section="memory-stores"><h2>Each store\'s own ids and versions</h2><ul>{ids}</ul></section>'
        + f'<p class="note" data-section="store-note">{escape(STORE_NOTE)}</p>'
        + page_head.truth()
        + generated_footer(generated_at)
    )
    #: The cards the screen doesn't draw, kept whole in one fold before the closing line, as a run's pages fold theirs.
    from onetrace_console import full_record

    body = full_record.fold(
        body,
        names=("memory-coverage", "memory-stores"),
        head=full_record.PIPELINE_HEAD,
        before=(r'<p class="note" data-section="truth"', r"<footer>"),
    )
    return with_tabs(
        _document(f"{pipeline.label} · {TITLE}", f'<div class="cp" data-view="memory-tab">{body}</div>'),
        pipeline,
        "Memory",
    )


#: The tab's cards: the finding with its two tiles, and the flags' key, each a card on the surface.
CSS = """
.cp section.memory-finding,.cp section.flags-key{margin:12px 0 16px;padding:16px;border:1px solid var(--line);
  border-radius:var(--r-card);background:var(--surface);color:var(--ink)}
.cp section.memory-finding .finding-tag{margin:0 0 4px;font-size:var(--fs-small);font-weight:600;letter-spacing:.06em;
  text-transform:uppercase;color:var(--cc-ink);background:var(--surface)}
.cp section.memory-finding h2,.cp section.flags-key h2{margin:0 0 6px;font-size:var(--fs-body)}
.cp section.memory-finding .tiles{display:flex;flex-wrap:wrap;gap:12px;margin:8px 0 0}
.cp section.memory-finding .tile{display:flex;flex-direction:column;gap:2px;padding:8px 12px;border:1px solid var(--line);
  border-radius:var(--r-ctl);background:var(--surface-sunk);color:var(--ink)}
.cp section.memory-finding .tile>span{font-size:var(--fs-small);text-transform:uppercase;letter-spacing:.06em;
  color:var(--ink-muted);background:var(--surface-sunk)}
.cp section.memory-finding .tile>strong.bad{align-self:flex-start;padding:2px 10px;border-radius:var(--r-pill);background:var(--bad-bg);
  color:var(--bad-ink)}
.cp details.event-log>summary{display:list-item;cursor:pointer}
.cp details.event-log>summary>.event-order{margin-left:10px}
.cp h3.lineage-head{margin:16px 0 0}
.cp .lineage-grid{display:block}
@media (min-width:1200px){.cp .lineage-grid{display:grid;grid-template-columns:minmax(0,1fr) 340px;gap:16px;
  align-items:start}.cp .lineage-side>section{margin-top:16px}}
.cp h3.lineage-head+p.sub{margin:0 0 8px;font-size:var(--fs-small);color:var(--ink-muted);background:var(--surface)}
.cp section.flags-key li{margin:4px 0}
.cp section.memory-readers{margin:12px 0;padding:16px;border-radius:var(--r-card);background:var(--nav-bg);
  color:var(--nav-ink)}
.cp section.memory-readers h4{margin:0 0 6px;color:var(--nav-ink);background:var(--nav-bg)}
.cp section.memory-readers>p{color:var(--nav-ink);background:var(--nav-bg)}
.cp section.memory-readers .count{font-size:var(--fs-h1);color:var(--nav-ink);background:var(--nav-bg)}
.cp section.memory-readers ul.readers{display:flex;flex-wrap:wrap;gap:6px;list-style:none;margin:8px 0;padding:0}
.cp section.memory-readers li.reader{padding:2px 10px;border-radius:var(--r-pill);background:var(--bad-bg);
  color:var(--bad-ink)}
.cp section.memory-readers p.note{font-size:var(--fs-small);color:var(--nav-ink-faint);background:var(--nav-bg)}
.cp>p.note[data-section=store-note]{font-size:var(--fs-small);color:var(--ink-muted);background:var(--page)}
"""
