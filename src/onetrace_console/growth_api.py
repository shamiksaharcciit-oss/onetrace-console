"""The growth API's copy endpoints (contract 0.1.3): `GET /v1/growth/<workflow>/anchor` and
`POST /v1/growth/<workflow>/events`, which `govern()` calls; the console never calls `govern()`.

- **The workflow's token, first.** `Authorization: Bearer <token>`, one per workflow, compared by its sha256
  (`growth_copy`): missing or wrong is 401, audited without the value. It needs no checker, so it comes before
  anything that does.
- **Without the approvals extra** (no pinned checker): 503 `approvals_not_installed`, after a valid token alone, so
  `govern()` stays shrink-only; nothing is read or kept.
- **The store.** Where the console's instances share a database (`ONETRACE_CONSOLE_REPLICAS__DSN`, the primary every
  instance writes), the copy is there (`growth_copy.PgWorkflow`), each call one transaction under the workflow's row
  lock; never the store folder then. With that database unreachable during a call: 503 `store_unavailable`, nothing
  kept. Without replicas, the copy is in the store folder (`growth_copy.Workflow`).
- **Limits.** More than 100 events or 2 MiB is 413 `too_large`; a body over 2 MiB is refused before it is read.
- **Errors** carry the contract's codes and statuses (`growth_copy.STATUS`), as JSON.

- **Requests** (`growth_requests`; contract 0.1.3 and its errata of 12-13 December, E1 and E4):
  `GET /v1/growth/<workflow>/requests/<request id>` answers `{"state", "ratifier", "order", "reported"}`;
  `POST /v1/growth/<workflow>/requests/<request id>/close`, body exactly `{"why": "..."}`, closes it (waiting becomes
  withdrawn, yes becomes not_written; any other state is answered unchanged). The workflow's token, as above.
"""

from __future__ import annotations

import re
from pathlib import Path

PATH = re.compile(r"/v1/growth/([a-z0-9][a-z0-9-]{0,63})/(anchor|events)")
#: A request's status, and its close.
REQUEST_PATH = re.compile(r"/v1/growth/([a-z0-9][a-z0-9-]{0,63})/requests/([^/]+?)(/close)?")


def handles(path: str) -> bool:
    """A path the growth API answers: the copy's two endpoints and a request's two."""
    return PATH.fullmatch(path) is not None or REQUEST_PATH.fullmatch(path) is not None


PREFIX = "/v1/growth/"
#: Actor of the audit rows a call makes: the workflow's `govern()`, by the workflow it calls for.
ACTOR = "growth:{workflow}"


def _error(error: str, reason: str = "", **fields) -> tuple[int, dict]:
    from onetrace_console.growth_copy import GrowthError

    e = GrowthError(error, reason, **fields)
    out = e.body()
    if reason:
        out.setdefault("reason", reason)
    return e.status, out


def store_for(workflow: str, *, store_root, coordination, audit):
    """The workflow's copy: in the shared database where replicas are on, in the store folder where they aren't."""
    from onetrace_console.growth_copy import PgWorkflow, Workflow

    if coordination is not None:
        return PgWorkflow(coordination.dsn, workflow, audit)
    return Workflow(store_root, workflow, audit)


def _unavailable(e: BaseException) -> bool:
    """Whether `e` is the shared database out of reach (psycopg's operational error), not a fault of the call."""
    try:
        import psycopg
    except ImportError:
        return False
    #: Out of reach, or a database that takes no writes (SQLSTATE 25006, a read-only transaction: a standby, or a
    #: session set read-only): either way the copy can't be written here now, and nothing of the call is kept.
    return isinstance(e, psycopg.OperationalError) or getattr(e, "sqlstate", None) == "25006"


def answer(method: str, path: str, *, token: str | None, body: bytes | None, store_root, coordination, audit):
    """(status, JSON body) for one call, or None where `path` is not a growth endpoint."""
    from onetrace_console import growth_copy
    from onetrace_console.growth_copy import GrowthError, GrowthUnavailable

    m = PATH.fullmatch(path)
    if m is None:
        r = REQUEST_PATH.fullmatch(path)
        if r is None:
            return None
        return _request(method, r.group(1), r.group(2), bool(r.group(3)), token, body, store_root, coordination, audit)
    workflow, what = m.groups()
    if (what, method) not in (("anchor", "GET"), ("events", "POST")):
        return _error("bad_request", f"{method} is not how {what} is called")
    actor = ACTOR.format(workflow=workflow)
    try:
        copy = store_for(workflow, store_root=store_root, coordination=coordination, audit=audit)
        copy.authorize(token, actor=actor)
        growth_copy._checker()
        if what == "anchor":
            return 200, {"anchor": copy.anchor()}
        if body is None:
            return _error("too_large", f"at most {growth_copy.MOST_BYTES} bytes in one call")
        from onetrace_console.bounded_json import load_json_bounded

        try:
            sent = load_json_bounded(body.decode("utf-8"), "the events sent")
        except (UnicodeDecodeError, ValueError):
            return _error("bad_request", "the body is not JSON")
        if not isinstance(sent, dict) or sorted(sent) != ["anchor", "events"]:
            return _error("bad_request", "the body holds exactly anchor and events")
        after = copy.take(sent["anchor"], sent["events"], actor=actor, size=len(body))
        return 200, {"anchor": after}
    except GrowthUnavailable:
        return 503, {"error": "approvals_not_installed", "reason": growth_copy.NOT_INSTALLED}
    except GrowthError as e:
        return e.status, e.body()
    except Exception as e:
        if _unavailable(e):
            return 503, {
                "error": "store_unavailable",
                "reason": "the database the console's instances share is out of reach",
            }
        raise


def registered_in_the_folder_only(*, store_root, coordination) -> str | None:
    """At start, with replicas on: one line naming the workflows registered in the store folder that the shared
    database doesn't hold. The API reads the database there, so they aren't used, and this says so rather than letting
    them answer unknown_workflow unexplained. None with replicas off, or where there are none."""
    from onetrace_console import growth_copy

    if coordination is None:
        return None
    root = Path(store_root) / growth_copy.FOLDER
    named = sorted(d.name for d in root.iterdir() if (d / "inputs.json").is_file()) if root.is_dir() else []
    if not named:
        return None
    held = growth_copy.registered_in_database(coordination=coordination)
    only = [n for n in named if n not in held]
    if not only:
        return None
    return (
        f"growth approvals: {', '.join(only)} registered in the store folder only; with replicas on the growth API "
        "reads the shared database, so they are not used (unknown_workflow); fix: register them again with "
        "onetrace-console admin growth add, with replicas on"
    )


#: How the approvals extra is installed: oneloop-verify isn't on PyPI, so from the release's assets (its wheel and
#: requirements-approvals.lock), downloaded into one folder, as the README says.
APPROVALS_INSTALL = (
    "download the release's assets (the oneloop-verify wheel and requirements-approvals.lock) into one folder, then "
    "pip install --require-hashes --no-index --find-links <that folder> -r <that folder>/requirements-approvals.lock"
)


def registered_without_checker(*, store_root, coordination) -> str | None:
    """At start: one line where workflows are registered but the approvals extra is missing, naming how many and the
    fix; None otherwise."""
    from onetrace_console import growth_copy

    try:
        growth_copy._checker()
        return None
    except growth_copy.GrowthUnavailable:
        pass
    count = growth_copy.registered_count(store_root=store_root, coordination=coordination)
    if not count:
        return None
    return (
        f"growth approvals: {count} governed workflow{'s' if count != 1 else ''} registered, but the approvals extra "
        f"is not installed, so they stay shrink-only; fix: {APPROVALS_INSTALL}"
    )


def _request(method, workflow, request_id, close, token, body, store_root, coordination, audit):
    """(status, JSON body) for a request's status (GET) or its close (POST .../close)."""
    from onetrace_console import growth_copy
    from onetrace_console.growth_copy import GrowthError, GrowthUnavailable

    if (method, close) not in (("GET", False), ("POST", True)):
        return _error("bad_request", f"{method} is not how a request's {'close' if close else 'status'} is called")
    actor = ACTOR.format(workflow=workflow)
    try:
        copy = store_for(workflow, store_root=store_root, coordination=coordination, audit=audit)
        copy.authorize(token, actor=actor)
        growth_copy._checker()
        if not close:
            return 200, copy.request_status(request_id, actor=actor)
        if body is None:
            return _error("too_large", f"at most {growth_copy.MOST_BYTES} bytes in one call")
        from onetrace_console.bounded_json import load_json_bounded

        try:
            sent = load_json_bounded(body.decode("utf-8"), "the close")
        except (UnicodeDecodeError, ValueError):
            return _error("bad_request", "the body is not JSON")
        if not isinstance(sent, dict) or sorted(sent) != ["why"]:
            return _error("bad_request", "the body holds exactly why")
        return 200, copy.close(request_id, why=sent["why"], actor=actor)
    except GrowthUnavailable:
        return 503, {"error": "approvals_not_installed", "reason": growth_copy.NOT_INSTALLED}
    except GrowthError as e:
        return e.status, e.body()
    except Exception as e:
        if _unavailable(e):
            return 503, {
                "error": "store_unavailable",
                "reason": "the database the console's instances share is out of reach",
            }
        raise
