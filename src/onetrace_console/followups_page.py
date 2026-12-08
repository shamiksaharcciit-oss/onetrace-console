"""Follow-ups, the page (`followups.html`) and the sidebar's count: the runs a person flagged for follow-up, open flags
only, newest first, each with its run, priority, baseline, the key that signed it, who flagged it and when.

A flag is made on the run's Flag for follow-up page (`follow_up`, reached from the run's Decide step), signed when
made with the key the Settings card shows, and kept beside the run in the console's store, never in the run's record.
It is listed here while it is open and reads sound. Incidents stay apart: the rules raise them from the record, with no
open or closed state.

Drawn as asked, as Settings is: a flag made a moment ago is listed on the next request. The flags are read in one
place, `open_flags`, which the page and the sidebar's count (`frame.counts`) share.
"""

from __future__ import annotations

from onetrace_console.words import escape, generated_footer, time_html

PAGE = "followups.html"
PATH = "/followups.html"
TITLE = "Follow-ups"
LEAD = "Runs a person flagged at the Decide step. Each flag is a signed record, appended next to its run."
NONE_TITLE = "No run is flagged"
NONE_LINE = "A flag is made at a run's Decide step, after the record has been read."
APART = "Incidents stay as they are: raised by the rules from the record, with no open or closed state."
NO_BASELINE = "No baseline"
HEADS = ("Flag", "Run", "Priority", "Baseline", "Signed", "By", "When", "Open")
OPEN_RUN = "Open the run"


def open_flags(store) -> list:
    """Every open flag that reads sound on a run `store` holds, newest first: the Flag for follow-up page's reader."""
    from onetrace_console import follow_up

    return follow_up.open_flags(store)


def count(store) -> int:
    """The sidebar's count: how many flags are open."""
    return len(open_flags(store))


def _name(store, key: str | None) -> str:
    run = store.get_run(key) if key else None
    return getattr(run, "run_id", None) or (key or "")


def _signed(f) -> str:
    """The key that signed the flag, as the Settings card names it ("Demo key", "Your key"), its key id on hover."""
    from onetrace_console.chips import label

    return label(
        f.signed_with, attrs=f' data-signed-key="{escape(f.key_id, quote=True)}" title="{escape(f.key_id, quote=True)}"'
    )


def _row(store, f) -> str:
    key = escape(f.run, quote=True)
    baseline = f'<span class="mono">{escape(_name(store, f.against))}</span>' if f.against else escape(NO_BASELINE)
    return (
        f'<tr data-flag="{key}-{int(f.n)}">'
        f'<td><a href="runs/{key}/follow-up">{escape(f.title)}</a></td>'
        f'<td class="mono">{escape(_name(store, f.run))}</td>'
        f"<td>{escape(f.priority.capitalize())}</td>"
        f"<td>{baseline}</td>"
        f"<td>{_signed(f)}</td>"
        f"<td>{escape(f.by)}</td>"
        f"<td>{time_html(f.at)}</td>"
        f'<td><a href="runs/{key}/compared.html">{escape(OPEN_RUN)}</a></td></tr>'
    )


def body(store, generated_at: str | None = None) -> str:
    from onetrace_console import page_head

    flags = open_flags(store) if store is not None else []
    if flags:
        heads = "".join(f'<th scope="col">{escape(h)}</th>' for h in HEADS)
        listed = (
            f'<section data-section="flags"><table class="glossary flags"><thead><tr>{heads}</tr></thead>'
            f"<tbody>{''.join(_row(store, f) for f in flags)}</tbody></table></section>"
        )
    else:
        listed = (
            f'<section data-section="flags-none" class="none"><h2>{escape(NONE_TITLE)}</h2>'
            f'<p class="sub">{escape(NONE_LINE)}</p></section>'
        )
    return (
        f'<div class="cp" data-view="followups">{page_head.eyebrow(TITLE, "followups")}<h1>{escape(TITLE)}</h1>'
        f'<p class="sub" data-section="what">{escape(LEAD)}</p>{listed}'
        f'<p class="note" data-section="apart">{escape(APART)}</p>{page_head.truth()}'
        f"{generated_footer(generated_at) if generated_at else ''}</div>"
    )


#: The empty state as the screen draws it: one card, centred.
CSS = """
.cp section[data-section=flags-none]{background:var(--surface);border:1px solid var(--line);border-radius:var(--r-card);
  padding:24px 16px;text-align:center}
.cp section[data-section=flags-none] h2{background:var(--surface)}
.cp section[data-section=flags-none] p{margin:6px 0 0;color:var(--ink-muted);background:var(--surface)}
.cp>p.note[data-section=apart]{font-size:var(--fs-small);color:var(--ink-muted);background:var(--page)}
"""


def render(store=None, *, generated_at: str | None = None) -> str:
    from onetrace_console.render import _document

    return _document(TITLE, body(store, generated_at))
