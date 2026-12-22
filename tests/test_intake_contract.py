"""docs/intake.md, the contract for sending a run to a deployed console, against the route it describes.

Every answer the note lists is given by `POST /v1/runs` on a console on loopback, and the route can give no answer the
note does not list: the codes the route's own code can answer with are read from it, so a code added there fails
here until the note lists it. Each place the note names holds what it is named for, and its two examples send a
run folder `onetrace` made."""

from __future__ import annotations

import ast
import inspect
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tarfile
import textwrap
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from pathlib import Path

import pytest

from onetrace_console import ingest
from onetrace_console.accounts import AccountStore
from onetrace_console.config import Config
from onetrace_console.ingester_tokens import TokenStore
from onetrace_console.rate_limit import ConcurrencyLimiter, RateLimiter
from onetrace_console.serve import ACCOUNTS_DIRNAME, TOKENS_DIRNAME, Handler
from onetrace_console.sessions import SessionStore
from tests.conftest import RUN_FOLDER, serving
from tests.http_limits import limit

REPO = Path(__file__).resolve().parent.parent
NOTE = REPO / "docs" / "intake.md"
ROW = re.compile(r"^\| `(\d{3})` \|(.*)$")
#: A code citation, `path:first-last`: the whole statement (or the whole expression starting at the first line's first
#: character) the note points at, both ends pinned (`test_each_citation_is_a_whole_statement_first_to_last`).
PLACE = re.compile(r"`((?:src|tests|tools)/[\w/.-]+\.py):(\d+)-(\d+)`")
#: Any code citation, ranged or not: each must be a range.
CITED = re.compile(r"`((?:src|tests|tools)/[\w/.-]+\.py):[\d-]+`")

#: Codes these functions answer with that never reach `POST /v1/runs`, each with the reason. A function on the route's
#: way that gains a code fails `test_the_route_answers_with_no_code_the_note_does_not_list`.
NOT_THIS_ROUTE = {
    "_enforce_role": {404: "a route the role table does not hold; /v1/runs is in it"},
    "_refuse_unsigned": {303: "a GET's redirect to sign in; this route is a POST"},
}
#: The handler's functions a `POST /v1/runs` passes through, in order.
ON_THE_WAY = (
    "_local_guard",
    "_same_origin_guard",
    "_enforce_role",
    "_refuse_unsigned",
    "_handle_ingest",
    "_ingest_locked",
    "_audited",
    "_unhandled",
)
SAVED = (
    "config",
    "account_store",
    "session_store",
    "token_store",
    "rate_limit_per_account",
    "rate_limit_per_client",
    "rate_limit_concurrent_hashes",
    "local_port",
)


def _listed() -> dict[int, str]:
    """The route's answers as the note's table lists them: code -> the row's text."""
    rows = {}
    for line in NOTE.read_text(encoding="utf-8").splitlines():
        m = ROW.match(line)
        if m:
            assert int(m.group(1)) not in rows, f"the note lists {m.group(1)} twice"
            rows[int(m.group(1))] = m.group(2)
    return rows


def _codes(node: ast.AST) -> set[int]:
    """Status codes a piece of the handler answers with: the first argument of `_respond`, `_respond_json` and
    `send_error`, and a `status=` given to a `Rejection`."""
    found = set()
    for call in ast.walk(node):
        if not isinstance(call, ast.Call):
            continue
        name = call.func.attr if isinstance(call.func, ast.Attribute) else getattr(call.func, "id", "")
        if name in ("_respond", "_respond_json", "send_error") and call.args:
            first = call.args[0]
            if isinstance(first, ast.Constant) and isinstance(first.value, int):
                found.add(first.value)
        if name == "Rejection":
            for kw in call.keywords:
                if kw.arg == "status" and isinstance(kw.value, ast.Constant):
                    found.add(kw.value.value)
    return found


def _function(obj) -> ast.FunctionDef:
    tree = ast.parse(textwrap.dedent(inspect.getsource(obj)))
    fn = tree.body[0]
    assert isinstance(fn, ast.FunctionDef)
    return fn


def _do_post_for_this_route() -> set[int]:
    """`_do_post`'s codes before it dispatches by path, and in its `/v1/runs` branch alone."""
    fn = _function(Handler._do_post)
    found: set[int] = set()
    branch = None
    for stmt in fn.body:
        ifs = [s for s in stmt.body if isinstance(s, ast.If)] if isinstance(stmt, ast.Try) else []
        if ifs and "/v1/runs" in ast.unparse(ifs[0].test):
            branch = ifs[0]
            break
        found |= _codes(stmt)
    assert branch is not None, "_do_post no longer dispatches in a try whose first branch is /v1/runs"
    for stmt in branch.body:
        found |= _codes(stmt)
    return found


def _route_codes() -> set[int]:
    found = _do_post_for_this_route()
    for name in ON_THE_WAY:
        codes = _codes(_function(getattr(Handler, name)))
        excluded = NOT_THIS_ROUTE.get(name, {})
        assert set(excluded) <= codes, (
            f"{name} no longer answers {sorted(set(excluded) - codes)}; drop it from NOT_THIS_ROUTE"
        )
        found |= codes - set(excluded)
    #: The refusals `accept` returns are answered with their own status (`_ingest_locked`), 422 where none is given.
    found |= _codes(_function(ingest.accept))
    found.add(ingest.Rejection.__dataclass_fields__["status"].default)
    return found


def test_the_route_answers_with_no_code_the_note_does_not_list(examined):
    route, listed = _route_codes(), set(_listed())
    examined(len(route), "status codes the route's code answers with")
    assert route - listed == set(), f"the route answers {sorted(route - listed)}, which docs/intake.md does not list"
    assert listed - route == set(), f"docs/intake.md lists {sorted(listed - route)}, which the route never answers"


def test_each_place_the_note_names_is_there_and_each_answer_s_place_holds_its_code(examined):
    text = NOTE.read_text(encoding="utf-8")
    places = PLACE.findall(text)
    examined(len(places), "places the note names")
    for path, first, last in places:
        lines = (REPO / path).read_text(encoding="utf-8").splitlines()
        assert 1 <= int(first) <= int(last) <= len(lines), (
            f"{path}:{first}-{last} is past the file's end ({len(lines)} lines)"
        )
    for code, row in _listed().items():
        cells = [c.strip() for c in row.split("|")]
        named = PLACE.findall(cells[-2])
        assert named, f"the row for {code} names no place"
        for path, first, _last in named:
            said = (REPO / path).read_text(encoding="utf-8").splitlines()[int(first) - 1]
            assert str(code) in said, f"{path}:{first}, named for {code}, reads {said.strip()!r}"


#: Each code citation of the note, in the note's order, by its file's name and a word its first line holds: a range
#: that moved onto another statement of the same shape is caught by its word (O31). A citation added or removed
#: changes this table with it.
WORDS = (
    ("serve.py", "split.path"),
    ("folder_load.py", "delivery"),
    ("ingest.py", "read_tar"),
    ("ingest.py", "check_sums"),
    ("ingest.py", "_manifest"),
    ("folder_load.py", "delivery"),
    ("config.py", "max_request_body"),
    ("config.py", "request_timeout_seconds"),
    ("serve.py", "_bearer_token"),
    ("roles.py", "ingester"),
    ("roles.py", "/v1/runs"),
    ("__main__.py", "tokens.create"),
    ("__main__.py", "token (shown once, store it now): {raw}"),
    ("ingester_tokens.py", "_hash_token"),
    ("__main__.py", "tokens.revoke"),
    ("ingester_tokens.py", "record.revoked"),
    ("serve.py", "(said"),
    ("serve.py", "rate_limit_per_account"),
    ("serve.py", "200"),
    ("serve.py", "Content-Length is not an integer: {raw_length!r}\\n"),
    ("serve.py", "Content-Length is negative: {length}\\n"),
    ("serve.py", "400"),
    ("serve.py", "sign-in or a bearer token is required\\n"),
    ("serve.py", "this credential does not grant the required role\\n"),
    ("serve.py", "403"),
    ("serve.py", "REFUSAL"),
    ("serve.py", "local mode refuses a write from another origin\\n"),
    ("serve.py", "local mode refuses a write from another site\\n"),
    ("serve.py", "refused: this request comes from another origin than this console's\\n"),
    ("serve.py", "(said"),
    ("serve.py", "request body did not arrive in full within the configured timeout\\n"),
    ("ingest.py", "HELD_OTHER_BYTES"),
    ("ingest.py", '"\\n".join(rows)'),
    ("ingest.py", "HELD_MISSING.format"),
    ("serve.py", "413"),
    ("serve.py", "421"),
    ("ingest.py", "422"),
    ("serve.py", "SERVER_ERROR.format"),
    ("serve.py", "Retry-After"),
    ("serve.py", "Not done"),
    ("ingest.py", "BEING_WRITTEN"),
    ("ingest.py", "STORE_BUSY"),
    ("serve.py", "Not done"),
    ("ingest.py", "DAMAGED UPLOAD"),
    ("ingest.py", "key = ("),
    ("ingest.py", "Accepted"),
    ("serve.py", "accepted.created"),
    ("serve.py", "run_and_record"),
    ("ingest.py", "HELD_OTHER_BYTES"),
    ("ingest.py", "Accepted"),
    ("config.py", "tls_cert_path"),
    ("signin.py", "tls_configured"),
    ("serve.py", "try:"),
    ("signin.py", "config.sign_in.get"),
)


def test_each_citation_s_first_line_holds_its_word(examined):
    places = PLACE.findall(NOTE.read_text(encoding="utf-8"))
    examined(len(places), "code citations, each by its word")
    assert [Path(path).name for path, _first, _last in places] == [name for name, _word in WORDS]
    wrong = []
    for (path, first, last), (_name, word) in zip(places, WORDS):
        said = (REPO / path).read_text(encoding="utf-8").splitlines()[int(first) - 1]
        if word not in said:
            wrong.append(f"{path}:{first}-{last} reads {said.strip()!r}, not {word!r}")
    assert wrong == []


def _units(path: str) -> set[tuple[int, int]]:
    """Each (first line, last line) a citation of `path` may name: a whole statement, or a whole expression starting at
    its first line's first character (an entry of a literal)."""
    import ast

    source = (REPO / path).read_text(encoding="utf-8")
    lines = source.splitlines()
    out: set[tuple[int, int]] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.stmt):
            out.add((node.lineno, node.end_lineno or node.lineno))
        elif isinstance(node, ast.expr):
            line = lines[node.lineno - 1]
            if node.col_offset == len(line) - len(line.lstrip()):
                out.add((node.lineno, node.end_lineno or node.lineno))
    return out


def test_each_citation_is_a_whole_statement_first_to_last(examined):
    """Both ends pinned: a range that no longer starts and ends where its statement does (code added inside it, or
    above it without the note following) fails here, naming it."""
    text = NOTE.read_text(encoding="utf-8")
    cited = CITED.findall(text)
    places = PLACE.findall(text)
    examined(len(cited), "code citations in the note")
    assert len(places) == len(cited), "each code citation is a range, path:first-last"
    units: dict[str, set[tuple[int, int]]] = {}
    wrong = []
    for path, first, last in places:
        if path not in units:
            units[path] = _units(path)
        if (int(first), int(last)) not in units[path]:
            wrong.append(f"{path}:{first}-{last}")
    assert wrong == []


# ----------------------------------------------------------------------------- a console on loopback


@contextmanager
def _console(tmp_path: Path, listen: str = "127.0.0.1", **config):
    """A console with sign-in on and one ingester token, or with `sign_in` given, as it says: (base URL, token). It
    listens on `listen`, and is reached on 127.0.0.1."""
    saved = {name: getattr(Handler, name, None) for name in SAVED}
    with serving(tmp_path, host=listen) as (base, store_root):
        sign_in = config.pop("sign_in", {"enabled": True})
        Handler.config = Config(sign_in=sign_in, **config)
        Handler.account_store = AccountStore(store_root / ACCOUNTS_DIRNAME)
        Handler.token_store = TokenStore(store_root / TOKENS_DIRNAME)
        _record, token = Handler.token_store.create("pipeline")
        Handler.session_store = SessionStore(idle_timeout_seconds=1800, absolute_timeout_seconds=43200)
        Handler.rate_limit_per_account = RateLimiter(max_attempts=100, window_seconds=60)
        Handler.rate_limit_per_client = RateLimiter(max_attempts=100, window_seconds=60)
        Handler.rate_limit_concurrent_hashes = ConcurrencyLimiter(max_concurrent=100)
        try:
            yield base, token
        finally:
            for name, value in saved.items():
                setattr(Handler, name, value)


def _python_example() -> str:
    return _example("python")


def _example(lang: str) -> str:
    blocks = re.findall(rf"^```{lang}\n(.*?)^```$", NOTE.read_text(encoding="utf-8"), flags=re.S | re.M)
    assert len(blocks) == 1, f"docs/intake.md holds {len(blocks)} {lang} examples, not one"
    return blocks[0]


def _send(base: str, token: str | None, body: bytes, headers: dict | None = None):
    """(status, headers, answer): the answer is JSON where it is, else text."""
    sent = {"Content-Type": "application/x-tar", **(headers or {})}
    if token is not None:
        sent["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(base + "/v1/runs", data=body, method="POST", headers=sent)
    try:
        with urllib.request.urlopen(request, timeout=limit(120)) as answer:
            status, got, raw = answer.status, answer.headers, answer.read()
    except urllib.error.HTTPError as e:
        status, got, raw = e.code, e.headers, e.read()
    try:
        return status, got, json.loads(raw)
    except ValueError:
        return status, got, raw.decode("utf-8", "replace")


def _raw(base: str, request: bytes, *, then: bytes = b"", wait: float = 0.0) -> tuple[int, str]:
    """One request written as bytes, `then` after `wait` seconds: the answer's status and text."""
    host, port = base.removeprefix("http://").split(":")
    with socket.create_connection((host, int(port)), timeout=limit(60)) as s:
        s.sendall(request)
        if wait:
            time.sleep(wait)
        if then:
            try:
                s.sendall(then)
            except OSError:
                pass
        got = b""
        while True:
            try:
                part = s.recv(65536)
            except (ConnectionResetError, TimeoutError):
                break
            if not part:
                break
            got += part
    head = got.decode("latin-1")
    return int(head.split(" ", 2)[1]), head


def _delivery() -> bytes:
    namespace: dict = {"__name__": "send_run"}
    exec(compile(_python_example(), "send_run.py", "exec"), namespace)  # noqa: S102 - the note's own example
    return namespace["delivery"](RUN_FOLDER)


def _new(base: str, token: str, size: int | None = None) -> bytes:
    body = _delivery()
    head = f"POST /v1/runs HTTP/1.1\r\nHost: {base.removeprefix('http://')}\r\nAuthorization: Bearer {token}\r\n"
    return (head + f"Content-Length: {len(body) if size is None else size}\r\nConnection: close\r\n\r\n").encode()


def _runs() -> int:
    return len(Handler.store.runs())


# ----------------------------------------------------------------------------- each answer the note lists


def answer_200(tmp_path, monkeypatch):
    with _console(tmp_path) as (base, token):
        status, _h, said = _send(base, token, _delivery())
        assert said["accepted"] is True and set(said) >= {"run_key", "run_id", "check_verdict", "pages", "stored"}, said
        again, _h, said_again = _send(base, token, _delivery())
        assert again == 200 and said_again["run_key"] == said["run_key"] and _runs() == 1
        #: The same code for both; `stored` tells a new run from one held already.
        assert (said["stored"], said_again["stored"]) == ("new", "held"), (said, said_again)
        return status


def answer_400(tmp_path, monkeypatch):
    with _console(tmp_path) as (base, token):
        head = f"POST /v1/runs HTTP/1.1\r\nHost: {base.removeprefix('http://')}\r\nAuthorization: Bearer {token}\r\n"
        status, text = _raw(base, (head + "Content-Length: many\r\nConnection: close\r\n\r\n").encode())
        assert "Content-Length is not an integer" in text and _runs() == 0
        return status


def answer_401(tmp_path, monkeypatch):
    with _console(tmp_path) as (base, _token):
        status, _h, said = _send(base, None, _delivery())
        assert "bearer token is required" in said and _runs() == 0
        revoked, _h, _said = _send(base, "not-a-token", _delivery())
        assert revoked == 401
        return status


def answer_403(tmp_path, monkeypatch):
    with _console(tmp_path, sign_in={"enabled": False}) as (base, _token):
        Handler.local_port = int(base.rsplit(":", 1)[1])
        status, _h, said = _send(base, None, _delivery(), {"Origin": "http://elsewhere.example"})
        assert "refuses a write from another origin" in said and _runs() == 0
        return status


def answer_408(tmp_path, monkeypatch):
    with _console(tmp_path, request_timeout_seconds=1.0) as (base, token):
        body = _delivery()
        status, text = _raw(base, _new(base, token), then=body[:10], wait=0.2)
        assert "did not arrive in full" in text and _runs() == 0
        return status


def answer_409(tmp_path, monkeypatch):
    from onetrace_console.store import StoreError

    with _console(tmp_path) as (base, token):

        def unreadable(self, key):
            raise StoreError(f"the record of {key} cannot be read")

        monkeypatch.setattr(type(Handler.store), "get_run", unreadable)
        status, _h, said = _send(base, token, _delivery())
        assert said["accepted"] is False and "cannot be read" in said["body"]
        return status


def answer_413(tmp_path, monkeypatch):
    with _console(tmp_path, max_request_body=1000) as (base, token):
        status, text = _raw(base, _new(base, token))
        assert "exceeds the configured 1000-byte limit" in text and _runs() == 0
        return status


def answer_421(tmp_path, monkeypatch):
    with _console(tmp_path, sign_in={"enabled": False}) as (base, _token):
        Handler.local_port = int(base.rsplit(":", 1)[1])
        status, text = _raw(base, b"POST /v1/runs HTTP/1.1\r\nHost: elsewhere.example\r\nContent-Length: 0\r\n\r\n")
        assert "answers only its own loopback address" in text and _runs() == 0
        return status


def answer_422(tmp_path, monkeypatch):
    with _console(tmp_path) as (base, token):
        status, _h, said = _send(base, token, b"not an archive")
        assert said["accepted"] is False and said["rows"] and _runs() == 0
        return status


def answer_500(tmp_path, monkeypatch):
    with _console(tmp_path) as (base, token):

        def failing(*args, **kwargs):
            raise RuntimeError("planted")

        monkeypatch.setattr(ingest, "accept", failing)
        status, _h, said = _send(base, token, _delivery())
        assert "under reference" in said and "planted" not in said
        return status


def answer_503(tmp_path, monkeypatch):
    from onetrace_console.storage import Busy

    with _console(tmp_path) as (base, token):

        def busy(self, data):
            raise Busy("held by another process")

        monkeypatch.setattr(type(Handler.store), "put", busy)
        status, headers, said = _send(base, token, _delivery())
        assert headers.get("Retry-After") == "1" and said["accepted"] is False
        return status


ANSWERS = {int(name.removeprefix("answer_")): fn for name, fn in globals().items() if name.startswith("answer_")}


def test_each_answer_the_note_lists_is_tried(examined):
    examined(len(ANSWERS), "answers tried")
    assert set(ANSWERS) == set(_listed())


@pytest.mark.parametrize("code", sorted(ANSWERS))
def test_the_route_gives_each_answer_the_note_lists(code, tmp_path, monkeypatch):
    assert ANSWERS[code](tmp_path, monkeypatch) == code


def test_other_bytes_under_a_held_key_are_refused_409_and_the_held_run_kept(tmp_path):
    with _console(tmp_path) as (base, token):
        status, _h, said = _send(base, token, _delivery())
        assert status == 200
        held = Handler.store.get_run(said["run_key"])
        folder = tmp_path / "other"
        shutil.copytree(RUN_FOLDER, folder)
        (folder / "notes.txt").write_text("a file the first delivery did not hold\n", encoding="utf-8")
        namespace: dict = {"__name__": "send_run"}
        exec(compile(_python_example(), "send_run.py", "exec"), namespace)  # noqa: S102 - the note's own example
        again, _h, said_again = _send(base, token, namespace["delivery"](folder))
        assert again == 409, (again, said_again)
        assert said_again["accepted"] is False and "already held, with other bytes" in said_again["body"]
        now = Handler.store.get_run(said["run_key"])
        assert (now.listing, now.received_at, now.chain_head) == (held.listing, held.received_at, held.chain_head)
        assert "notes.txt" not in dict(now.listing) and _runs() == 1
        #: The same files again, in another archive of them (another order, other times), are the same bytes: 200.
        first = _delivery()
        repacked = io.BytesIO()
        with tarfile.open(fileobj=io.BytesIO(first)) as src, tarfile.open(fileobj=repacked, mode="w") as out:
            for member in reversed(src.getmembers()):
                member.mtime += 3600
                out.addfile(member, src.extractfile(member) if member.isfile() else None)
        assert repacked.getvalue() != first
        same, _h, said_same = _send(base, token, repacked.getvalue())
        assert same == 200 and said_same["run_key"] == said["run_key"], (same, said_same)


@pytest.mark.parametrize("other", ["one file more", "one file fewer", "one file changed"])
def test_a_held_run_s_files_with_one_more_one_fewer_or_one_changed_are_refused_409(tmp_path, other):
    """The held run is the run folder and `notes.txt`; each delivery after it differs from it by one file only."""
    namespace: dict = {"__name__": "send_run"}
    exec(compile(_python_example(), "send_run.py", "exec"), namespace)  # noqa: S102 - the note's own example
    held_folder = tmp_path / "held"
    shutil.copytree(RUN_FOLDER, held_folder)
    (held_folder / "notes.txt").write_text("held\n", encoding="utf-8")
    folder = tmp_path / "other"
    if other == "one file fewer":
        shutil.copytree(RUN_FOLDER, folder)
    else:
        shutil.copytree(held_folder, folder)
        if other == "one file more":
            (folder / "more.txt").write_text("more\n", encoding="utf-8")
        else:
            (folder / "notes.txt").write_text("changed\n", encoding="utf-8")
    with _console(tmp_path) as (base, token):
        status, _h, said = _send(base, token, namespace["delivery"](held_folder))
        assert status == 200, said
        held = Handler.store.get_run(said["run_key"])
        again, _h, said_again = _send(base, token, namespace["delivery"](folder))
        assert again == 409 and said_again["accepted"] is False, (again, said_again)
        assert "already held, with other bytes" in said_again["body"]
        now = Handler.store.get_run(said["run_key"])
        assert (now.listing, now.received_at) == (held.listing, held.received_at) and _runs() == 1
        same, _h, said_same = _send(base, token, namespace["delivery"](held_folder))
        assert same == 200 and said_same["run_key"] == said["run_key"], (same, said_same)


def test_accepted_says_the_code_the_route_answers_for_a_new_and_a_held_run():
    """`Accepted` is the route's 200 for both, as its docstring says; never the 201 it once named."""
    assert ingest.Accepted.__dataclass_fields__["status"].default == 200
    assert "201" not in (ingest.Accepted.__doc__ or "")


def test_with_sign_in_off_a_delivery_on_a_listener_not_loopback_is_refused_403_naming_the_fix(tmp_path):
    """A console listening on every address, reached here on 127.0.0.1: the listener is what counts, not the caller."""
    with _console(tmp_path, listen="0.0.0.0", sign_in={"enabled": False}) as (base, _token):
        status, _h, said = _send(base, None, _delivery())
        assert status == 403, (status, said)
        assert "sign-in is off" in said and "sign_in.enabled" in said and _runs() == 0, said


@pytest.mark.parametrize(
    ("address", "loopback"),
    [
        ("127.0.0.1", True),
        ("127.0.0.2", True),
        ("::1", True),
        ("::ffff:127.0.0.1", True),
        ("0.0.0.0", False),
        ("::", False),
        ("10.0.0.5", False),
        ("::ffff:10.0.0.5", False),
        ("localhost", False),
        ("", False),
    ],
)
def test_which_listening_addresses_are_loopback(address, loopback):
    """The address a listener is bound to, as the server holds it: a name is never taken for loopback."""
    from onetrace_console.serve import _loopback_listener

    assert _loopback_listener(address) is loopback


def test_with_sign_in_off_a_delivery_on_a_loopback_listener_is_taken_as_before(tmp_path):
    with _console(tmp_path, sign_in={"enabled": False}) as (base, _token):
        status, _h, said = _send(base, None, _delivery())
        assert status == 200 and said["accepted"] is True and _runs() == 1, (status, said)


def test_the_audit_failure_s_503_says_when_to_try_again_as_the_other_two_do(tmp_path, monkeypatch):
    """The audit log refusing a delivery's entry: 503, the run taken back, and `Retry-After: 1`."""
    from onetrace_console.audit import AuditRefused

    class Refusing:
        def record(self, *args, **kwargs):
            raise AuditRefused("the audit log could not record it")

    with _console(tmp_path) as (base, token):
        monkeypatch.setattr(Handler, "audit", Refusing())
        status, headers, said = _send(base, token, _delivery())
        assert status == 503 and "Not done: the audit log could not record it" in said, (status, said)
        assert headers.get("Retry-After") == "1" and _runs() == 0, dict(headers)


# ----------------------------------------------------------------------------- the two examples


def test_the_python_example_sends_a_run_folder_once_however_often_it_is_sent(tmp_path):
    script = tmp_path / "send_run.py"
    script.write_text(_python_example(), encoding="utf-8")
    with _console(tmp_path) as (base, token):
        env = {**os.environ, "CONSOLE_URL": base, "CONSOLE_TOKEN": token}
        for _ in range(2):
            done = subprocess.run(
                [sys.executable, "-I", str(script), str(RUN_FOLDER)],
                env=env,
                capture_output=True,
                text=True,
                timeout=300,
            )
            assert done.returncode == 0, done.stdout + done.stderr
            assert done.stdout.startswith("200 ") and json.loads(done.stdout[4:])["accepted"] is True
            assert token not in done.stdout + done.stderr
        assert _runs() == 1
        env["CONSOLE_TOKEN"] = "not-a-token"
        refused = subprocess.run(
            [sys.executable, "-I", str(script), str(RUN_FOLDER)], env=env, capture_output=True, text=True, timeout=300
        )
        assert refused.returncode == 1 and refused.stdout.startswith("401 ")


def _gnu(tool: str) -> bool:
    path = shutil.which(tool)
    if path is None:
        return False
    try:
        out = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=30).stdout
    except OSError:
        return False
    return "GNU" in out or "coreutils" in out or tool == "curl"


@pytest.mark.skipif(
    not sys.platform.startswith("linux") or not all(_gnu(t) for t in ("find", "tar", "sha256sum", "xargs", "curl")),
    reason="the curl example is for a Linux shell with GNU find, tar, sha256sum and xargs, and curl",
)
def test_the_curl_example_sends_a_run_folder_and_says_refused_apart_from_done(tmp_path):
    script = tmp_path / "send-run"
    script.write_text(_example("sh"), encoding="utf-8")
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    with _console(tmp_path) as (base, token):
        env = {**os.environ, "CONSOLE_URL": base, "CONSOLE_TOKEN": token, "TMPDIR": str(scratch)}
        done = subprocess.run(
            ["sh", str(script), str(RUN_FOLDER)], env=env, capture_output=True, text=True, timeout=300
        )
        assert done.returncode == 0, done.stdout + done.stderr
        assert json.loads(done.stdout)["accepted"] is True and _runs() == 1
        assert list(scratch.iterdir()) == [], "the example leaves its working folder behind"
        env["CONSOLE_TOKEN"] = "not-a-token"
        refused = subprocess.run(
            ["sh", str(script), str(RUN_FOLDER)], env=env, capture_output=True, text=True, timeout=300
        )
        assert refused.returncode == 1 and "bearer token is required" in refused.stdout
        assert token not in done.stdout + done.stderr


def test_a_folder_still_being_recorded_is_not_sent_by_either_example(tmp_path):
    folder = tmp_path / "recording"
    shutil.copytree(RUN_FOLDER, folder)
    (folder / ".lock").write_text("", encoding="utf-8")
    namespace: dict = {"__name__": "send_run"}
    exec(compile(_python_example(), "send_run.py", "exec"), namespace)  # noqa: S102 - the note's own example
    with pytest.raises(SystemExit, match="still being recorded"):
        namespace["delivery"](folder)
    if sys.platform.startswith("linux") and shutil.which("sh"):
        script = tmp_path / "send-run"
        script.write_text(_example("sh"), encoding="utf-8")
        env = {**os.environ, "CONSOLE_URL": "http://127.0.0.1:9", "CONSOLE_TOKEN": "unused"}
        said = subprocess.run(["sh", str(script), str(folder)], env=env, capture_output=True, text=True, timeout=60)
        assert said.returncode == 1 and "still being recorded" in said.stderr


def test_the_python_example_s_archive_is_the_one_a_folder_load_delivers():
    from onetrace_console.folder_load import delivery

    assert _delivery() == delivery(RUN_FOLDER)


def test_the_readme_points_to_the_note():
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    section = readme.split("## Sending runs to a deployed console", 1)
    assert len(section) == 2, "the README has no section 'Sending runs to a deployed console'"
    assert "(docs/intake.md)" in section[1].split("\n## ", 1)[0]


def test_the_note_names_only_tokens_from_the_environment_in_its_examples():
    for lang in ("sh", "python"):
        code = _example(lang)
        assert "CONSOLE_TOKEN" in code
        assert not re.search(r"[?&]token=", code), f"the {lang} example puts a token in a URL"
