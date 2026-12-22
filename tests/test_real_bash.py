"""tests/real_bash.py: on Windows a real bash is Git for Windows' bash.exe, never the bare `bash` (the WSL stub);
elsewhere `bash` on the PATH; None, for a skip with its reason, where there is none."""

from __future__ import annotations

import importlib
import importlib.util
import shutil


def _helper():
    assert importlib.util.find_spec("tests.real_bash") is not None, "the tests have no real-bash helper"
    return importlib.import_module("tests.real_bash")


def test_on_windows_git_s_bash_is_found_and_the_bare_name_never_used(tmp_path, monkeypatch, examined):
    rb = _helper()
    git = tmp_path / "Git" / "cmd" / "git.exe"
    bash = tmp_path / "Git" / "bin" / "bash.exe"
    for f in (git, bash):
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"")
    stub = "C:\\Windows\\System32\\bash.exe"
    monkeypatch.setattr(rb.os, "name", "nt")
    monkeypatch.setattr(rb.shutil, "which", lambda name: {"git": str(git), "bash": stub}.get(name))
    for var in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)"):
        monkeypatch.delenv(var, raising=False)
    found = rb.real_bash()
    bash.unlink()
    none = rb.real_bash()
    examined(2, "Windows with Git's bash, and without it")
    assert (found, none) == (str(bash), None)


def test_elsewhere_it_is_bash_on_the_path(examined):
    """Off Windows, `bash` on the PATH. On Windows, exactly `<Git>\\usr\\bin\\bash.exe`, Git's folder found as the helper
    finds it (from git on the PATH, else Program Files), and never the WSL stub in System32."""
    import os

    rb = _helper()
    examined(1, "this machine")
    if rb.os.name != "nt":
        assert rb.real_bash() == shutil.which("bash")
        return
    git = shutil.which("git")
    roots = [os.path.dirname(os.path.dirname(git))] if git else []
    roots += [
        os.path.join(b, "Git")
        for v in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)")
        if (b := os.environ.get(v))
    ]
    want = next(
        (
            os.path.join(r, "usr", "bin", "bash.exe")
            for r in roots
            if os.path.isfile(os.path.join(r, "usr", "bin", "bash.exe"))
        ),
        None,
    )
    got = rb.real_bash()
    assert want is not None and got is not None and os.path.normcase(got) == os.path.normcase(want), (got, want)
    assert "\\system32\\" not in os.path.normcase(got)


def test_on_windows_git_s_own_shell_comes_before_its_launcher(tmp_path, monkeypatch, examined):
    """With both of Git's bash.exe there, the one chosen is `<Git>\\usr\\bin\\bash.exe`, the shell itself, not
    `<Git>\\bin\\bash.exe`, the launcher that puts Git's own folders ahead of the PATH it is given."""
    rb = _helper()
    git = tmp_path / "Git" / "cmd" / "git.exe"
    shell = tmp_path / "Git" / "usr" / "bin" / "bash.exe"
    launcher = tmp_path / "Git" / "bin" / "bash.exe"
    for f in (git, shell, launcher):
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"")
    monkeypatch.setattr(rb.os, "name", "nt")
    monkeypatch.setattr(rb.shutil, "which", lambda name: {"git": str(git)}.get(name))
    for var in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)"):
        monkeypatch.delenv(var, raising=False)
    examined(1, "Windows with both of Git's bash.exe")
    assert rb.real_bash() == str(shell)
