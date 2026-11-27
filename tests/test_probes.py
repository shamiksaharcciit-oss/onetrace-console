"""The container's probes (`serve.Handler._probe`): `/healthz` says the process answers, reading and writing nothing;
`/readyz` says whether the store, the index and the replicas' database each answer, and which did not. Neither writes
the access log, so a full disk fails neither; `/health` stays as it is."""

from __future__ import annotations

import json
import urllib.error
import urllib.request

from tests.http_limits import limit


def _get(url: str) -> tuple[int, str, bytes]:
    try:
        with urllib.request.urlopen(url, timeout=limit(30)) as r:
            return r.status, r.headers.get("Content-Type", ""), r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Content-Type", ""), e.read()


def _logged(store_root) -> bytes:
    return b"".join(p.read_bytes() for p in sorted((store_root / "access_log").glob("*")) if p.is_file())


def test_healthz_says_the_process_answers_and_writes_nothing(server):
    base, store_root = server
    before = _logged(store_root)
    assert _get(base + "/healthz") == (200, "text/plain", b"ok\n")
    assert _logged(store_root) == before
    assert _get(base + "/health")[0] == 200
    assert _logged(store_root) != before


def test_readyz_names_each_part_and_is_ready_on_one_console_with_no_index(server, monkeypatch):
    from onetrace_console import index_cli

    monkeypatch.delenv(index_cli.DSN_VARIABLE, raising=False)
    base, store_root = server
    before = _logged(store_root)
    status, kind, body = _get(base + "/readyz")
    said = json.loads(body)
    assert (status, kind) == (200, "application/json")
    assert said == {"ready": True, "store": "ok: 0 runs", "index": "none named", "replicas": "one console"}
    assert _logged(store_root) == before


def test_readyz_is_503_where_the_index_named_does_not_answer_and_says_so_without_its_connection_string(
    server, monkeypatch
):
    import pytest

    pytest.importorskip("psycopg")
    from onetrace_console import index_cli

    secret = "a-password-never-printed"
    monkeypatch.setenv(index_cli.DSN_VARIABLE, f"host=/nonexistent-folder port=1 password={secret} connect_timeout=1")
    base, _ = server
    status, _, body = _get(base + "/readyz")
    said = json.loads(body)
    assert status == 503 and said["ready"] is False
    assert said["index"].startswith("no answer (") and said["store"] == "ok: 0 runs"
    assert secret not in body.decode("utf-8")
