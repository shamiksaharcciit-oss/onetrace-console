"""The bash an image guard's test runs: the one `shutil.which` names, never the bare name, which on Windows finds the
system folder's bash.exe (the WSL launcher) ahead of PATH. Where that launcher, or no bash, is what there is, the test
skips: the guards run in CI on Linux."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import PureWindowsPath

import pytest


def _wsl_launcher(path: str) -> bool:
    """The launcher sits in the system folder, or among the Store's app aliases (WindowsApps)."""
    p = PureWindowsPath(path)
    system = PureWindowsPath(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
    return str(p.parent).lower() == str(system).lower() or "windowsapps" in (part.lower() for part in p.parts)


def guard_bash() -> str:
    """The bash to run a guard with, or the test skipped."""
    bash = shutil.which("bash")
    if bash is None:
        pytest.skip("the guard is a bash line, and no bash is on PATH")
    if sys.platform == "win32" and _wsl_launcher(bash):
        pytest.skip(f"the bash on PATH is the WSL launcher ({bash}), not a bash; the guards run in CI on Linux")
    return bash
