"""Neighbours by input on by default, its model fetched from huggingface.co, and no kept input leaving the machine.

1. A console on this machine (a loopback listener) whose store no one has chosen for turns neighbours on by itself when it starts: the default model's
   pinned files are fetched from huggingface.co by plain GETs at the pinned revision, carrying nothing of a run.
2. Without a network the fetch fails; the setup page says why and that it is tried again at the next start; nothing is
   turned on, and every page of the console is drawn as before.
3. Turned off, it stays off: the console does not turn it on again. A public console, and one others reach, never turn
   it on by themselves.
4. With the local model, the kept inputs and outputs are embedded on this machine: every socket connection blocked and
   recorded, the store's kept texts go through the embedding, its records and its vectors, and no connection is tried.
5. The page says when the model is fetched and how large it is.
"""

from __future__ import annotations

import socket

import numpy as np
import pytest

from tests.test_neighbours import SPECS, held, recorded  # noqa: F401  (fixtures)

pytestmark = pytest.mark.skipif(
    not __import__("onetrace_console.neighbours", fromlist=["installed"]).installed(),
    reason="neighbours by input's packages are missing here",
)


@pytest.fixture
def store(held, tmp_path):  # noqa: F811
    import shutil

    from onetrace_console.neighbours import fetching
    from onetrace_console.store import Store

    original, _runs = held
    shutil.copytree(original.root, tmp_path / "store")
    copy = Store(tmp_path / "store")
    yield copy
    fetching.forget(copy)


def _wait(store):
    from onetrace_console.neighbours import fetching

    got = fetching.now(store)
    if got is not None and got.thread is not None:
        got.thread.join(timeout=60)
    return fetching.now(store)


@pytest.fixture(autouse=True)
def _by_default(monkeypatch):
    """The default as a console on this machine has it: on (the suite keeps it off elsewhere, `conftest`)."""
    monkeypatch.setenv("ONETRACE_NEIGHBOURS_BY_DEFAULT", "1")


def _config(public=False):
    from onetrace_console.config import Config

    return Config(sign_in={**Config().sign_in, "enabled": False}, public=public)


@pytest.fixture
def no_network(monkeypatch):
    """Every connection a socket would make is refused, and recorded."""
    tried: list = []

    def refuse(*a, **k):
        tried.append(a[1:] if len(a) > 1 else a)
        raise OSError("no network: this test blocks every connection")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    return tried


def test_a_store_no_one_chose_for_is_turned_on_by_fetching_the_pinned_model(store, monkeypatch, tmp_path, examined):
    from onetrace_console import serve
    from onetrace_console.neighbours import embedder

    asked: list[str] = []

    def get(url: str) -> bytes:
        asked.append(url)
        raise OSError("not fetched in this test")

    monkeypatch.setattr(embedder, "_get", get)
    monkeypatch.setattr(embedder.fetch, "__defaults__", (get, None))
    serve._neighbours_by_default(store, tmp_path / "pages", _config())
    _wait(store)
    examined(len(asked), "files asked for")
    model = embedder.MODELS[embedder.DEFAULT]
    allowed = {embedder.URL.format(repo=model.repo, revision=model.revision, path=p) for p in model.files}
    assert asked and set(asked) <= allowed, asked
    assert all(u.startswith("https://huggingface.co/") and "?" not in u for u in asked)


def test_without_a_network_the_page_says_so_and_nothing_else_changes(store, no_network, tmp_path, examined):
    from onetrace_console import serve
    from onetrace_console.neighbours import pages, settings
    from onetrace_console.render import render_all

    serve._neighbours_by_default(store, tmp_path / "pages", _config())
    got = _wait(store)
    page = pages.setup_page(store)
    drawn = render_all(store, generated_at="2026-12-09T00:00:00+00:00")
    examined(len(drawn), "pages drawn with no network")
    assert got is not None and got.refused and not got.running
    assert settings.read(store) is None and not settings.chosen(store)
    assert "could not be fetched" in page and "tried again the next time the console starts" in page
    assert drawn and not [k for k, v in drawn.items() if "could not be drawn" in v]


def test_turned_off_it_stays_off_and_a_public_console_never_turns_it_on(store, monkeypatch, tmp_path, examined):
    from onetrace_console import serve
    from onetrace_console.neighbours import fetching, settings

    started: list = []
    monkeypatch.setattr(fetching, "start", lambda *a, **k: started.append(a))
    serve._neighbours_by_default(store, tmp_path / "pages", _config(public=True))
    #: A console others reach, a deployment among them, waits for its operator.
    from dataclasses import replace

    serve._neighbours_by_default(store, tmp_path / "pages", replace(_config(), host="0.0.0.0"))
    settings.turn_off(store)
    serve._neighbours_by_default(store, tmp_path / "pages", _config())
    examined(2, "starts")
    assert started == [] and settings.chosen(store) and settings.read(store) is None


class _Encoding:
    def __init__(self, text: str):
        words = text.split()[:8] or ["empty"]
        self.ids = [1 + (hash(w) % 997) for w in words] + [0] * (8 - len(words[:8]))
        self.attention_mask = [1] * len(words[:8]) + [0] * (8 - len(words[:8]))
        self.type_ids = [0] * 8


class _Tokenizer:
    def __init__(self, seen: list):
        self.seen = seen

    def encode_batch(self, texts):
        self.seen.extend(texts)
        return [_Encoding(t) for t in texts]


class _Session:
    def run(self, names, feed):
        ids = feed["input_ids"]
        return [
            np.stack([np.stack([np.sin(ids[r] * (c + 1)) for c in range(8)], axis=-1) for r in range(len(ids))]).astype(
                np.float32
            )
        ]

    def get_providers(self):
        return ["CPUExecutionProvider"]


def test_with_the_local_model_no_kept_input_leaves_the_machine(store, no_network, monkeypatch, examined):
    """The local path end to end, its model a stand-in for onnxruntime's session and the tokenizer (their files are not
    on this machine in a test), every connection refused and recorded."""
    from onetrace_console.neighbours import batches, embedder, settings

    local = embedder.Local.__new__(embedder.Local)
    local.model, local.root = embedder.MODELS[embedder.DEFAULT], store.root
    local.max_length, local.engine_version, local.threads = 8, "1.31.0", 1
    local.files_digest = local.tokenizer_digest = "sha256:" + "0" * 64
    seen: list[str] = []
    local.tokenizer, local.session = _Tokenizer(seen), _Session()
    local.input_names = ["input_ids", "attention_mask", "token_type_ids"]
    local.output = type("O", (), {"name": "last_hidden_state", "type": "tensor(float)"})()
    monkeypatch.setattr(embedder, "check", lambda root, model: dict(model.files))
    monkeypatch.setattr(embedder, "make", lambda st, chosen: local)
    monkeypatch.setattr(embedder, "fetch", lambda *a, **k: dict(local.model.files))
    settings.turn_on(
        store, settings.DEFAULT_CHOICE, who="a test", confirmed=settings.confirmation(settings.DEFAULT_CHOICE)
    )
    made = batches.refresh(store)
    examined(len(seen), "kept texts embedded")
    assert made and seen, "nothing was embedded, so the test shows nothing"
    assert no_network == [], f"a connection was tried: {no_network}"


def test_the_page_says_when_the_model_is_fetched_and_how_large_it_is(store, examined):
    from onetrace_console.neighbours import pages

    page = pages.setup_page(store)
    examined(1, "setup page")
    assert "On by default" in page and "about 90 MB" in page and "huggingface.co" in page
    assert "when it first starts" in page and "nothing is sent anywhere" in page
    assert "A console others reach turns it on only when its operator does." in page
