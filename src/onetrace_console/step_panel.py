"""The step panel on a run's unsealed page (`sealed.COMPARED`), under its steps: what changed where the first difference
that matters is (`compare_view._noise_first`; the record's first where no field is marked noise), against the run the
page's pick compares it with. Every value is read from the two runs' records; nothing is inferred.

- Its head: "Step N · <step>" and "What changed at <step>?".
- Its table, the baseline's value then this run's, each row with its state:
  - the step's own JSON output fields that differ, at places whose values are a string, a number, true, false or
    null, a field marked noise and a model call's own records passed over (as `finding_card.first_field` reads them);
  - each model call's request digest and envelope, as the call's compare page reads them (`model_call_pages.levels`);
  - the first decode step whose chosen token differs, each run's token as recorded.
- "Not recorded": the call's levels neither record states, by their names on its compare page.
- "Recorded and unchanged", beside it: what the step's record rests on, up to this step: each input from outside the
  run and each store read, the same in both runs or not by its recorded digest; each call's envelope; and the model
  output's first divergence. Matching fields don't show that unrecorded ones matched, and it says so.

Where the page holds no pick, or no difference matters, there is no panel.
"""

from __future__ import annotations

from onetrace_console import chips
from onetrace_console.words import escape, hidden_header, named, scroll_region

EYEBROW = "Step {n} · {step}"
#: The head's ‹ › links to the previous and the next step's panel (their anchors, no script), and their names.
STEP_NAV = "Move between steps"
PREVIOUS = "Previous step: {step}"
NEXT = "Next step: {step}"
TITLE = "What changed at {step}?"
FIELD = "Recorded field"
BASELINE = "Baseline"
THIS_RUN = "This run"
SAME = "Same"
DIFFERS = "Differs"
SAME_OR_DIFFERS = "Same or differs"
TABLE_LABEL = "Step {n}'s fields, against the baseline"
DECODE_STEP = "Decode step {n}"
NOT_RECORDED = "Not recorded:"
UNCHANGED = "Recorded and unchanged"
UNCHANGED_LEAD = "What this step's record rests on, against the baseline"
SAME_IN_BOTH = "Same in both"
DIFFERS_IN_BOTH = "Differs"
OUTPUT_DIFFERS = "Model output: differs at decode step {n}"
UNRECORDED_NOTE = "Matching fields don't show that unrecorded ones matched."
#: The table's own output fields, at most.
FIELDS_CAP = 6


def _code(value: str) -> str:
    return f'<code data-words="record">{named(value)}</code>'


def _row(kind: str, label: str, a: str, b: str, state: str, columns: tuple[str, str]) -> str:
    """One row; `columns`, each value cell's column, said beside it where a phone stacks the cells (`td[data-label]`)."""
    tone = "cc" if state == DIFFERS else "ok" if state.startswith(SAME) else "neu"
    la, lb = (escape(c, quote=True) for c in columns)
    return (
        f'<tr data-row="{kind}"><td>{label}</td><td data-label="{la}">{a}</td><td data-label="{lb}">{b}</td>'
        f"<td>{chips.said_or_label(state, tone=tone)}</td></tr>"
    )


def _fields(f, at: int, marked, comparison, store) -> list[tuple[str, str, str]]:
    """(path, the baseline's value, this run's) for the step's own differing scalar output fields, in order."""
    from onetrace_console import compare_view, noise
    from onetrace_console.finding_card import NOT_IN_OUTPUT, _at, _model_call_file, _shown

    step = f.steps[at]
    quiet = [x.path for x in (marked[1] if marked is not None else []) if x.step == step.stage]
    outs_b = {str(o.get("name")): o for o in compare_view._outputs(step.b["receipt"])}
    out = []
    for oa in compare_view._outputs(step.a["receipt"]):
        ob = outs_b.get(str(oa.get("name")))
        if ob is None or oa.get("digest") == ob.get("digest") or _model_call_file(str(oa.get("name"))):
            continue
        ja = compare_view._json(compare_view._kept(store, comparison.run_a, oa.get("digest")))
        jb = compare_view._json(compare_view._kept(store, comparison.run_b, ob.get("digest")))
        if not (isinstance(ja, dict) and isinstance(jb, dict)):
            continue
        for place in noise.differences(ja, jb):
            if not place or any(noise.covers(p, place) for p in quiet):
                continue
            (va, ina), (vb, inb) = _at(ja, place), _at(jb, place)
            if isinstance(va, (dict, list)) or isinstance(vb, (dict, list)):
                continue
            out.append(
                (
                    ".".join(str(k) for k in place),
                    _shown(va) if ina else NOT_IN_OUTPUT,
                    _shown(vb) if inb else NOT_IN_OUTPUT,
                )
            )
    return out[:FIELDS_CAP]


def _calls(run, store, comparison, stage: str) -> list:
    """The model calls at `stage`, each read with its pair in `comparison` (`model_call_pages.Pair`)."""
    from onetrace_console import model_call as mc
    from onetrace_console.model_call_compare import _steps_by_name
    from onetrace_console.model_call_pages import pairs
    from onetrace_console.token_levels import _read

    try:
        step = next((s for s in _steps_by_name(run, store) if s["name"] == stage), None)
        if step is None:
            return []
        out = []
        for o in mc.outputs(step["receipt"]):
            name = str(o["name"])
            mine = _read(step, name)
            out += [p for p in pairs(run, store, stage, name, mine) if p.comparison.key == comparison.key]
        return out
    except Exception:  # noqa: BLE001 - a call that can't be read adds no row; its own page says why
        return []


def _rests_on(f, at: int) -> list[tuple[str, bool]]:
    """(what, the same in both) for each input from outside the run and each store read, up to step `at`."""
    out: list[tuple[str, bool]] = []
    for s in f.steps[: at + 1]:
        if s.a is None or s.b is None:
            continue
        ra, rb = s.a["receipt"], s.b["receipt"]
        ins_b = {str(i.get("name")): i for i in rb.get("inputs") or [] if isinstance(i, dict)}
        for i in ra.get("inputs") or []:
            if not isinstance(i, dict) or i.get("trust_class") != "externally-sourced":
                continue
            other = ins_b.get(str(i.get("name")))
            out.append((str(i.get("name")), other is not None and other.get("digest") == i.get("digest")))
        reads_b = {
            (str(e.get("store")), str(e.get("key") or e.get("key_digest"))): e
            for e in rb.get("state_reads") or []
            if isinstance(e, dict)
        }
        for e in ra.get("state_reads") or []:
            if not isinstance(e, dict):
                continue
            other = reads_b.get((str(e.get("store")), str(e.get("key") or e.get("key_digest"))))
            out.append((str(e.get("store")), other is not None and other.get("digest") == e.get("digest")))
    return out


STORE = "Store"
VALUE_DIGEST = "Value digest"
TITLE_SAME = "{step}, against the baseline"
NO_ROWS = "No field this page compares differs at this step."
OPEN_STEP = "Open the whole step: its inputs, store data and spans"
#: As the step's own page heads it (`store_state.LINEAGE_HEADING`): equal digests are equality, never "came from".
CAME_FROM = "Other runs that wrote what this step read"
THIS_STEP = "This step"
READ = "Read"
WROTE_EARLIER = "Wrote an equal value earlier"
CAME_FROM_NOTE = "A flag is a reason to look, not proof the value is wrong."
CAME_FROM_GRAPH = "The run's memory across runs"
#: Each memory flag as a short chip; its whole words are the chip's title (`memory_lineage`).
FLAG_CHIPS = {
    "written by a run that didn't hold up": "Didn't hold up",
    "read a value written by a run that didn't hold up": "Read from a run that didn't hold up",
    #: An inherited flag, its own chip: the run's own record is judged on its own pages.
    "written after reading a flagged value": "Inherited flag",
    "read a value written after a flagged read": "Read a value with an inherited flag",
    "memory written after untrusted input (not proof the text was copied)": "After untrusted input",
}
_FLAG_TONES = {"Didn't hold up": "bad", "Read from a run that didn't hold up": "bad"}


def _reads(step) -> list[tuple[dict, dict | None]]:
    """(this run's read, the baseline's read of the same store and key, or None) for each store read at `step`."""
    ra, rb = (step.a or {}).get("receipt") or {}, (step.b or {}).get("receipt") or {}

    def key(e: dict) -> tuple[str, str]:
        return str(e.get("store")), str(e.get("key") or e.get("key_digest"))

    base = {key(e): e for e in ra.get("state_reads") or [] if isinstance(e, dict)}
    return [(e, base.get(key(e))) for e in rb.get("state_reads") or [] if isinstance(e, dict)]


def _writer_step(wrun: dict, w: dict) -> dict:
    """The indexed step of `wrun` whose writes hold `w`."""
    return next((st for st in wrun.get("steps") or [] if any(x is w for x in st.get("state_writes") or [])), {})


def _chips(flags: set[str]) -> str:
    """Each flag as its chip, in the glossary's words for it (`FLAG_CHIPS`); a flag it doesn't word is said as the
    record has it, a label."""
    out = []
    for f in sorted(flags):
        word = FLAG_CHIPS.get(f) or ("After input of unknown trust" if "unknown trust" in f else f)
        attrs = f' data-flag="flag" title="{escape(f, quote=True)}"'
        tone = _FLAG_TONES.get(word, "cc")
        out.append(
            " " + (chips.pill(word, tone=tone, attrs=attrs) if word in chips.TABLE else chips.label(f, attrs=attrs))
        )
    return "".join(out)


def _came_from(run, store, step, index_str: str) -> str:
    """ "Other runs that wrote what this step read": this step's read, then each earlier write of an equal value, hop by hop, each
    with its flags (`memory_lineage`), from the index the page is drawn with; "" outside a drawing or without one."""
    from onetrace_console import memory_lineage as ml
    from onetrace_console import run_index
    from onetrace_console.viewer.page import fingerprint_html

    index = run_index.drawn_with()
    if not index or index.get(run_index.LINEAGE) != "state_writes":
        return ""
    levels = ml.upstream(index, run.key, step=index_str)
    if not levels:
        return ""
    flags = ml.flags_for(index, store)
    reads = (step.b or {}).get("receipt", {}).get("state_reads") or []
    first = next((e for e in reads if isinstance(e, dict)), {})
    rows = [
        f'<li data-hop="0"><span class="mono" data-words="record">{named(run.run_id)} · {named(step.stage)}</span> '
        f"{escape(READ)} {fingerprint_html(str(first.get('digest', '')), words='record')}"
        " " + chips.label(THIS_STEP, attrs=' data-flag="this"') + "</li>"
    ]
    for hop, found in enumerate(levels, start=1):
        for _reader, _read, wrun, w, _how in found:
            wstep = _writer_step(wrun, w)
            key = (str(wrun.get("key")), str(wstep.get("index", "")), "write", f"{w.get('store')} {ml._key(w)}")
            rows.append(
                f'<li data-hop="{hop}"><span class="mono" data-words="record">{named(str(wrun.get("run_id", "")))} · '
                f"{named(str(wstep.get('name', '')))}</span> {escape(WROTE_EARLIER)}{_chips(flags.get(key, set()))}</li>"
            )
    return (
        f'<div class="came-from" data-section="came-from"><h3>{escape(CAME_FROM)}</h3>'
        f'<ol class="plain came-from-chain">{"".join(rows)}</ol>'
        f'<p class="note">{escape(CAME_FROM_NOTE)} <a href="memory.html">{escape(CAME_FROM_GRAPH)}</a></p></div>'
    )


def _number(f, i: int) -> str:
    """Step `i`'s number, as its panel's anchor names it."""
    return str((f.steps[i].b or {}).get("index", "")) or str(i + 1)


def _nav(f, drawn: list[int], k: int) -> str:
    """The ‹ › links of the `k`th panel drawn to its neighbours' panels; at either end the button leads nowhere."""

    def link(j: int | None, mark: str, words: str) -> str:
        if j is None:
            return f'<span aria-disabled="true">{mark}</span>'
        label = escape(words.format(step=f.steps[j].stage), quote=True)
        return f'<a href="#step-panel-{escape(_number(f, j))}" aria-label="{label}">{mark}</a>'

    before = drawn[k - 1] if k > 0 else None
    after = drawn[k + 1] if k + 1 < len(drawn) else None
    return (
        f'<nav class="step-nav" aria-label="{escape(STEP_NAV, quote=True)}">'
        f"{link(before, '‹', PREVIOUS)}{link(after, '›', NEXT)}</nav>"
    )


def _panel(run, store, comparison, f, marked, i: int, *, default: bool, name_a: str, nav: str = "") -> str:
    """The panel for step `i` of the comparison's steps (`compare_view.facts`), its head's ‹ › links `nav`."""
    from onetrace_console.model_call_pages import levels, value
    from onetrace_console.viewer.page import fingerprint_html

    step = f.steps[i]
    columns = (f"{BASELINE} · {name_a}", f"{THIS_RUN} · {run.run_id}")
    rows = [
        _row("field", _code(p), _code(a), _code(b), DIFFERS, columns)
        for p, a, b in _fields(f, i, marked, comparison, store)
    ]
    for mine, base in _reads(step):
        same_store = base is not None
        rows.append(
            _row(
                "store",
                escape(STORE),
                _code(str(base.get("store"))) if base else "",
                _code(str(mine.get("store"))),
                SAME if same_store else DIFFERS,
                columns,
            )
        )
        same_value = base is not None and base.get("digest") == mine.get("digest")
        rows.append(
            _row(
                "value",
                escape(VALUE_DIGEST),
                fingerprint_html(str(base.get("digest", "")), words="record") if base else "",
                fingerprint_html(str(mine.get("digest", "")), words="record"),
                SAME if same_value else DIFFERS,
                columns,
            )
        )
    unrecorded: list[str] = []
    calls = _calls(run, store, comparison, step.stage)
    for p in calls:
        for key, label, word, kind in levels(p):
            if key == "input":
                va, vb = value(p.ra, "input.request_digest"), value(p.rb, "input.request_digest")
                rows.append(
                    _row(
                        "request",
                        escape(label),
                        fingerprint_html(str(va), words="record") if va is not None else "",
                        fingerprint_html(str(vb), words="record") if vb is not None else "",
                        word,
                        columns,
                    )
                )
            elif key == "envelope":
                rows.append(_row("envelope", escape(label), "", "", word, columns))
            elif key == "output-token" and p.token_at is not None:
                ta, tb = p.ta[p.token_at], p.tb[p.token_at]
                rows.append(
                    _row(
                        "decode",
                        escape(DECODE_STEP.format(n=p.token_at)),
                        _code(str(ta)),
                        _code(str(tb)),
                        DIFFERS,
                        columns,
                    )
                )
            if kind == "not-recorded" and label not in unrecorded:
                unrecorded.append(label)
    head = (
        f'<thead><tr><th scope="col">{escape(FIELD)}</th>'
        f'<th scope="col">{escape(BASELINE)} · <span class="mono" data-words="record">{named(name_a)}</span></th>'
        f'<th scope="col">{escape(THIS_RUN)} · <span class="mono" data-words="record">{named(run.run_id)}</span></th>'
        f"{hidden_header(SAME_OR_DIFFERS)}</tr></thead>"
    )
    table = (
        scroll_region(
            f'<table class="step-changes">{head}<tbody>{"".join(rows)}</tbody></table>',
            TABLE_LABEL.format(n=str((step.b or {}).get("index", "")) or str(i + 1)),
            f"step-changes-{str((step.b or {}).get('index', '')) or str(i + 1)}",
        )
        if rows
        else f'<p class="note" data-step-panel="no-rows">{escape(NO_ROWS)}</p>'
    )
    missing = (
        f'<p class="not-recorded" data-section="not-recorded">{escape(NOT_RECORDED)} {escape(", ".join(unrecorded))}</p>'
        if unrecorded
        else ""
    )
    rests = [
        f"<li>{_code(what)}: {escape(SAME_IN_BOTH if same else DIFFERS_IN_BOTH)}</li>" for what, same in _rests_on(f, i)
    ]
    for p in calls:
        envelope = next((w for k, _l, w, _kind in levels(p) if k == "envelope"), None)
        if envelope is not None:
            rests.append(f"<li>{escape('Envelope: model, tokenizer, runtime, settings')}: {escape(envelope)}</li>")
    for p in calls:
        if p.token_at is not None:
            rests.append(f'<li data-unchanged="output">{escape(OUTPUT_DIFFERS.format(n=p.token_at))}</li>')
    side = (
        f'<aside class="unchanged" data-section="unchanged"><h3>{escape(UNCHANGED)}</h3>'
        f'<p class="note">{escape(UNCHANGED_LEAD)}</p><ul class="plain">{"".join(rests)}</ul>'
        f'<p class="note">{escape(UNRECORDED_NOTE)}</p></aside>'
    )
    n = str((step.b or {}).get("index", "")) or str(i + 1)
    #: Its title asks what changed where a row differs; noise set aside, a step that differs in noise alone has none.
    differs = any(f">{DIFFERS}</span>" in r for r in rows)
    title = (TITLE if differs else TITLE_SAME).format(step="@S@")
    stage = _code(step.stage)
    return (
        f'<section class="step-panel" data-section="step-panel" id="step-panel-{escape(n)}"'
        + (" data-default" if default else "")
        + f">{nav}"
        + f'<p class="eyebrow" data-step-panel="step">{escape(EYEBROW.format(n=n, step="@S@")).replace("@S@", stage)}</p>'
        f"<h2>{escape(title).replace('@S@', stage)}</h2>"
        f'<div class="step-panel-body"><div class="step-panel-main">{table}{missing}'
        f"{_came_from(run, store, step, n)}</div>{side}</div>"
        f'<p class="step-open"><a href="stage-{escape(n)}.html" data-step-panel="open">{escape(OPEN_STEP)}</a></p></section>'
    )


def html(run, store, comparison) -> str:
    """Every step's panel the run holds, the one where the first difference that matters is shown by default; "" where
    the page holds no pick or no difference matters."""
    if comparison is None:
        return ""
    from onetrace_console import compare_view
    from onetrace_console.render import read_diff

    got = read_diff(comparison, store)
    if got is None:
        return ""
    f = compare_view.facts(got[0], got[1], comparison, store)
    marked = compare_view._noise_first(f, comparison, store)
    at = marked[2] if marked is not None else f.first
    if at is None or f.steps[at].a is None or f.steps[at].b is None:
        return ""
    other = store.get_run(comparison.run_a)
    name_a = other.run_id if other is not None else comparison.run_a[:12]
    drawn = [i for i, s in enumerate(f.steps) if s.a is not None and s.b is not None]
    panels = "".join(
        _panel(run, store, comparison, f, marked, i, default=(i == at), name_a=name_a, nav=_nav(f, drawn, k))
        for k, i in enumerate(drawn)
    )
    return f'<div class="step-panels" data-section="step-panels">{panels}</div>'


#: The table two thirds of the row, "Recorded and unchanged" the rest; one column on a phone.
CSS = """
.cp section.step-panel{background:var(--surface);border:1px solid var(--line);border-radius:var(--r-card);
  padding:14px 16px;margin:0 0 16px}
.cp section.step-panel .eyebrow{margin:0;font-size:var(--fs-small);letter-spacing:.06em;text-transform:uppercase;
  color:var(--ink-muted);background:var(--surface)}
.cp section.step-panel h2{margin:2px 0 12px}
.cp section.step-panel nav.step-nav{float:right;display:flex;gap:6px;margin:0 0 0 12px}
.cp section.step-panel nav.step-nav>:is(a,span){display:inline-flex;align-items:center;justify-content:center;
  width:28px;height:28px;border:1px solid var(--line);border-radius:var(--r-ctl);font-size:var(--fs-nav);line-height:1;
  text-decoration:none;color:var(--ink);background:var(--surface)}
.cp section.step-panel nav.step-nav>span[aria-disabled]{color:var(--ink-faint)}
.cp .step-panel-body{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,1fr);gap:16px}
.cp table.step-changes{width:100%;border-collapse:collapse;font-size:var(--fs-small)}
.cp table.step-changes th{text-align:left;font-weight:500;color:var(--ink-muted);background:var(--surface);
  padding:6px 8px;border-bottom:1px solid var(--line)}
.cp table.step-changes td{padding:8px;border-bottom:1px solid var(--line-soft);overflow-wrap:anywhere}
.cp table.step-changes td :is(code,span,a){font-size:var(--fs-small)}
.cp table.step-changes .pill{border-radius:var(--r-ctl);white-space:normal}
.cp table.step-changes td:last-child{min-width:5em}
.cp table.step-changes tr:has(.pill.cc) td{background:var(--cc-bg)}
.cp table.step-changes tr:has(.pill.cc) td:first-child{border-left:3px solid var(--cc-ink)}
.cp section.step-panel p.not-recorded{font-size:var(--fs-small);color:var(--ink-muted);background:var(--surface)}
.cp aside.unchanged{border:1px solid var(--line);border-radius:var(--r-card);padding:12px 14px;
  font-size:var(--fs-small);background:var(--neu-bg);color:var(--ink)}
.cp aside.unchanged h3{margin:0;font-size:var(--fs-body)}
.cp aside.unchanged .note{color:var(--ink-muted);background:var(--neu-bg)}
.cp aside.unchanged li{margin:4px 0}
@media (max-width:900px){.cp .step-panel-body{grid-template-columns:minmax(0,1fr)}}
.cp .step-panels>section.step-panel:not([data-default]):not(:target){display:none}
.cp .step-panels:has(>section.step-panel:target)>section.step-panel[data-default]:not(:target){display:none}
.cp section.step-panel .step-open{margin:12px 0 0;font-size:var(--fs-small);background:var(--surface)}
.cp div.came-from{border:1px solid var(--line);border-radius:var(--r-card);padding:12px 14px;margin:12px 0 0;
  font-size:var(--fs-small);background:var(--surface)}
.cp div.came-from h3{margin:0 0 8px;font-size:var(--fs-body)}
.cp ol.came-from-chain{list-style:none;margin:0;padding:0}
.cp ol.came-from-chain>li{border:1px solid var(--line);border-radius:var(--r-ctl);padding:8px 10px;margin:6px 0;
  overflow-wrap:anywhere}
.cp ol.came-from-chain>li[data-hop="1"]{margin-left:20px}
.cp ol.came-from-chain>li[data-hop="2"]{margin-left:40px}
.cp ol.came-from-chain>li[data-hop="3"]{margin-left:60px}
.cp ol.came-from-chain>li:not([data-hop="0"])::before{content:"↳ ";color:var(--ink-muted)}
.cp div.came-from .note{color:var(--ink-muted);background:var(--surface)}
"""
