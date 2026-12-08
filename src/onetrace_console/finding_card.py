"""The finding card: a comparison's answer in a few lines, each restating its comparison page and linking to the part
that says it. It finds nothing new. It heads each comparison page, and each stored comparison of a run on that run's
unsealed page (`sealed.COMPARED`).

- The tag says the card is from the record, with no AI summary, and covers every line of it.
- "Compared with <run>", linked to that run.
- A pair whose records don't agree, or couldn't be checked, shows its integrity line first and no headline.
- Otherwise the headline (`render.short_headline`), then where it first differs: "in the record" where the pair's
  pipeline marks noise fields, with the line naming where it first differs once they are set aside
  (`compare_view.NOISE_POINTS_TO`), and the noise section's own note (`noise.NOT_THE_RECORD`).
- What kind of change (`first_kind.line`), each run's record state (`records.said`), and a demo run's signature:
  "Signed with the demo key", whether this console's own check checked it, and what the demo key shows.

Words: "No recorded change", never "no change"; "Differs", never "wrong"; nothing a row or receipt doesn't say.
"""

from __future__ import annotations

import re

from onetrace_console.words import escape

TAG = "From the record · no AI summary"
TAG_COVERS = "Every line of this card is read from the comparison's page and the runs' own records."
COMPARED_WITH = "Compared with"
FIRST_DIFFERS = "First differs at"
FIRST_DIFFERS_RECORD = "First differs in the record at"
NO_RECORDED_CHANGE = "No recorded change"
SIGNED_DEMO = "Signed with the demo key"
CHECKED_HERE = "checked here: yes"
NOT_CHECKED_HERE = "not checked on this page"
DEMO_KEY_LINE = "The demo key signs every demo run: it shows the demo built this run, not who ran it."
WITHHELD = "No verdict is shown: {said}"
#: The card's large line, above the record's headline: the first JSON output field that differs where the first
#: difference that matters is, this run's value and the baseline's, each as recorded; no total or ratio is said.
VALUES_LINE = "{path}: {b} in this run, {a} in the baseline"
NOT_IN_OUTPUT = "not recorded"
#: Where the pair's pipeline marks noise fields: the two rows' labels.
RAW_RECORD = "Raw record"
NOISE_ASIDE = "Noise set aside"


def _shown(value) -> str:
    """A field's value as recorded: a string as it is, anything else as its JSON."""
    import json

    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def _at(value, place: tuple):
    for key in place:
        if isinstance(value, dict) and key in value:
            value = value[key]
        elif isinstance(value, list) and isinstance(key, int) and key < len(value):
            value = value[key]
        else:
            return None, False
    return value, True


def _model_call_file(name: str) -> bool:
    """A model call's record (`model_call.NAME`) or its tokens file (`<record>.steps.json`)."""
    from onetrace_console.model_call import NAME

    return bool(
        NAME.fullmatch(name) or (name.endswith(".steps.json") and NAME.fullmatch(name[: -len(".steps.json")] + ".json"))
    )


def first_field(comparison, store) -> tuple[str, str, str, str] | None:
    """(step, the field's path, the baseline's value, this run's) for the first JSON output field that differs where
    the first difference that matters is (`compare_view._noise_first`: noise fields set aside where the pair's
    pipeline marks them; the record's first difference otherwise), in the step's own outputs (a model call's record and
    its tokens file, shown on the call's pages, passed over), at the first place whose values are a string, a number,
    true, false or null on each side, a field marked noise passed over; each value as recorded, "not recorded" where its output has no such field. None where that step's outputs aren't JSON objects
    both runs kept, or where nothing there differs but noise."""
    from onetrace_console import compare_view, noise
    from onetrace_console.render import read_diff

    got = read_diff(comparison, store)
    if got is None:
        return None
    f = compare_view.facts(got[0], got[1], comparison, store)
    if f.first is None:
        return None
    marked = compare_view._noise_first(f, comparison, store)
    at = marked[2] if marked is not None else f.first
    if at is None:
        return None
    step = f.steps[at]
    if step.a is None or step.b is None:
        return None
    quiet = [x.path for x in (marked[1] if marked is not None else []) if x.step == step.stage]
    outs_b = {str(o.get("name")): o for o in compare_view._outputs(step.b["receipt"])}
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
            return (
                step.stage,
                ".".join(str(k) for k in place),
                _shown(va) if ina else NOT_IN_OUTPUT,
                _shown(vb) if inb else NOT_IN_OUTPUT,
            )
    return None


def _values_line(comparison, store) -> str:
    """`VALUES_LINE` for the pair's first differing field, in large type: this run's value in the bad tone, the
    baseline's in the good one, each as recorded; "" where there is no such field."""
    from onetrace_console.words import named

    got = first_field(comparison, store)
    if got is None:
        return ""
    step, path, a, b = got
    marks = {
        "@P@": f'<code data-words="record" title="{escape(step, quote=True)}">{named(path)}</code>',
        "@B@": f'<b class="value-run" data-words="record">{named(b)}</b>',
        "@A@": f'<b class="value-base" data-words="record">{named(a)}</b>',
    }
    line = escape(VALUES_LINE.format(path="@P@", a="@A@", b="@B@"))
    for mark, part in marks.items():
        line = line.replace(mark, part, 1)
    return f'<p class="finding-values" data-finding="values">{line}</p>'


def _signed_demo(run, store) -> str | None:
    """Where this console's own check found the run signed with the packaged demo key: whether it checked it ("yes"),
    or not (None where the run isn't signed with it)."""
    from onetrace_console.demo_store.keys import TRUSTED_LABEL
    from onetrace_console.info_mark import rows_of
    from onetrace_console.pages import _envelope

    try:
        rows = rows_of(_envelope(run, store, required=False))
    except Exception:  # noqa: BLE001 - a check that can't be read says nothing of a signature
        return None
    signed = [r for r in rows if str(r.get("name", "")).startswith("signatures/")]
    if any(TRUSTED_LABEL in str(r.get("detail", "")) for r in signed):
        ok = any(str(r.get("result", "")) == "PASS" and TRUSTED_LABEL in str(r.get("detail", "")) for r in signed)
        return CHECKED_HERE if ok else NOT_CHECKED_HERE
    return None


def _first(comparison, store, on_page: bool, up: str) -> str:
    """Where it first differs: in the record, and, where noise fields are set aside and move it, where then."""
    from onetrace_console import compare_view, noise
    from onetrace_console.render import read_diff

    got = read_diff(comparison, store)
    if got is None:
        return ""
    here = "" if on_page else f"{up}diff/{escape(comparison.key, quote=True)}.html"
    frontier = tuple(getattr(got[0], "first_difference_frontier", ()) or ())
    if frontier:
        #: A graph: its frontier, read first. One node is named; several are every one, in onetrace's order.
        from onetrace_console.short_answer import FRONTIER

        nodes = ", ".join(f"<code>{escape(n)}</code>" for n in frontier)
        said = (
            f"{escape(FIRST_DIFFERS)} {nodes}"
            if len(frontier) == 1
            else escape(FRONTIER.format(n=len(frontier))) + nodes
        )
        return f'<p class="finding-row" data-finding="first"><a href="{here}#first-difference">{said}</a></p>'
    f = compare_view.facts(got[0], got[1], comparison, store)
    if f.first is None:
        return f'<p class="finding-row" data-finding="first">{escape(NO_RECORDED_CHANGE)}</p>'
    here = "" if on_page else f"{up}diff/{escape(comparison.key, quote=True)}.html"
    s = f.steps[f.first]
    step = f"<code>{escape(s.stage)}</code>"
    marked = compare_view._noise_first(f, comparison, store)
    if marked is None:
        return (
            f'<p class="finding-row" data-finding="first"><a href="{here}#first-difference">'
            f"{escape(FIRST_DIFFERS)} {step}</a></p>"
        )
    label = f'<span class="finding-label">{escape(RAW_RECORD)}</span> '
    out = (
        f'<p class="finding-row" data-finding="first">{label}<a href="{here}#first-difference">'
        f"{escape(FIRST_DIFFERS_RECORD)} {step}</a></p>"
    )
    at = marked[2]
    if at is not None and at != f.first:
        out += (
            f'<p class="finding-row noise" data-finding="noise"><span class="finding-label">{escape(NOISE_ASIDE)}</span> '
            f'<a href="{here}#noise">{escape(compare_view.NOISE_POINTS_TO)} '
            f"<code>{escape(f.steps[at].stage)}</code></a>. {escape(noise.NOT_THE_RECORD)}</p>"
        )
    return out


def render(comparison, store, *, on_page: bool, up: str) -> str:
    """The card for `comparison`. `on_page`: drawn on its own comparison page (links stay on the page); `up`: the way
    from the page it is drawn on to the site's root."""
    from onetrace_console import first_kind, records
    from onetrace_console.render import read_diff, short_headline

    a, b = store.get_run(comparison.run_a), store.get_run(comparison.run_b)
    here = "" if on_page else f"{up}diff/{escape(comparison.key, quote=True)}.html"
    other = a if a is not None else None
    name = escape(other.run_id) if other is not None else escape(comparison.run_a[:12])
    parts = [
        f'<p class="card-tag" data-finding="tag"><a href="{here}#compare-first">{escape(TAG)}</a> '
        f'<span class="note">{escape(TAG_COVERS)}</span></p>',
        f'<p data-finding="pair">{escape(COMPARED_WITH)} <a href="{up}runs/{escape(comparison.run_a, quote=True)}/case.html">'
        f'<span class="mono" data-words="record">{name}</span></a></p>',
    ]
    unchecked = records.unchecked_sides(comparison, store)
    states = []
    for side in (a, b):
        if side is not None:
            states.append(
                f'<li><a href="{up}runs/{escape(side.key, quote=True)}/case.html#integrity">'
                f'<span class="mono" data-words="record">{escape(side.run_id)}</span></a>: '
                f"{escape(records.said(side, store))}</li>"
            )
    if unchecked:
        said = "; ".join(f"{role}: {records.LABEL[records.COULDNT]}" for role, _r in unchecked)
        parts.append(f'<p data-finding="integrity">{escape(WITHHELD.format(said=said))}</p>')
        parts.append(f'<ul class="plain" data-finding="records">{"".join(states)}</ul>')
    else:
        headline = short_headline(comparison, store)
        if headline:
            shown = re.sub(r"`([^`]*)`", lambda m: f"<code>{escape(m.group(1))}</code>", escape(headline))
            #: Above it, in large type, the first field that differs where the difference that matters is, and its
            #: two recorded values; the record's headline under it, in body type.
            parts.append(_values_line(comparison, store))
            parts.append(f'<p class="headline" data-finding="headline"><a href="{here}#compare-first">{shown}</a></p>')
        parts.append(_first(comparison, store, on_page, up))
        got = read_diff(comparison, store)
        kind = first_kind.line(got[0], comparison, store) if got is not None else ""
        if kind:
            parts.append(
                f'<p data-finding="kind"><a href="{here}#first-kind">{escape(re.sub(r"<[^>]+>", "", kind))}</a></p>'
            )
        parts.append(f'<ul class="plain" data-finding="records">{"".join(states)}</ul>')
    for side in (a, b):
        if side is None:
            continue
        checked = _signed_demo(side, store)
        if checked is not None:
            parts.append(
                f'<p data-finding="signed"><a href="{up}runs/{escape(side.key, quote=True)}/receipt.html#pills">'
                f'<span class="mono" data-words="record">{escape(side.run_id)}</span></a>: {escape(SIGNED_DEMO)} '
                f"({escape(checked)}). {escape(DEMO_KEY_LINE)}</p>"
            )
    return f'<section class="finding-card" data-section="finding-card">{"".join(parts)}</section>'


def heading(page: str, card: str) -> str:
    """`page` with the card under its header (the line naming the two runs), just before the first difference; where
    the page draws none (a pair withheld), under its tabs, or first in its main."""
    from onetrace_console.sealed import _element

    m = re.search(r'<\w+\b[^>]*data-section="compare-first"', page)
    if m:
        return page[: m.start()] + card + page[m.start() :]
    m = re.search(r'<(\w+)\b[^>]*data-section="views"', page)
    if m:
        end = _element(page, m.start(), m.group(1))
        return page[:end] + card + page[end:]
    at = page.find("<main>")
    return page if at < 0 else page[: at + len("<main>")] + card + page[at + len("<main>") :]


#: The card's look, wherever it is drawn: the tag line in small amber capitals, its note in small grey; the headline
#: in large type; where it first differs as boxed rows, the noise row in amber; the records' and signatures' lines
#: small and muted.
CSS = """
.cp section.finding-card .card-tag>a{font-size:var(--fs-small);font-weight:600;letter-spacing:.06em;
  text-transform:uppercase;color:var(--cc-ink);background:var(--surface);text-decoration:none}
.cp section.finding-card .card-tag .note{display:block;font-size:var(--fs-small);color:var(--ink-muted);
  background:var(--surface)}
.cp section.finding-card .headline{font-size:20px;font-weight:600;line-height:1.3;margin:6px 0}
.cp section.finding-card .finding-values{font-size:20px;font-weight:600;line-height:1.3;margin:6px 0 2px}
.cp section.finding-card .finding-values code{font-size:var(--fs-body)}
.cp section.finding-card .value-run{color:var(--bad-ink)}
.cp section.finding-card .value-base{color:var(--ok-ink)}
.cp section.finding-card .finding-values+.headline{font-size:var(--fs-body);font-weight:400;margin:0 0 8px}
.cp section.finding-card .finding-row{border:1px solid var(--line);border-radius:var(--r-ctl);padding:8px 12px;
  margin:6px 0}
.cp section.finding-card .finding-row.noise{background:var(--cc-bg);color:var(--cc-ink);border-color:var(--cc-ink)}
.cp section.finding-card .finding-label{font-size:var(--fs-small);font-weight:600;letter-spacing:.06em;
  text-transform:uppercase;margin-right:10px}
.cp section.finding-card [data-finding="records"]{font-size:var(--fs-small);color:var(--ink-muted);
  background:var(--surface)}
.cp section.finding-card [data-finding="signed"]{font-size:var(--fs-small);color:var(--ink-muted);
  background:var(--surface)}
"""
