"""Every JSON file Explain writes is written as bytes, as `memory.json` is: an attempt kept, the running state, a check's
output, the verifier's line kept, and a public build's `kept.json`. With text mode writing Windows' newline, none of
them holds a CR byte, so each is the same file on every platform.
"""

from __future__ import annotations

import ast
import pathlib
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from onetrace_console import explain

SRC = Path(explain.__file__)


@pytest.fixture
def as_on_windows(monkeypatch):
    """Text mode writes Windows' newline, as it does there."""
    real = pathlib.Path.write_text

    def write_text(self, data, encoding=None, errors=None, newline=None):
        return real(self, data, encoding=encoding, errors=errors, newline="\r\n" if newline is None else newline)

    monkeypatch.setattr(pathlib.Path, "write_text", write_text)


def _no_cr(folder: Path) -> list[Path]:
    files = sorted(p for p in folder.rglob("*") if p.is_file())
    assert files, f"nothing was written under {folder}"
    assert [p for p in files if b"\r" in p.read_bytes()] == []
    return files


def test_an_attempt_kept_holds_no_cr(as_on_windows, tmp_path, examined):
    proc = SimpleNamespace(returncode=1, stdout=b"one\ntwo\n", stderr=b"three\n")
    explain._keep(tmp_path, "explain", ["--pair", "a", "b"], proc, note="said\nover two lines", steps={"read": 1.25})
    examined(len(_no_cr(tmp_path / "attempts")), "attempts")


def test_the_running_state_holds_no_cr(as_on_windows, tmp_path, examined):
    explain._set_state(tmp_path, {"state": "running", "said": "line one\nline two"})
    examined(len(_no_cr(tmp_path)), "state files")


def test_a_check_s_output_kept_holds_no_cr(as_on_windows, tmp_path, monkeypatch, examined):
    monkeypatch.setattr(explain, "explanations", lambda store, key: [{"record": "r1", "checks": [["true"]]}])
    monkeypatch.setattr(explain, "check_argv", lambda check: ["true"])
    monkeypatch.setattr(explain, "check_lines", lambda found: ["true"])
    monkeypatch.setattr(explain, "folder_of", lambda store, key: tmp_path)
    monkeypatch.setattr(
        subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=0, stdout=b"ok\nfine\n", stderr=b"")
    )
    explain.run_check(object(), "k", "r1", 0)
    examined(len(_no_cr(tmp_path / "checks")), "checks kept")


def test_the_verifier_s_line_kept_holds_no_cr(as_on_windows, tmp_path, monkeypatch, examined):
    monkeypatch.setattr(explain, "folder_of", lambda store, key: tmp_path)
    monkeypatch.setattr(explain, "_chain_head", lambda run: "head")
    monkeypatch.setattr(explain, "_record_verifies", lambda run: (True, "verified\nover two lines"))
    explain.verified(object(), "k", "r1")
    examined(len(_no_cr(tmp_path / "verified")), "lines kept")


def test_a_public_build_s_kept_json_holds_no_cr(as_on_windows, tmp_path, monkeypatch, examined):
    (tmp_path / "source" / "explain").mkdir(parents=True)
    (tmp_path / "source" / "explain" / "stray.txt").write_bytes(b"not a record")
    monkeypatch.setattr(explain, "_held_pairs", lambda store: {})
    explain.keep(tmp_path / "source", SimpleNamespace(root=tmp_path / "store"))
    examined(len(_no_cr(tmp_path / "store")), "kept.json")


def test_explain_writes_no_file_in_text_mode(examined):
    calls = [
        node.lineno
        for node in ast.walk(ast.parse(SRC.read_text(encoding="utf-8")))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "write_text"
    ]
    examined(1, "explain.py")
    assert calls == [], f"explain.py writes in text mode at lines {calls}"
