"""Where the pages drawn as asked (the Runs page, the search) read the run index from: the Postgres index where one is
named (`ONETRACE_CONSOLE_INDEX__DSN`), else the run index the store root holds (`run_index.read`), as the folder
console always has. A delivered run is indexed as it arrives where an index is named.

The index is never evidence, and never needed: where it can't be read, or reached within `CONNECT_SECONDS` (the setting `index_connect_timeout_seconds`), the page
reads the store root's run index, and says so above the list, as the console does on its standard error; where it was
read, the page's foot says when the index was built; where a run can't be indexed, the store holds it as always and
`onetrace-console index check` names it. A run the index lists is shown only where the store holds it, under the team
asked for, now: a row left behind or edited never shows a run the store doesn't hold there. Its verdict is read from
its record, not the row.

A run given another team (`run assign`) moves in the index as it moves in the store; where the index can't be written,
the run doesn't move.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


def _dsn() -> str:
    from onetrace_console.index_cli import DSN_VARIABLE

    return os.environ.get(DSN_VARIABLE, "")


#: The longest a connection waits to reach the index: the setting `index_connect_timeout_seconds`, given at start
#: (`use`); `/readyz` and `index rebuild | check` wait the same. Past it the page reads the store root's run index,
#: rather than waiting for the system's TCP timeout on a host that never answers.
CONNECT_SECONDS = 5


def use(config) -> None:
    """Take the index's connect timeout from `config`, at start."""
    global CONNECT_SECONDS
    CONNECT_SECONDS = config.index_connect_timeout_seconds


def _connect():
    from onetrace_console import pg_auth

    return pg_auth.connect("index", _dsn(), connect_timeout=CONNECT_SECONDS)


#: Where a list read from the index says which it was read from: the index, built when, or the store root's run
#: index, the index not read. A folder console's run index carries none, so its pages say neither.
LISTED = "_listed"
LISTED_FROM_INDEX = "Listed from the index, built {built}."
FELL_BACK = "The index could not be read ({why}), so this list is read from the run index beside the store."


class IndexUnwritable(RuntimeError):
    """The index named could not be written: said, and what would have changed it is not done."""


def read(root: Path, team: str | None = None, *, store=None) -> dict | None:
    """The run index for the pages over `root`: `team`'s alone where `team` is given. From the index, only the runs
    `store` holds, under `team` where it is given, and the comparisons between them."""
    from onetrace_console import run_index

    if not _dsn():
        return run_index.read(root)
    try:
        from onetrace_console import index_pg

        with _connect() as conn:
            doc, built = index_pg.run_index_doc(conn, team)
        return {**held(doc, store, team), LISTED: {"from": "index", "built": built}}
    except Exception as e:  # noqa: BLE001 - the index is never needed: said, and the store root's read instead
        print(
            f"the index could not be read ({type(e).__name__}); the pages read the run index beside the store",
            file=sys.stderr,
        )
        fallback = run_index.read(root)
        return None if fallback is None else {**fallback, LISTED: {"from": "fallback", "why": type(e).__name__}}


def said(index: dict | None) -> tuple[str, str]:
    """What a page listing `index` says of where it was read from: a line above the list where the index could not be
    read, and the foot "Listed from the index, built <time>" where it was. Neither for a folder console's run index."""
    from onetrace_console.words import escape, time_html

    listed = index.get(LISTED) if isinstance(index, dict) else None
    if not isinstance(listed, dict):
        return "", ""
    if listed.get("from") == "fallback":
        line = escape(FELL_BACK.format(why=str(listed.get("why") or "an error")))
        return f'<p class="note" data-section="index-fallback" role="status">{line}</p>', ""
    before, after = LISTED_FROM_INDEX.split("{built}")
    built = str(listed.get("built") or "")
    shown = time_html(built) if built else escape("at a time not known")
    return "", f'<p class="note" data-section="listed-from-index">{escape(before)}{shown}{escape(after)}</p>'


def framed(body: str, index: dict | None) -> str:
    """`body`, a page's content listing `index`, with what `said` says: the line after the page's heading, the foot at
    its end."""
    top, foot = said(index)
    if top:
        at = body.find("</h1>")
        body = body[: at + 5] + top + body[at + 5 :] if at >= 0 else top + body
    return body + foot


def held(doc: dict, store, team: str | None) -> dict:
    """`doc` with only the runs `store` holds, under `team` where it is given, and the comparisons between those: a
    stale or edited row is not drawn as a run. The index gives the listing, its order and what it is searched by; each
    run's verdict is read from its record (`run_index.record_verdict`), never from the row, and so is its "Records
    agree" state (`records.state`), which a check since the row was written may have changed: the Runs chip and the
    `agree:` term read it."""
    from onetrace_console import records, run_index

    shown = []
    for entry in doc.get("runs") or []:
        key = entry.get("key") if isinstance(entry, dict) else None
        run = store.get_run(key) if isinstance(key, str) and store is not None else None
        if run is not None and (team is None or run.team == team):
            listed = entry.get(run_index.LIST) if isinstance(entry.get(run_index.LIST), dict) else {}
            verdict, _rows = run_index._check(run, store)
            shown.append(
                {
                    **entry,
                    "verdict": verdict,
                    run_index.LIST: {
                        **listed,
                        **run_index.record_verdict(run, store),
                        "records-agree": records.state(run, store),
                    },
                }
            )
    keys = {e["key"] for e in shown}
    comparisons = [c for c in doc.get("comparisons") or [] if c.get("a") in keys and c.get("b") in keys]
    return {**doc, "runs": shown, "comparisons": comparisons}


def writable() -> None:
    """Refuses (`IndexUnwritable`) where an index is named and can't be reached; nothing where none is named."""
    if not _dsn():
        return
    try:
        with _connect():
            pass
    except Exception as e:  # noqa: BLE001 - said, and nothing done
        raise IndexUnwritable(f"the index could not be reached ({type(e).__name__})") from e


def moved(store, old_key: str, new_key: str) -> None:
    """Move a run given a new key in the index, where one is named (`index_pg.index_moved`); `IndexUnwritable` where it
    can't be written."""
    if not _dsn():
        return
    try:
        from onetrace_console import index_pg

        with _connect() as conn:
            index_pg.index_moved(conn, store, old_key, new_key)
    except Exception as e:  # noqa: BLE001 - said by the caller, which puts the run back
        raise IndexUnwritable(f"the index could not be written ({type(e).__name__})") from e


def compared(store, key: str) -> None:
    """Index a comparison just made, where an index is named: so the pages listing it from the index list it now, not
    after the next rebuild."""
    if not _dsn():
        return
    try:
        from onetrace_console import index_pg

        with _connect() as conn:
            index_pg.index_comparison(conn, store, key)
    except Exception as e:  # noqa: BLE001 - the store holds the comparison; index check names it
        print(
            f"comparison {key} is stored but not indexed ({type(e).__name__}); index check will name it",
            file=sys.stderr,
        )


def arrived(store, run_key: str) -> None:
    """Index a run just written to the store, where an index is named."""
    if not _dsn():
        return
    try:
        from onetrace_console import index_pg

        with _connect() as conn:
            index_pg.index_arrival(conn, store, run_key)
    except Exception as e:  # noqa: BLE001 - the store holds the run; index check names it
        print(
            f"run {run_key} is stored but not indexed ({type(e).__name__}); index check will name it", file=sys.stderr
        )
