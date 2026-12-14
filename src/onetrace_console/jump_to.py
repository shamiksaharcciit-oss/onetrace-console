"""Jump to, the keyboard shortcuts, and a link to the view in hand.

Jump to (`/jump?q=`) is a page the server draws as asked: the runs, pipelines and comparisons the run index it is
served with holds (a team's, where the console has teams, as Runs and Search read it), and the console's own pages,
found by name or id. It reads the index and nothing else, and runs no check, comparison or model.

Every page the server frames as it serves it (`frame.fill`) has, at its top right as the mockup (22 Nov) draws it,
Copy link (drawn hidden, and shown by the script), the keys' sheet's button (the browser's own popover: it opens with no
script) and Jump to (a link: it works with no script), in that order; on a local console, before the settings button. A sealed page's frame is drawn once, before its seal (`frame.fill_sealed`), and has
none of them: what it was sealed with is what it keeps.

The script (`SCRIPT`), named by its hash in both consoles' policies: Ctrl K (Cmd K) goes to Jump to, or on Jump to puts
the cursor in its box; "?" opens and closes the keys' sheet; neither while a field has the keyboard. It writes the key
hint as "Cmd K" on a Mac. Copy
link copies this page's address with only the query parameters the page itself reads (`VIEW_PARAMS`): no fragment, and
nothing else the address bar held. The page then opens as it was for anyone who may open it, and says nothing to anyone
who may not, since the console answers the link as it answers the page.
"""

from __future__ import annotations

import re

from onetrace_console import run_href
from onetrace_console.words import escape

PATH = "jump"
TITLE = "Jump to"
LABEL = "A run, pipeline, comparison or page, by name or id"
PLACEHOLDER = "Jump to a page, run, pipeline or comparison…"
BUTTON = "Jump"
SHORTCUTS_PATH = "shortcuts"
SHORTCUTS_TITLE = "Keyboard shortcuts"
#: The most of each kind listed; the rest are counted.
MOST = 20
#: With nothing asked: the newest runs listed.
NEWEST = 10
#: The fewest characters of a run's or comparison's key that find it by its start.
KEY_START = 6
MOST_CHARS = 200
NONE_FOUND = "No matches"
NO_INDEX = (
    "This console holds no index of its runs yet, so Jump to finds its pages alone. The index is built from the "
    "records whenever the console draws its pages."
)

#: The keys, as the shortcuts page and the keys' sheet say them: the mockup's that work in this console, the command key
#: written "Cmd" (no font the console ships holds its mark).
KEYS = (
    ("Cmd K / Ctrl K", "Jump to a page, run, pipeline or comparison"),
    ("?", "This sheet"),
)
KEYS_NOTE = "Neither acts while a field has the keyboard: there, each key types itself. Esc closes the sheet."


def _view_params() -> dict[str, tuple[str, ...]]:
    """The query parameters each served page reads: the only ones a link to its view holds."""
    from onetrace_console import bisect_page, runs_page

    return {
        "runs": ("q", "page", *(p for p, _f, _l in runs_page.FILTERS), *runs_page.PAIR_PARAMS),
        "search": ("q", "run"),
        PATH: ("q",),
        bisect_page.PATH: ("p", "after"),
    }


COPY = "Copy link to this view"
COPY_WORDS = "Copy link"
COPIED = "Link to this view copied"
COPY_BY_HAND = "Copy this link:"

#: Ctrl K / Cmd K: Jump to, or on Jump to its box; "?": the keys' sheet, found as the key is pressed (it is drawn after the
#: script); neither while a field has the keyboard. The hint says Cmd K on a Mac. Copy link: this address, its query cut to
#: the page's own parameters, no fragment; said in the toast for a few seconds.
SCRIPT = (
    "<script>(function(){var d=document,j=d.querySelector('[data-jump-to]'),c=d.querySelector('[data-copy-view]'),"
    "h=d.querySelector('[data-key-hint]');"
    "if(h&&/Mac|iPhone|iPad|iPod/.test(navigator.platform||''))h.textContent='Cmd K';"
    "function typing(t){return t&&(t.isContentEditable||/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName))}"
    "function jump(e){var q=d.querySelector('[data-jump-q]');e.preventDefault();"
    "if(q){q.focus();q.select()}else if(j){location.href=j.href}}"
    "d.addEventListener('keydown',function(e){if(e.defaultPrevented||e.altKey)return;"
    "if((e.ctrlKey||e.metaKey)&&(e.key==='k'||e.key==='K')){jump(e);return}"
    "if(e.ctrlKey||e.metaKey||typing(e.target))return;"
    "if(e.key==='?'){var o=d.getElementById('frame-keys');"
    "if(o&&o.togglePopover){e.preventDefault();o.togglePopover()}}});"
    "if(!c)return;var s=d.querySelector('[data-copy-said]'),f=d.querySelector('[data-copy-field]');c.hidden=false;"
    "c.addEventListener('click',function(){var u=new URL(location.href),"
    "k=(c.getAttribute('data-view-params')||'').split(' '),p=new URLSearchParams();"
    "u.searchParams.forEach(function(v,n){if(v!==''&&k.indexOf(n)>=0)p.append(n,v)});"
    "u.search=p.toString();u.hash='';var t=u.toString();"
    "function by_hand(){s.textContent='" + COPY_BY_HAND + "';f.value=t;f.hidden=false;f.focus();f.select()}"
    "if(navigator.clipboard&&navigator.clipboard.writeText){navigator.clipboard.writeText(t).then(function(){"
    "s.textContent='" + COPIED + "';f.hidden=true;setTimeout(function(){if(s.textContent==='" + COPIED + "')"
    "s.textContent=''},3000)},by_hand)}else{by_hand()}})})()</script>"
)

CSS = """
nav.frame [data-frame=top]{display:flex;align-items:center;gap:8px}
nav.frame [data-frame=top] .settings{position:static}
@media (min-width:761px){nav.frame [data-frame=top]{position:fixed;top:10px;right:14px;z-index:30}
.shell:has(nav.frame [data-frame=top])>main{padding-top:64px}}
[data-frame=keys]{display:flex;align-items:center;gap:8px}
[data-frame=keys] .kbd-btn{display:inline-flex;align-items:center;gap:6px;font:inherit;font-size:var(--fs-small);
  color:var(--ink-muted);background:var(--surface);border:1px solid var(--line-strong);border-radius:var(--r-ctl);
  padding:5px 9px;text-decoration:none;cursor:pointer;white-space:nowrap}
[data-frame=keys] .kbd-btn:hover{color:var(--ink)}
[data-frame=keys] .kbd-btn svg{flex:none}
@media (max-width:860px){[data-frame=keys] .words{display:none}}
@media (max-width:480px){[data-frame=keys] [data-key-hint]{display:none}}
kbd{font-family:var(--font-mono);font-size:var(--fs-small);padding:0 5px;border:1px solid var(--line);border-bottom-width:2px;
  border-radius:4px;background:var(--surface-sunk);color:var(--ink-muted)}
[data-copy-toast]{position:fixed;left:50%;bottom:24px;transform:translateX(-50%);z-index:40;display:flex;gap:8px;
  align-items:center;max-width:calc(100vw - 32px);padding:10px 14px;border-radius:10px;background:var(--ink);
  color:var(--surface);font-size:var(--fs-small)}
[data-copy-toast]:has([data-copy-said]:empty){display:none}
[data-copy-toast] [data-copy-field]{min-width:0;flex:1 1 16rem;font-family:var(--font-mono)}
#frame-keys{width:min(32rem,calc(100vw - 32px));padding:16px 20px;border:1px solid var(--line);
  border-radius:var(--r-ctl);background:var(--surface);color:var(--ink)}
#frame-keys .keys-head{display:flex;align-items:center;justify-content:space-between;gap:8px}
#frame-keys table{width:100%}
#frame-keys td:first-child{width:140px}
[data-jump-form]{display:flex;flex-wrap:wrap;gap:8px;align-items:end}
[data-jump-form] input{flex:1 1 16rem;min-width:0}
.visually-hidden{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
[data-jump] .jump-group{font-size:var(--fs-small);text-transform:uppercase;letter-spacing:.07em;color:var(--ink-muted);
  font-weight:600;margin:16px 0 4px}
[data-jump] li{display:flex;align-items:baseline;gap:12px;flex-wrap:wrap}
[data-jump] .hint{margin-left:auto;font-size:var(--fs-small);color:var(--ink-muted)}
"""


#: The mockup's marks, drawn inline (the policy loads nothing from another host): its search and link icons' shapes.
_MARK = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" ' + (
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">'
)
SEARCH_MARK = _MARK + '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>'
LINK_MARK = (
    _MARK + '<path d="M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7"/>'
    '<path d="M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7"/></svg>'
)


def controls(rel: str) -> str:
    """The top bar's Copy link, the keys' sheet's button and Jump to, in the mockup's order, with the toast Copy link
    speaks in and the script: a served page's only."""
    params = " ".join(_view_params().get(rel, ()))
    said = escape(COPY, quote=True)
    keys = escape(SHORTCUTS_TITLE, quote=True)
    return (
        '<div data-frame="keys">'
        f'<button type="button" class="btn-secondary kbd-btn" data-copy-view data-view-params="{escape(params, quote=True)}" '
        f'aria-label="{said}" title="{said}" hidden>{LINK_MARK}<span class="words">{escape(COPY_WORDS)}</span></button>'
        f'<button type="button" class="btn-secondary kbd-btn" popovertarget="frame-keys" aria-label="{keys}" title="{keys}">?</button>'
        f'<a href="/{PATH}" data-jump-to class="kbd-btn">{SEARCH_MARK}<span class="words">{escape(TITLE)}</span>'
        "<kbd data-key-hint>Ctrl K</kbd></a>"
        '<span data-copy-toast><span data-copy-said role="status"></span>'
        '<input type="text" readonly data-copy-field aria-label="This view\'s link" hidden></span>'
        f"</div>{SCRIPT}"
    )


def top(keys: str, settings: str = "") -> str:
    """The top bar's right: the row (`controls`), then a local console's settings button."""
    return f'<div class="top" data-frame="top">{keys}{settings}</div>'


def _keys_table() -> str:
    rows = "".join(f"<tr><td><kbd>{escape(k)}</kbd></td><td>{escape(w)}</td></tr>" for k, w in KEYS)
    return f"<table data-keys><tbody>{rows}</tbody></table>"


def overlay() -> str:
    """The keys' sheet: the browser's own popover, opened by its button or "?", closed by its close button or Esc."""
    return (
        f'<div id="frame-keys" popover data-frame-keys><div class="keys-head"><h2>{escape(SHORTCUTS_TITLE)}</h2>'
        '<button type="button" class="btn-secondary kbd-btn" popovertarget="frame-keys" popovertargetaction="hide" aria-label="Close" '
        'title="Close">×</button></div>'
        f'{_keys_table()}<p><a href="/{SHORTCUTS_PATH}" data-keys-page>The keys, on a page of their own</a></p></div>'
    )


def shortcuts_page() -> str:
    """The keys, on a page of their own, its frame empty for the server to fill."""
    from onetrace_console.render import _document

    return _document(
        SHORTCUTS_TITLE,
        f'<div class="cp"><h1>{escape(SHORTCUTS_TITLE)}</h1>{_keys_table()}<p>{escape(KEYS_NOTE)}</p>'
        f'<p>The list opens on any page with the <kbd>?</kbd> button beside <a href="/{PATH}">{escape(TITLE)}</a>.</p>'
        "</div>",
    )


def _pages(onedoor: bool) -> list[tuple[str, str]]:
    from onetrace_console import search_page
    from onetrace_console.frame import items

    return [(label, href) for label, href, _ in items(onedoor)] + [
        (search_page.TITLE, f"/{search_page.PATH}"),
        (SHORTCUTS_TITLE, f"/{SHORTCUTS_PATH}"),
    ]


def _by_key(key: str, q: str) -> bool:
    return len(q) >= KEY_START and re.fullmatch(r"[0-9a-f]+", q) is not None and key.startswith(q)


def _pipeline_order(label: str) -> tuple[int, str]:
    m = re.fullmatch(r"P([0-9]+)", label)
    return (int(m.group(1)), label) if m else (10**9, label)


def found(index: dict | None, q: str, *, onedoor: bool) -> dict[str, list[tuple[str, str, str]]]:
    """What Jump to lists for `q`, by kind, in order: (words, href, a key or id said in type) each. With nothing
    asked: the pages, the pipelines and the newest runs."""
    from onetrace_console.pipeline_pages import page_href
    from onetrace_console.runs_page import select

    q = q.strip()
    low = q.lower()
    runs = select(index) if index is not None else []
    named = {r["key"]: r["run_id"] for r in runs}
    opens = run_href.indexed(index)
    labels = sorted({r["pipeline_label"] for r in runs if r.get("pipeline_label")}, key=_pipeline_order)
    out: dict[str, list[tuple[str, str, str]]] = {"runs": [], "comparisons": [], "pipelines": [], "pages": []}
    if not low:
        out["runs"] = [
            (r["run_id"], f"runs/{r['key']}/{opens.get(r['key'], run_href.RECORD)}", r.get("pipeline_label") or "")
            for r in runs
        ][:NEWEST]
        out["pipelines"] = [(label, page_href(label), "") for label in labels]
        out["pages"] = [(words, href, "") for words, href in _pages(onedoor)]
        return out
    out["runs"] = [
        (r["run_id"], f"runs/{r['key']}/{opens.get(r['key'], run_href.RECORD)}", r.get("pipeline_label") or "")
        for r in runs
        if low in r["run_id"].lower() or _by_key(r["key"], low)
    ]
    for c in (index or {}).get("comparisons") or []:
        a, b = named.get(c.get("a")), named.get(c.get("b"))
        if a is None or b is None:
            continue
        if low in a.lower() or low in b.lower() or _by_key(c["key"], low):
            out["comparisons"].append((f"{a} → {b}", f"diff/{c['key']}.html", ""))
    out["pipelines"] = [(label, page_href(label), "") for label in labels if low in label.lower()]
    out["pages"] = [(words, href, "") for words, href in _pages(onedoor) if low in words.lower()]
    return out


#: The groups, in the mockup's order: Pages first.
ORDER = ("pages", "runs", "comparisons", "pipelines")
HEADINGS = {"runs": "Runs", "comparisons": "Comparisons", "pipelines": "Pipelines", "pages": "Pages"}
NOUNS = {"runs": "runs", "comparisons": "comparisons", "pipelines": "pipelines", "pages": "pages"}


def _section(kind: str, rows: list[tuple[str, str, str]], *, asked: bool) -> str:
    if not rows:
        return ""
    shown = rows[:MOST]
    mono = kind in ("runs", "comparisons")
    items = "".join(
        f'<li><a href="{escape(href, quote=True)}">'
        + (f'<span class="mono" data-words="record">{escape(words)}</span>' if mono else escape(words))
        + "</a>"
        + (f'<span class="hint">{escape(aside)}</span>' if aside else "")
        + "</li>"
        for words, href, aside in shown
    )
    more = len(rows) - len(shown)
    said = (
        f"<p>{more} more {NOUNS[kind]} match; type more of the name or id to narrow it.</p>" if more and asked else ""
    )
    heading = "Recent runs" if kind == "runs" and not asked else HEADINGS[kind]
    return (
        f'<section data-jump="{kind}"><h2 class="jump-group">{escape(heading)}</h2><ul class="plain">{items}</ul>'
        f"{said}</section>"
    )


def box(q: str = "") -> str:
    return (
        f'<form method="get" action="{PATH}" role="search" data-jump-form>'
        f'<label for="jump-q" class="visually-hidden">{escape(LABEL)}</label>'
        f'<input type="search" name="q" value="{escape(q, quote=True)}" id="jump-q" data-jump-q autofocus '
        f'placeholder="{escape(PLACEHOLDER, quote=True)}" '
        f'maxlength="{MOST_CHARS}" autocomplete="off">'
        f'<button class="btn-secondary" data-busy="Finding…" type="submit">{escape(BUTTON)}</button></form>'
    )


def body(index: dict | None, q: str, *, onedoor: bool, public: bool) -> str:
    """The page's content: the box, then what it finds by kind."""
    from onetrace_console import index_source

    q = q[:MOST_CHARS]
    got = found(index, q, onedoor=onedoor)
    asked = bool(q.strip())
    head = f"<h1>{escape(TITLE)}</h1>{box(q)}"
    if index is None:
        head += f'<p data-jump="no-index">{escape(NO_INDEX)}</p>'
    sections = "".join(_section(kind, got[kind], asked=asked) for kind in ORDER)
    if asked and not sections:
        sections = f'<p data-jump="none">{escape(NONE_FOUND)}</p>'
    return index_source.framed(head + sections, index) if index is not None else head + sections


def page(index: dict | None, q: str, *, onedoor: bool, public: bool) -> str:
    """The whole page, its frame empty for the server to fill as it does every page's."""
    from onetrace_console.render import _document

    return _document(TITLE, f'<div class="cp">{body(index, q, onedoor=onedoor, public=public)}</div>')
