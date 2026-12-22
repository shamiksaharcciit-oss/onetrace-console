"""Cache the two pinned wheels locally, hash-verified, so pin-related tests never touch
the network.

WHY THIS EXISTS
---------------
`tests/test_pins.py::test_a_wrong_hash_fails_the_install` runs a real `pip install
--require-hashes` against a mutated lock file, to prove pip itself refuses a wrong hash
rather than trusting a hand-written assertion about what pip would do. Run against the
REAL `requirements.lock`'s requirement lines (`onetrace==0.1.2`, `onetrace-verify==0.1.2`,
resolved from PyPI, no direct URL), pip must reach PyPI to resolve and download them before
it ever gets to comparing hashes -- so a network hiccup times the test out, twice,
for reasons outside anything this repository controls.

The fix is not to weaken the check; it is to remove the network from the CALL the test
makes, the same way `fetch_sdk_fixtures.py` already does for `test_compare.py`'s exam
fixtures: fetch once, verify the bytes against the reference this console already pins,
and have the test run `pip install --no-index --find-links <this cache>`, which makes an
outbound connection structurally impossible for that one call, not merely absent this time.

Usage:
    python tools/fetch_wheel_cache.py [--check]

    --check   report whether the cache is present and correct; fetch nothing.

TWO SOURCES
-----------
The two wheels come from PyPI (`SOURCE = "pypi"`), 0.2.0 as released. The
0.2.0 branch took a development build from a committed wheelhouse folder (`SOURCE = "wheelhouse"`)
until the release; that source is kept for such a build. Either way each file is checked against
its pinned hash by `_verified` before anything is cached, and a mismatch refuses.
"""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CACHE = REPO / ".wheel-cache"

#: The same two references `requirements.lock` pins by hash -- typed here once, not
#: derived from anything downloaded, so a mismatch is caught rather than assumed away.
#: onetrace 0.12.0 and onetrace-verify 0.12.0, each checked against these hashes: their wheels, as PyPI serves them.
#: The "wheelhouse" source stays for a branch that pins a build on no index; nothing uses it now.
SOURCE = "pypi"
WHEELHOUSE = REPO / "wheelhouse" / "devbuild"
WHEELS = {
    "onetrace==0.12.0": (
        "onetrace-0.12.0-py3-none-any.whl",
        "9a5ee04933667585a75a4168905592853ad3771d512b8ee61dba97e2989996ce",
    ),
    "onetrace-verify==0.12.0": (
        "onetrace_verify-0.12.0-py3-none-any.whl",
        "a8d3f9b7a3a9fcf98f7a9d1a83065e3dba5bed09f205ba86a9bc47335885835e",
    ),
}


#: A command the tests run (since 1.2 also the console's own dependency, in the lock): the published
#: onetrace-explain, whose wheel the explanation panel's tests install, with what it asks for, into a folder of
#: their own (tests/conftest.py, `explain_command`). 0.3.5, the one a reader installs beside the console. Typed
#: here once, like WHEELS.
TEST_COMMANDS = {
    "onetrace-explain==0.3.5": (
        "onetrace_explain-0.3.5-py3-none-any.whl",
        "979ab818e08a881e0de043c596591a20bbbe6ed8ccecfed762fe1c291cce66ba",
    ),
}


#: What a reader installs beside the console in one environment, never a dependency of it and never in
#: the lock: the published onetrace-explain 0.3.5 (which reads the key from the keychain, and accepts onetrace
#: 0.12), and onetrace-auto 0.12.0, whose wheels `tests/test_one_environment.py` installs with the console's,
#: offline, and asks `pip check` about. Typed here once, like WHEELS.
ONE_ENVIRONMENT = {
    "onetrace-explain==0.3.5": (
        "onetrace_explain-0.3.5-py3-none-any.whl",
        "979ab818e08a881e0de043c596591a20bbbe6ed8ccecfed762fe1c291cce66ba",
    ),
    "onetrace-auto==0.12.0": (
        "onetrace_auto-0.12.0-py3-none-any.whl",
        "5cbe5ff1edfde7e178adf6f24c09f6d03f3fd81f48fae04480d0c6a788b8d3cb",
    ),
}


#: An onetrace-explain that takes no onetrace 0.12 (it asks for `onetrace>=0.6.1,<0.12`): the published 0.3.4,
#: which `tests/test_one_environment.py` installs beside the console to show pip refusing it. Never installed
#: beside the console otherwise. Typed here once, from PyPI's JSON.
EARLIER_EXPLAIN = {
    "onetrace-explain==0.3.4": (
        "onetrace_explain-0.3.4-py3-none-any.whl",
        "5861fa7951a43291aeab4a1e0ee1189f3e337b10743b17c5a1fc62ae6c081b5e",
    ),
}


#: The keychain's library, for the tests of the console's Set up Explain form (console 0.7.0): `keyring`
#: and what it needs on Python 3.12 and later, on Linux and on Windows, from PyPI, typed here once from PyPI's JSON.
#: Since 1.2 the console's own dependency, with onetrace-explain, and in the lock; cached so a test can install the
#: console as `pip install onetrace-console` does, with no network. The keychain tests install these into a folder of
#: their own (tests/keychain.py), as the explanation panel's do the command.
KEYCHAIN = {
    "keyring==25.7.0": (
        "keyring-25.7.0-py3-none-any.whl",
        "be4a0b195f149690c166e850609a477c532ddbfbaed96a404d4e43f8d5e2689f",
    ),
    "jaraco.classes==3.4.0": (
        "jaraco.classes-3.4.0-py3-none-any.whl",
        "f662826b6bed8cace05e7ff873ce0f9283b5c924470fe664fff1c2f00f581790",
    ),
    "jaraco.functools==4.6.0": (
        "jaraco_functools-4.6.0-py3-none-any.whl",
        "99e3dc0060c5cbe8fcd1cdb36258e2a65ca40f1566b2033b12abb1bb44dd3c30",
    ),
    "jaraco.context==6.1.2": (
        "jaraco_context-6.1.2-py3-none-any.whl",
        "bf8150b79a2d5d91ae48629d8b427a8f7ba0e1097dd6202a9059f29a36379535",
    ),
    "more-itertools==11.2.1": (
        "more_itertools-11.2.1-py3-none-any.whl",
        "35a7377edd1dd6608dcb2cdf534ded55ea32d49448875ad042cd3f879fb1ded0",
    ),
    "secretstorage==3.5.0": (
        "secretstorage-3.5.0-py3-none-any.whl",
        "0ce65888c0725fcb2c5bc0fdb8e5438eece02c523557ea40ce0703c266248137",
    ),
    "jeepney==0.9.0": (
        "jeepney-0.9.0-py3-none-any.whl",
        "97e5714520c16fc0a45695e5365a2e11b81ea79bba796e26f9f1d178cb182683",
    ),
    "pywin32-ctypes==0.2.3": (
        "pywin32_ctypes-0.2.3-py3-none-any.whl",
        "8a1513379d709975552d202d942d9837758905c8d01eb82b8bcc30918929e7b8",
    ),
}


#: The verifier's crypto extra, as requirements.lock pins it: {"name==version": {sha256, ...}}, every
#: hash the lock allows (one per platform's file). Cached for this platform, so a test can install
#: the console as `pip install onetrace-console` does, extra included, with no network.
CRYPTO = ("asn1crypto", "cffi", "cryptography", "pycparser", "rfc3161-client")
#: The console's own dependency for sign-in through Microsoft Entra ID, cached the same way, from the lock.
SIGN_IN = ("pyjwt",)
#: Neighbours by input's in-process embedder and what it asks for, the console's own dependencies since 1.2, cached
#: the same way: each name requirements-neighbours.lock pins, at the version and hashes requirements.lock gives it.
NEIGHBOURS = tuple(
    sorted(
        {
            line.split("==")[0].lower()
            for line in (REPO / "requirements-neighbours.lock").read_text(encoding="utf-8").splitlines()
            if "==" in line and not line.startswith(("#", " "))
        }
    )
)


def pinned() -> dict[str, tuple[str, str]]:
    """{requirement: (file name, sha256)} of every wheel the tool fetches by name: what it fetches, what it copies
    into the cache, what it counts and what --check requires are this one list."""
    return {**WHEELS, **TEST_COMMANDS, **ONE_ENVIRONMENT, **EARLIER_EXPLAIN, **KEYCHAIN}


def crypto_pins() -> dict[str, set[str]]:
    import re

    lock = (REPO / "requirements.lock").read_text(encoding="utf-8")
    pins = {}
    for m in re.finditer(
        r"^([A-Za-z0-9_.-]+==[^\s;]+)[^\n]*\\\n((?:\s+--hash=sha256:[0-9a-f]{64}[^\n]*\n?)+)", lock, re.M
    ):
        if m.group(1).split("==")[0].lower() in (*CRYPTO, *SIGN_IN, *NEIGHBOURS):
            pins[m.group(1)] = set(re.findall(r"sha256:([0-9a-f]{64})", m.group(2)))
    return pins


def _crypto_ready() -> list[str]:
    """What is missing from the cache for the crypto extra: one wheel per pin, of an allowed hash."""
    have = {hashlib.sha256(p.read_bytes()).hexdigest() for p in CACHE.glob("*.whl")} if CACHE.is_dir() else set()
    return [pin for pin, hashes in crypto_pins().items() if not hashes & have]


def check() -> bool:
    missing = [name for name, _ in pinned().values() if not (CACHE / name).is_file()]
    missing += [f"{pin} (any of its pinned wheels)" for pin in _crypto_ready()]
    if missing:
        print(f"NOT READY: missing under {CACHE}: {missing}")
        return False
    for name, sha in pinned().values():
        got = hashlib.sha256((CACHE / name).read_bytes()).hexdigest()
        if got != sha:
            print(f"NOT READY: {name} does not match its pinned hash (expected {sha}, got {got})")
            return False
    print(f"ready: {CACHE}")
    return True


def _verified(wheel: Path, sha: str, source: str) -> None:
    """Refuse, from either source, a wheel whose bytes are not the pinned ones."""
    if not wheel.is_file():
        raise SystemExit(f"{source} did not provide {wheel.name}")
    got = hashlib.sha256(wheel.read_bytes()).hexdigest()
    if got != sha:
        raise SystemExit(
            f"REFUSING: {wheel.name} from {source} does not match the pinned reference.\n"
            f"  expected {sha}\n  got      {got}\n"
            f"This is the lapse condition: what {source} holds is not what this "
            f"console already pins, and nothing is cached from it."
        )


def fetch() -> None:
    with tempfile.TemporaryDirectory(prefix="onetrace-wheel-cache-") as tmp:
        tmp_path = Path(tmp)
        for requirement, (filename, sha) in pinned().items():
            if SOURCE == "wheelhouse" and requirement in WHEELS:
                if (WHEELHOUSE / filename).is_file():
                    shutil.copyfile(WHEELHOUSE / filename, tmp_path / filename)
                _verified(
                    tmp_path / filename,
                    sha,
                    "the wheelhouse ("
                    + (WHEELHOUSE.relative_to(REPO).as_posix() if WHEELHOUSE.is_relative_to(REPO) else str(WHEELHOUSE))
                    + ")",
                )
                continue
            proc = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pip",
                    "download",
                    "--no-deps",
                    "--only-binary",
                    ":all:",
                    "--no-cache-dir",
                    "--dest",
                    str(tmp_path),
                    requirement,
                ],
                capture_output=True,
                text=True,
            )
            if proc.returncode != 0:
                raise SystemExit(f"pip download failed for {requirement}:\n{proc.stdout}\n{proc.stderr}")
            _verified(tmp_path / filename, sha, "PyPI")
        #: The crypto extra: pip picks this platform's file and refuses any not in the lock.
        crypto = tmp_path / "crypto"
        crypto.mkdir()
        req = tmp_path / "crypto.txt"
        req.write_text(
            "".join(
                f"{pin} " + " ".join(f"--hash=sha256:{h}" for h in sorted(hashes)) + "\n"
                for pin, hashes in crypto_pins().items()
            ),
            encoding="utf-8",
        )
        proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "pip",
                "download",
                "--no-deps",
                "--only-binary",
                ":all:",
                "--no-cache-dir",
                "--require-hashes",
                "--dest",
                str(crypto),
                "-r",
                str(req),
            ],
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            raise SystemExit(f"pip download failed for the crypto extra:\n{proc.stdout}\n{proc.stderr}")
        shutil.rmtree(CACHE, ignore_errors=True)
        CACHE.mkdir(parents=True)
        for filename, _ in pinned().values():
            shutil.copy(tmp_path / filename, CACHE / filename)
        for wheel in crypto.glob("*.whl"):
            shutil.copy(wheel, CACHE / wheel.name)
    print(
        f"{'fetched' if SOURCE == 'pypi' else 'read'} and verified {len(pinned())} wheel(s) from {SOURCE} into {CACHE}"
    )


def main(argv: list[str]) -> int:
    if "--check" in argv:
        return 0 if check() else 1
    if check():
        print("already present and matching the expected shape; nothing to do")
        return 0
    fetch()
    return 0 if check() else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
