"""The pin (console 1.2): the console depends on onetrace-explain with its keyring extra, at 0.3.2 or later (0.3.4,
whose paths the console measured, at least), each pinned in both locks; its docs say it is installed with the console,
and neither the README nor the Set up Explain page gives a line to install it (console 0.7.0 to 1.1 named
`onetrace-explain[keyring]>=0.3.2` beside the console)."""

from __future__ import annotations

import re
from html import unescape
from pathlib import Path

import pytest

from tests.keychain import planted_key_searched  # noqa: F401
from tests.test_explain_panel import pair  # noqa: F401
from tests.test_explain_setup import _get, _main, local  # noqa: F401

#: Every file each test here writes is searched for the planted key afterwards (tests/keychain.py).
pytestmark = pytest.mark.usefixtures("planted_key_searched")

REPO = Path(__file__).resolve().parent.parent
OLD_LINE = 'pip install "onetrace-explain[keyring]'
SAID = "onetrace-explain, with its `keyring` extra, is installed with the console"


def test_the_console_depends_on_both_each_pinned(examined):
    import tomllib

    deps = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]["dependencies"]
    named = [d for d in deps if re.match(r"onetrace-explain\[keyring\]", d.replace(" ", ""))]
    locks = {
        n: (REPO / n).read_text(encoding="utf-8")
        for n in ("requirements.lock", "src/onetrace_console/requirements.lock")
    }
    examined(len(deps) + len(locks), "dependencies and locks")
    assert len(named) == 1, deps
    floor = re.search(r">=0\.3\.(\d+)", named[0])
    assert floor and int(floor.group(1)) >= 4, named
    for n, t in locks.items():
        for pin in ("onetrace-explain==0.3.5", "keyring==25.7.0"):
            assert re.search(rf"^{re.escape(pin)} \\$", t, re.M), (n, pin)


@pytest.mark.parametrize("name", ["README.md", "PYPI_DESCRIPTION.md"])
def test_each_readme_says_it_comes_with_the_console_and_gives_no_line(name, examined):
    text = (REPO / name).read_text(encoding="utf-8")
    examined(1, name)
    assert SAID in text
    assert OLD_LINE not in text


def test_the_setup_page_s_step_3_gives_no_install_line(local, examined):
    base, _, _, _, _ = local
    _, page = _get(f"{base}/explain/setup")
    step = re.search(r'<section class="step" id="step-3".*?</section>', _main(page), re.S).group(0)
    examined(1, "step 3")
    assert "pip install" not in unescape(step), step
