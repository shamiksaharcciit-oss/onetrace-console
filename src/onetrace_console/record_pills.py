"""The record's pills in the top bar of a run's served page, before Copy link: what the run's record says, in the
words its own pages say it. The record's state (`records.LABEL`, in its tone); "Demo key" where the run is signed with
the demo key and this console's own check checked it (`finding_card`); "Not anchored" where the record carries no
anchor, as the runs list reads it (`pages.run_answers`), in no warning tone: not anchored is not a fault.

Only on a run's own pages (`runs/<key>/...`) as served. A sealed page has no top bar, so none of this reaches it.
"""

from __future__ import annotations

import re

DEMO_KEY = "Demo key"
NOT_ANCHORED = "Not anchored"
_RUN_PAGE = re.compile(r"runs/([0-9a-f]{64})/[^/]+")


def _pill(tone: str, kind: str, words: str) -> str:
    from onetrace_console import chips

    return chips.pill(words, tone=tone, attrs=f' data-pill="{kind}"')


def record_chip(run, store, kind: str = "pill") -> str:
    """The record's state (`records.LABEL`), in its tone: the top bar's first pill (`kind` "pill") and the chip beside
    a run's title (`kind` "chip", `run_head`), one function, so the two can't disagree. It says whether the record
    holds together, not onetrace's verdict on the run."""
    from onetrace_console import chips, records, tones

    state = records.state(run, store)
    #: The chip beside the title is marked `data-title-chip`: `data-chip` is the table's slug, which every chip carries.
    mark = ' data-pill="record"' if kind == "pill" else ' data-title-chip="record"'
    return chips.pill(records.CHIP_WORD[state], tone=tones.tone(tones.RUNG, state), attrs=mark)


def html(run, store) -> str:
    """The pills for `run`."""
    from onetrace_console import finding_card, pages

    out = [record_chip(run, store)]
    if finding_card._signed_demo(run, store) == finding_card.CHECKED_HERE:
        out.append(_pill("neu", "demo-key", DEMO_KEY))
    if pages.run_answers(run, store)["anchored"] == "not-anchored":
        out.append(_pill("neu", "not-anchored", NOT_ANCHORED))
    return f'<p class="record-pills" data-frame="pills">{" ".join(out)}</p>'


def for_page(rel: str, store) -> str:
    """The pills for the run whose page `rel` is; "" for any other page, with no store, or where the run can't be read."""
    m = _RUN_PAGE.fullmatch(rel)
    if m is None or store is None:
        return ""
    try:
        run = store.get_run(m.group(1))
        return html(run, store) if run is not None else ""
    except Exception:  # noqa: BLE001 - a record that can't be read has no pills; its page says why
        return ""


#: In the top bar, before the controls, from 1300 px, the breadcrumb then keeping 700 px clear of them both (the
#: controls about 330, the pills about 300); narrower, the trail's step 3 says the record's state.
CSS = """
nav.frame [data-frame=pills]{margin:0 6px 0 0;display:flex;gap:6px;align-items:center}
nav.frame [data-frame=pills] .pill{display:inline-block;font-size:var(--fs-small);font-weight:500;padding:3px 9px;
  border-radius:var(--r-pill);white-space:nowrap}
nav.frame [data-frame=pills] .pill.ok{background:var(--ok-bg);color:var(--ok-ink)}
nav.frame [data-frame=pills] .pill.bad{background:var(--bad-bg);color:var(--bad-ink)}
nav.frame [data-frame=pills] .pill.cc{background:var(--cc-bg);color:var(--cc-ink)}
nav.frame [data-frame=pills] .pill.neu{background:var(--neu-bg);color:var(--neu-ink)}
@media (max-width:1299px){nav.frame [data-frame=pills]{display:none}}
@media (min-width:1300px){.shell:has(nav.frame [data-frame=pills])>main>.cp>p.crumbs[data-section=crumbs]{
  max-width:calc(100% - 700px)}}
"""
