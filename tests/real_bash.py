"""A real bash for the tests that run a shell script, never the bare `bash` name on Windows.

On a GitHub Windows runner the bare `bash` is the WSL stub (C:\\Windows\\System32\\bash.exe), which runs nothing where
no distribution is installed. Git for Windows ships a real bash.exe beside git: it is the one used there, and of its
two, `<Git>\\usr\\bin\\bash.exe` first: the shell itself, which keeps the PATH it is given. `<Git>\\bin\\bash.exe` is Git's
launcher, which puts Git's own folders ahead of that PATH (so a test's stand-in on the PATH is never found); it is the
second choice. Elsewhere, `bash` on the PATH, as before. None where there is no real bash: a test then skips with
`NO_BASH`.
"""

from __future__ import annotations

import os
import shutil

NO_BASH = "no real bash here: on Windows that is Git for Windows' bash.exe (the bare `bash` is the WSL stub)"


def real_bash() -> str | None:
    if os.name != "nt":
        return shutil.which("bash")
    candidates: list[str] = []
    git = shutil.which("git")
    if git:
        #: git.exe in <Git>\cmd\ (or <Git>\bin\): bash.exe is in <Git>\bin\ and <Git>\usr\bin\.
        root = os.path.dirname(os.path.dirname(git))
        candidates += [os.path.join(root, "usr", "bin", "bash.exe"), os.path.join(root, "bin", "bash.exe")]
    for var in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)"):
        if base := os.environ.get(var):
            candidates += [
                os.path.join(base, "Git", "usr", "bin", "bash.exe"),
                os.path.join(base, "Git", "bin", "bash.exe"),
            ]
    return next((c for c in candidates if os.path.isfile(c)), None)
