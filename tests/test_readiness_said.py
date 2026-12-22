"""`/readyz` says why in the console's log, and a probe whose prober has gone is one line.

Run 2 (17 Dec): every replica answered /readyz 503 for fifteen minutes and its log never said which part was not
ready (the index, never built); the platform's prober reads only the status. And a prober that went before its answer
was written left a traceback.

1. A part that becomes not ready is logged once, naming itself and what it found; the same reading again logs nothing;
   a part that answers again is logged once more; a ready console logs nothing.
2. A probe answered after its prober has gone logs one line, naming the path and the status, and no traceback.
"""

from __future__ import annotations

import contextlib
import io

NOT_BUILT = "not built: run onetrace-console index rebuild"


class _Store:
    backend = None


def _readiness(monkeypatch, live):
    """readiness() with a store that lists no runs and an index whose live schema is `live` (None: not built)."""
    from onetrace_console import index_pg, pg_auth, serve, storage

    monkeypatch.setattr(storage, "names", lambda backend, prefix: [])
    monkeypatch.setenv("ONETRACE_CONSOLE_INDEX__DSN", "host=example.invalid")

    class Conn:
        def execute(self, sql):
            return type("R", (), {"fetchone": lambda self: (0,)})()

    monkeypatch.setattr(pg_auth, "connect", lambda *a, **kw: contextlib.nullcontext(Conn()))
    monkeypatch.setattr(index_pg, "live", lambda conn: live)
    return serve.readiness(_Store())


def test_a_part_that_turns_not_ready_is_logged_once_and_once_more_when_it_answers(monkeypatch, capsys, examined):
    from onetrace_console import serve

    monkeypatch.setattr(serve, "READINESS_SEEN", {}, raising=False)
    said = [_readiness(monkeypatch, None)[0] for _ in range(3)]
    first = capsys.readouterr().err.splitlines()
    again = _readiness(monkeypatch, ("idx_1",))[0]
    second = capsys.readouterr().err.splitlines()
    _readiness(monkeypatch, ("idx_1",))
    third = capsys.readouterr().err.splitlines()
    examined(5, "readiness readings")
    assert (said, again) == ([503, 503, 503], 200)
    assert first == [f"readiness: index not ready: {NOT_BUILT}"]
    assert second == ["readiness: index ready again: ok: 0 runs, live as idx_1"]
    assert third == []


def test_a_probe_whose_prober_has_gone_logs_one_line_and_no_traceback(monkeypatch, capsys, examined):
    from onetrace_console import serve

    class Gone(io.RawIOBase):
        def write(self, b):
            raise BrokenPipeError(32, "Broken pipe")

    handler = object.__new__(serve.Handler)
    handler.path = "/healthz"
    handler.wfile = Gone()
    monkeypatch.setattr(serve.Handler, "send_response", lambda self, code, message=None: None)
    monkeypatch.setattr(serve.Handler, "send_header", lambda self, k, v: None)
    monkeypatch.setattr(serve.Handler, "end_headers", lambda self: None)
    try:
        handler._probe()
        escaped = None
    except OSError as e:
        escaped = type(e).__name__
    err = capsys.readouterr().err
    examined(1, "a probe with its prober gone")
    assert (escaped, err.splitlines()) == (None, ["probe: /healthz answered 200; the prober had gone"])
