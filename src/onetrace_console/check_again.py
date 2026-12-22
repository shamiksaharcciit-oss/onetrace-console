"""A stored run checked again, on a person's request only, never at start: after an upgrade of the verifier, say, a
run checked under one version gets a check under another. Every earlier check is kept, never replaced: its report
stays in the store (reports are kept by their own sha256), and this module keeps, beside the run, the list of the checks
it held before (`FOLDER`: each one's report, verdict, exit, the verifier that made it and when it was replaced). The
run's chips follow its newest check, as every page draws a run.

Shown on the run's unsealed page ("As it is now", `sealed.COMPARED`), never on its sealed pages, which are drawn once:
the check the chips follow, then each earlier one, each with its own verifier version beside it. On a local console
the section carries the press (`PRESS`), the admin's where sign-in is on (`roles`: POST /check-again).
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import threading
from contextlib import nullcontext
from pathlib import Path

from onetrace_console.words import escape

FOLDER = "checks-earlier"
FORMAT = "onetrace-console-checks-earlier/1"
PATH = "/check-again"
TITLE = "Checks of this run"
NOW = "Now: {verdict}, by {verifier}."
EARLIER_HEAD = "Earlier checks, kept"
EARLIER = "{verdict}, by {verifier}; replaced {when}."
ONCE = "Checked once: no earlier check is kept."
PRESS = "Check again"
NOTE = (
    "Checking again runs the verifier installed now on the run as stored. Every earlier check is kept and listed here; "
    "the chips follow the newest. Where sign-in is on, the press is the admin role's."
)
DONE = "Checked again: {verdict}, by {verifier}. The earlier check is kept below."
_KEY = re.compile(r"[0-9a-f]{64}")
#: The run's lock: one per run, held while its earlier checks are read, added to and written, and the run checked, so
#: two presses at once each keep the check they replaced.
_LOCKS: dict[str, threading.Lock] = {}
_LOCKS_LOCK = threading.Lock()


def _lock(key: str) -> threading.Lock:
    with _LOCKS_LOCK:
        return _LOCKS.setdefault(key, threading.Lock())


def _path(store, key: str) -> Path | None:
    if not _KEY.fullmatch(key or ""):
        return None
    return store.kept_path(FOLDER, key, f"{key}.json")


def earlier(store, key: str) -> list[dict]:
    """The checks `key`'s run held before its newest, oldest first; [] where it was checked once."""
    from onetrace_console.bounded_json import load_json_bounded

    path = _path(store, key)
    if path is None:
        return []
    try:
        doc = load_json_bounded(path.read_text(encoding="utf-8"), "a run's earlier checks")
    except (OSError, ValueError, UnicodeDecodeError, RecursionError):
        return []
    if not (isinstance(doc, dict) and doc.get("format") == FORMAT and doc.get("run") == key):
        return []
    return [c for c in doc.get("checks") or [] if isinstance(c, dict)]


def verifier_of(run, store) -> str:
    """The verifier the run's newest check names as the one that made it (`checks.checked_by`), or the words for a check
    stored before a report kept it."""
    from onetrace_console import checks
    from onetrace_console.home import _envelope

    return checks.checked_by(_envelope(run, store)) or checks.EARLIER_VERIFIER


def _write(path: Path, doc: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(doc, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def check_again(run, store, options: dict, *, when: str, across=None):
    """Check `run` again with the console's options (`checks.check_options`), keeping the check it held before: the
    earlier one is listed first (`FOLDER`), then the run is checked and its record updated (`checks.run_and_record`).
    Gives the run as it now stands. All of it under the run's lock (`_lock`), and `across()` where it is given: the
    same lock across the replicas that share the store (`replica_pg.advisory_lock`)."""
    from onetrace_console import checks

    path = _path(store, run.key)
    if path is None:
        raise ValueError(f"no run {run.key!r} is held")
    with _lock(run.key), across() if across is not None else nullcontext():
        store._forget()
        now = store.get_run(run.key) or run
        kept = earlier(store, run.key)
        kept.append(
            {
                "report": now.check_report,
                "verdict": now.check_verdict,
                "exit": now.check_exit,
                "verifier": verifier_of(now, store),
                "replaced": when,
            }
        )
        _write(path, {"format": FORMAT, "run": run.key, "checks": kept})
        store._forget()
        return checks.run_and_record(now, store, ran_at=when, **options)


def _verdict_words(verdict: str) -> str:
    """A check's verdict (`checks.VERDICTS`) in the chip's own word, as the run's "Records agree" chip says it; a broken
    rule as a contradiction where that feature is held (`held`), as `records.state` reads it."""
    from onetrace_console import checks, held, records

    state = {
        checks.HOLDS: records.YES,
        checks.CONTRADICTS: records.NO,
        checks.RULE_BROKEN: records.RULE_BROKEN if held.RULE_BROKEN else records.NO,
        checks.COULD_NOT_CHECK: records.COULDNT,
    }.get(verdict)
    return records.CHIP_WORD.get(state, verdict) if state is not None else verdict


def section(run, store, *, public: bool, said: str = "") -> str:
    """The run's checks on its unsealed page: the newest, then each earlier one kept, each with its verifier; on a local
    console, the press."""
    from onetrace_console import records
    from onetrace_console.frame import CSRF_SLOT

    #: The chip's own state (`records.state`), so a partly checked run never reads "Records agree" here.
    now = NOW.format(verdict=records.LABEL[records.state(run, store)], verifier=verifier_of(run, store))
    kept = earlier(store, run.key)
    rows = "".join(
        f'<li data-check-earlier="{n}">'
        + escape(
            EARLIER.format(
                verdict=_verdict_words(str(c.get("verdict", ""))),
                verifier=c.get("verifier", ""),
                when=c.get("replaced", ""),
            )
        )  # fmt: skip
        + "</li>"
        for n, c in enumerate(reversed(kept), start=1)
    )
    listed = (
        f'<h3>{escape(EARLIER_HEAD)}</h3><ol class="plain" data-section="checks-earlier">{rows}</ol>'
        if kept
        else f'<p class="sub" data-section="checks-once">{escape(ONCE)}</p>'
    )
    #: No press on a public console; a static export keeps it, inert, as it keeps every other press of a local page.
    press = (
        ""
        if public
        else (
            f'<form method="post" action="{PATH}" data-section="check-again">{CSRF_SLOT}'
            f'<input type="hidden" name="run" value="{escape(run.key)}">'
            f'<button class="btn-secondary" data-busy="Checking again…" type="submit">{escape(PRESS)}</button>'
            f'<p class="hint">{escape(NOTE)}</p></form>'
        )
    )
    told = f'<p class="said" data-section="check-again-said">{escape(said)}</p>' if said else ""
    return (
        f'<section data-section="checks" id="checks"><h2>{escape(TITLE)}</h2>{told}'
        f'<p data-section="check-now">{escape(now)}</p>{listed}{press}</section>'
    )
