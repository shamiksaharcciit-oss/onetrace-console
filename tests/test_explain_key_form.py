"""The Set up Explain key form, with onetrace-explain and keyring installed with the console (its dependencies), not
beside it: the form needs no install step; a key saved there goes to the keychain and back, and is nowhere else (no
answer, log or file holds it, nor any page or address); and on a console reached at any address other than 127.0.0.1 or
localhost there is no key form, only a line saying keys are its operator's to set, and a press that would keep one is
refused.

The keychain is a folder of the test's own (`tests/keychain_stub`), used through the keyring this environment has, as
the console's dependencies install it; no model is called and nothing is sent.
"""

from __future__ import annotations

import dataclasses
import re
import tomllib
from html import unescape
from pathlib import Path

import pytest

from tests.keychain import BACKEND, KEY, STUB, _forget_keyring, files_holding
from tests.test_explain_panel import pair  # noqa: F401  (a fixture)
from tests.test_explain_setup import _get, _main, local  # noqa: F401  (local: a fixture)
from tests.test_explain_setup_form import _post

REPO = Path(__file__).resolve().parents[1]
STORED = "A key is stored for this provider."
SERVICE, USER = "onetrace-explain", "openai:http://127.0.0.1:8080/v1"


@pytest.fixture
def own_keychain(tmp_path, monkeypatch):
    """keyring as this environment has it (never a folder of the test's own), its keychain a folder of the test's."""
    folder = tmp_path / "keychain"
    folder.mkdir()
    _forget_keyring()
    monkeypatch.syspath_prepend(str(STUB))
    monkeypatch.setenv("ONETRACE_TEST_KEYCHAIN", str(folder))
    monkeypatch.setenv("PYTHON_KEYRING_BACKEND", BACKEND)
    import keyring
    import stub_keychain

    keyring.set_keyring(stub_keychain.FolderKeychain())
    yield folder
    monkeypatch.undo()
    _forget_keyring()


def _save(base, **fields):
    return _post(f"{base}/explain/setup", {"action": "save", "provider": "openai", "name": "m",
                                            "base_url": "http://127.0.0.1:8080/v1", "key": "", **fields})  # fmt: skip


# ------------------------------------------------------------------ installed with the console


def test_onetrace_explain_and_keyring_are_the_console_s_dependencies_each_pinned(examined):
    project = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    deps = project["dependencies"]
    named = [d for d in deps if d.replace(" ", "").startswith("onetrace-explain[keyring]")]
    lock = (REPO / "requirements.lock").read_text(encoding="utf-8")
    pinned = dict(re.findall(r"^([A-Za-z0-9_.-]+)==(\S+?)\s", lock, re.M))
    examined(len(deps), "dependencies")
    assert named, deps
    assert "explain" not in project.get("optional-dependencies", {}), project.get("optional-dependencies")
    for name in ("onetrace-explain", "keyring", "jaraco.classes", "jaraco.functools", "jaraco.context",
                 "more-itertools", "pywin32-ctypes", "secretstorage", "jeepney"):  # fmt: skip
        assert name in {k.lower() for k in pinned}, name
    assert (REPO / "src/onetrace_console/requirements.lock").read_text(encoding="utf-8") == lock


# ------------------------------------------------------------------ the key: there and back, and nowhere else


def test_the_key_goes_to_the_keychain_and_back_with_no_install_step(local, own_keychain, examined):
    import keyring

    base, _, _, _, _ = local
    _, before = _get(f"{base}/explain/setup")
    status, _ = _save(base, key=KEY)
    examined(3, "page, save, remove")
    assert '<input type="password" name="key"' in _main(before), "no key form"
    assert "pip install" not in unescape(_main(before)), "the page asks for an install step"
    assert status == 200 and keyring.get_password(SERVICE, USER) == KEY
    _, page = _get(f"{base}/explain/setup")
    assert STORED in unescape(page) and "pip install" not in unescape(_main(page))
    _, asked = _post(f"{base}/explain/setup", {"action": "remove"})
    token = re.search(r'name="confirm" value="([0-9a-f]+)"', asked).group(1)
    status, _ = _post(f"{base}/explain/setup", {"action": "remove-confirmed", "confirm": token})
    assert status == 200 and keyring.get_password(SERVICE, USER) is None


def test_after_saving_no_answer_log_file_or_address_holds_the_key(local, own_keychain, tmp_path, capfd, examined):
    base, root, store, comparison, config = local
    answers = [_save(base, key=KEY)[1], _get(f"{base}/explain/setup")[1], _get(f"{base}/diff/{comparison.key}.html")[1]]
    out, err = capfd.readouterr()
    found = files_holding(tmp_path, KEY, but=own_keychain)
    examined(len(list(tmp_path.rglob("*"))), "files under the test's folder")
    assert '<input type="password" name="key"' not in _main(answers[1]) or STORED in unescape(answers[1])
    assert "pip install" not in unescape(_main(answers[1])), "the page asks for an install step"
    assert not any(KEY in a for a in answers)
    assert KEY not in out and KEY not in err
    assert found == [], found
    assert KEY not in config.read_text(encoding="utf-8")
    assert not any(KEY in str(p) for p in tmp_path.rglob("*"))


# ------------------------------------------------------------------ not this machine


@pytest.mark.parametrize("host", ["0.0.0.0", "172.22.0.7", "::"])
def test_on_a_console_reached_elsewhere_there_is_no_key_form_and_no_key_is_kept(
    local, own_keychain, monkeypatch, host, examined
):
    import keyring

    from onetrace_console import explain_setup as S
    from onetrace_console.serve import Handler

    base, _, _, _, config = local
    monkeypatch.setattr(Handler, "config", dataclasses.replace(Handler.config, host=host))
    _, page = _get(f"{base}/explain/setup")
    main = _main(page)
    status, said = _save(base, key=KEY)
    replaced, _ = _post(f"{base}/explain/setup", {"action": "replace", "key": KEY})
    asked, _ = _post(f"{base}/explain/setup", {"action": "remove"})
    examined(4, "page and presses")
    assert 'type="password"' not in main and 'data-setup-form="key"' not in main, main
    assert S.KEYS_BY_OPERATOR in unescape(main)
    assert (status, replaced, asked) == (403, 403, 403)
    assert keyring.get_password(SERVICE, USER) is None
    assert KEY not in said


@pytest.mark.parametrize(("host", "here"), [("127.0.0.1", True), ("localhost", True), ("::1", True),
                                            ("127.0.0.5", True), ("0.0.0.0", False), ("10.0.0.4", False),
                                            ("::", False), ("console.example", False)])  # fmt: skip
def test_only_this_machine_s_addresses_take_keys(host, here, examined):
    from onetrace_console import explain_setup as S

    examined(1, "address")
    assert S.local_listener(host) is here
