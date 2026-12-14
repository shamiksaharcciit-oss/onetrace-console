"""Sealed pages keep their bytes.

A run's sealed pages (`answer.html`, `case.html`, `proof.html`) are written once. A page held already is never
written again: not at start-up, not on upgrade, not when a comparison is stored, and pages sealed by an earlier
release are served as they were sealed. `keep` is the page writer's test.

Before a run's pages are drawn, its sealed pages held already are checked against their own printed fingerprints
(`check_run`). One that fails is said in the log and on the run's pages that aren't sealed (its receipt page reads
`failing`), never inside its own bytes, which are left as they are.

Runs lists are not sealed: they change as runs and comparisons are stored (`unsealed_list`, `LIST_LINE`).
"""

from __future__ import annotations

import contextlib
import contextvars
import re
import sys
from html import escape
from pathlib import Path

#: The pages of a run that are sealed, by file name.
RUN_PAGES = ("answer.html", "case.html", "proof.html")
LIST_LINE = "This list isn't sealed: it changes as runs and comparisons are stored. Each run's own pages are sealed."
#: The log's line for a sealed page failing its check: the page by its place under the pages folder, and why.
FAILING_LOG = "onetrace-console: {rel} fails its check ({why}); it is served as it is and never written again"
#: The receipt page's line for each.
FAILING_LINE = (
    "This run's sealed page {name} fails its check: its bytes no longer match the fingerprint it prints. It is "
    "served as it is, never sealed again."
)

_FILLED = re.compile(rb"<!--fingerprint-->[0-9a-f]{64}<!--/fingerprint-->")
_SLOT_BLOCK = re.compile(
    r'<p>[^<]*<code class="fp"><!--fingerprint-->0{64}<!--/fingerprint--></code></p>'
    r'<details data-layer="4">.*?</details>',
    re.S,
)
_FAILING: contextvars.ContextVar[dict[str, str] | None] = contextvars.ContextVar("sealed_failing", default=None)


def keep(target: Path, html: str) -> bool:
    """Whether a page about to be written at `target` is a sealed page held already, so left as it is: the page drawn
    now carries a fingerprint slot, and the file there carries a filled one."""
    if "<!--fingerprint-->" not in html:
        return False
    try:
        held = _read_held(target)
    except FileNotFoundError:
        return False
    return bool(_FILLED.search(held))


def _read_held(target: Path) -> bytes:
    """The page held at `target`. Only `FileNotFoundError` says it isn't there, and is raised as it is. Any other error
    (another process holding the page, as on Windows) is tried again within the store's bounded wait
    (`storage.BUSY_SECONDS`); if it still fails, the page is left exactly as it is, the log names it and the error,
    and the store's `Busy` is raised, so the request that needed it is answered busy. Never a rewrite."""
    import sys
    import time

    from onetrace_console import storage

    deadline = time.monotonic() + storage.BUSY_SECONDS
    wait = storage.FIRST_WAIT
    while True:
        try:
            return target.read_bytes()
        except FileNotFoundError:
            raise
        except OSError as e:
            left = deadline - time.monotonic()
            if left <= 0:
                print(
                    f"a sealed page could not be read, so it is left as it is: {target} ({type(e).__name__})",
                    file=sys.stderr,
                )
                raise storage.Busy(storage._busy_words(target.name)) from e
        time.sleep(min(wait, left))
        wait = min(wait * 2, storage.MOST_WAIT)


def check_run(pages: Path, run_key: str) -> dict[str, str]:
    """The run's sealed pages held already that fail their own check, by file name, with why; each said in the log."""
    from onetrace_console.viewer import fingerprint

    out = {}
    for name in RUN_PAGES:
        path = pages / "runs" / run_key / name
        try:
            data = path.read_bytes()
        except OSError:
            continue
        try:
            ok, why = fingerprint.check(data)
        except UnicodeDecodeError:
            ok, why = False, "not UTF-8"
        if not ok:
            out[name] = why
            print(FAILING_LOG.format(rel=f"runs/{run_key}/{name}", why=why), file=sys.stderr)
    return out


@contextlib.contextmanager
def failing_while_drawn(found: dict[str, str]):
    """The run's failing sealed pages, for the pages drawn inside this block to say."""
    token = _FAILING.set(found)
    try:
        yield
    finally:
        _FAILING.reset(token)


def failing_html() -> str:
    """The receipt page's lines for the run's sealed pages failing their check, or nothing."""
    found = _FAILING.get() or {}
    return "".join(
        f'<p class="pill-line" data-sealed-failing="{escape(name, quote=True)}">'
        f"{escape(FAILING_LINE.format(name=name))}</p>"
        for name in sorted(found)
    )


def unsealed_list(page: str) -> str:
    """A runs list served unsealed: its fingerprint block replaced by the line saying the list isn't sealed."""
    line = f'<p data-list-not-sealed="">{escape(LIST_LINE, quote=False)}</p>'
    new, n = _SLOT_BLOCK.subn(line, page)
    if n != 1:
        raise ValueError("a runs list must carry exactly one fingerprint block to unseal")
    return new


#: The sections of a sealed page drawn from more than the run's own record, each labelled "As at sealing" with a link
#: to its current state on the run's unsealed page (`COMPARED`): the comparisons and their pick, the reference's
#: verdict, the benchmark and the variation profile, the configuration compared, the graph marked from a comparison,
#: the runs that called it, incidents raised, and the console's own check (Couldn't check, Not checked, its rungs and
#: its output), the policy it was gated by, its gated steps' decisions, where it changed against a comparison, and an
#: expectations file declared after the run.
AS_AT = (
    #: A record that does not hold up: the finding from the check's failing rows, as at sealing (`red_card`).
    "red-finding",
    "what-changed",
    "verdict",
    "benchmark",
    "profile",
    "config-compare",
    "graph-marked-from",
    "graph",
    "changed",
    "expectations-after",
    "called-by",
    "started-by",
    "parent-run",
    "origin",
    "incidents-raised",
    "integrity",
    "ladder",
    "onedoor",
    "checked",
    "policy",
    "policy-gated",
    "withheld",
    "unchecked",
    "neighbours",
    #: Proof's four questions (`proof_questions`): read from this console's check, as the ladder is.
    "questions",
)
#: The sections a sealed page draws that are the run's own record, fixed when the run was recorded (its head, its
#: case and answer, its timeline, how to reproduce it, the plain-language account, what the page can't say, the
#: trail's fixed words, and the page's own links): never labelled. Every other section a sealed page draws is in
#: `AS_AT`; tests/test_sealed_write_once.py holds that, so a new section can't slip onto a sealed page unlabelled.
RECORD = (
    "run-head",
    #: The stages the run's receipts declare, under its title (`run_head`).
    "stages",
    #: The rest of the head, in its closed fold (`run_head.ABOUT`).
    "about-record",
    #: The sections no run screen draws, in their fold, each keeping its own label (`full_record`).
    "full-record",
    #: What each model call's record leaves out, read from the record (`capture_limits`).
    "capture-limits",
    "trail",
    "case",
    "answer",
    "timeline",
    "timeline-shared",
    "reproduce",
    "run-plain",
    "run-plain-anchor",
    "limit",
    "also",
    "views",
    "run-search",
    #: How a stopped run was stopped (`stopped`): its receipts' own decision, outcome and reason.
    "stopped",
)
#: Each one's name on the run's unsealed page.
AS_AT_NAMES = {
    "red-finding": "The finding from the record",
    "what-changed": "What changed? and the comparison it picks",
    "verdict": "The verdict against the reference",
    "benchmark": "The benchmark mark",
    "profile": "The variation profile",
    "config-compare": "The configuration compared",
    "graph-marked-from": "The graph marked from a comparison",
    "graph": "The graph, with its marks",
    "changed": "Where it changed",
    "expectations-after": "Expectations declared after the run",
    "called-by": "Called by",
    "started-by": "Started by",
    "parent-run": "The run that started it",
    "origin": "Where it came from",
    "incidents-raised": "Incidents raised",
    "integrity": "Whether its records could be checked",
    "ladder": "The check's answers",
    "onedoor": "Gated steps",
    "checked": "What the check checked",
    "policy": "The policy it was gated by",
    "policy-gated": "The gated steps",
    "withheld": "Why verdicts are withheld",
    "unchecked": "What wasn't checked",
    "neighbours": "Its neighbours",
    #: Proof's four questions (`proof_questions`), read from this console's check, as the ladder is.
    "questions": "The four questions",
}
COMPARED = "compared.html"
AS_AT_LINE = "As at sealing, {at}."
AS_AT_LINK = "As it is now"
COMPARED_TITLE = "Now"
COMPARED_LEAD = (
    "This page isn't sealed: it shows, as they are now, the parts of this run's sealed pages that were fixed when each "
    "was sealed."
)
_OPEN = re.compile(r'<(\w+)\b[^>]*\sdata-section="([a-z-]+)"[^>]*>')


def _element(page: str, start: int, tag: str) -> int:
    """Where the element opening at `start` ends: its matching close tag, counting nested ones of its name. A
    paragraph can't hold another, so a `p` ends at its first `</p>`."""
    if tag.lower() == "p":
        close = page.find("</p>", start)
        return close + len("</p>") if close >= 0 else len(page)
    depth, at = 0, start
    pattern = re.compile(rf"<(/?){tag}\b[^>]*>", re.I)
    for m in pattern.finditer(page, start):
        if m.group(0).endswith("/>"):
            continue
        depth += -1 if m.group(1) else 1
        at = m.end()
        if depth == 0:
            return at
    return at


def _found(page: str) -> list[tuple[str, int, int]]:
    """The `AS_AT` sections the page draws, outermost only: (name, start, end)."""
    out: list[tuple[str, int, int]] = []
    for m in _OPEN.finditer(page):
        name = m.group(2)
        if name not in AS_AT or any(s <= m.start() < e for _n, s, e in out):
            continue
        out.append((name, m.start(), _element(page, m.start(), m.group(1))))
    return out


def as_at(page: str, sealed_at: str, *, once: bool = False) -> str:
    """The page with each `AS_AT` section it draws labelled "As at sealing", linked to its current state. `once`: the
    first section alone, for a view that draws one open card and folds the rest (a record that does not hold up)."""
    from onetrace_console.words import time_html

    line = escape(AS_AT_LINE).replace("{at}", time_html(sealed_at), 1)
    found = _found(page)
    if not found:
        return page
    #: The page says when it was sealed once, under its title; each section then carries the way to its current state
    #: alone. A page with no run head says it at each section, as before.
    once_in = re.compile(
        r'<section data-section="run-head"[^>]*>.*?(?=<p class="stages"|<details class="about-record")', re.S
    )
    headed = once_in.search(page) is not None
    for name, start, _end in reversed(found[:1] if once else found):
        go = f'<a href="{COMPARED}#as-at-{name}">{escape(AS_AT_LINK)}</a>'
        page = (
            page[:start] + f'<p class="as-at" data-as-at="{name}">{go if headed else f"{line} {go}"}</p>' + page[start:]
        )
    #: Found again: a label before the head moves it.
    head = once_in.search(page)
    if head is None:
        return page
    whole = f'<p class="sealed-line">{line} <a href="{COMPARED}">{escape(AS_AT_LINK)}</a></p>'
    return page[: head.end()] + whole + page[head.end() :]


def compared_body(*pages: str) -> str:
    """The run's unsealed page's parts: each `AS_AT` section as the pages drawn now draw it, the first page that draws
    it first, under its name and the anchor its label links to; its failing sealed pages above them."""
    seen, parts = set(), []
    for page in pages:
        for name, start, end in _found(page):
            if name in seen:
                continue
            seen.add(name)
            parts.append(
                f'<div id="as-at-{name}" data-as-at-now="{name}"><h2>{escape(AS_AT_NAMES[name])}</h2>'
                f"{page[start:end]}</div>"
            )
    #: The page's one heading is the run's (`investigate.head`), above this.
    return f'<p data-section="compared-lead">{escape(COMPARED_LEAD)}</p>' + failing_html() + "".join(parts)


#: The upgrade note: on the receipt page's help and in the release notes, the same lines.
UPGRADE_TITLE = "Sealed pages from 1.0, and fingerprints printed by 0.9"
UPGRADE_NOTE = (
    "The pages sealed are a run's What changed (case.html), Proof (proof.html) and answer trail (answer.html). Runs "
    "lists are no longer sealed at all.",
    "Console 0.9.x sealed those pages again at every start and on every comparison stored, so a fingerprint printed "
    "by 0.9.x can be stale before any upgrade.",
    "From 1.0 a sealed page is written once and never changed. A page last sealed by 0.9.x keeps that seal: 1.0 "
    "serves it as it is.",
    "A page failing its check means its bytes no longer match the fingerprint it prints itself, and nothing else: "
    "it is not compared with a fingerprint a reader wrote down.",
    "The run's evidence still checks without the pages: its record digest, and its receipt's signature, as this page's "
    "Check it yourself says.",
)


def upgrade_html() -> str:
    """The upgrade note, folded, for the receipt page's help."""
    return (
        f'<details data-section="upgrade-note"><summary>{escape(UPGRADE_TITLE)}</summary><ul class="plain">'
        + "".join(f"<li>{escape(line)}</li>" for line in UPGRADE_NOTE)
        + "</ul></details>"
    )
