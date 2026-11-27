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
        return f'<p data-finding="first"><a href="{here}#first-difference">{said}</a></p>'
    f = compare_view.facts(got[0], got[1], comparison, store)
    if f.first is None:
        return f'<p data-finding="first">{escape(NO_RECORDED_CHANGE)}</p>'
    here = "" if on_page else f"{up}diff/{escape(comparison.key, quote=True)}.html"
    s = f.steps[f.first]
    step = f"<code>{escape(s.stage)}</code>"
    marked = compare_view._noise_first(f, comparison, store)
    if marked is None:
        return f'<p data-finding="first"><a href="{here}#first-difference">{escape(FIRST_DIFFERS)} {step}</a></p>'
    out = f'<p data-finding="first"><a href="{here}#first-difference">{escape(FIRST_DIFFERS_RECORD)} {step}</a></p>'
    at = marked[2]
    if at is not None and at != f.first:
        out += (
            f'<p data-finding="noise"><a href="{here}#noise">{escape(compare_view.NOISE_POINTS_TO)} '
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
