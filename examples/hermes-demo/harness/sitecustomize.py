"""The Hermes recording's machine description: the demo's own, fixed where Python reports it.

Hermes writes the host's kernel version into its system prompt (`platform.release()`). The recording puts this folder
on PYTHONPATH, so Python imports this file at start and the version reads `demo`. Hermes' own code is unchanged.
"""

import platform

platform.release = lambda: "demo"
