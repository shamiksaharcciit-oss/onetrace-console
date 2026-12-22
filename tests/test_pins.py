"""The pinning checks: the SDK is pinned by hash from PyPI, not a git commit on
PYTHONPATH. The viewer is part of this package (src/onetrace_console/viewer/, with its PROVENANCE.md),
so nothing else is installed for it.

Before that, this file held: three commits named once, cross-checked across two requirements
files and the record of its pins; nothing vendored or copied. All three distributions are pinned by hash now
instead, and there is one requirements file instead of two -- the online/offline split existed
because the two source repositories were private and needed credentials; PyPI and a committed
wheelhouse need neither, so the split has nothing left to do.
"""

from __future__ import annotations

import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
LOCK = REPO / "requirements.lock"
#: The repository's own record of its pins, which the public export leaves out.
PINS_DOC = REPO / "PINS.md"

#: The three hashes, each checked against PyPI and named once here. If a pin is
#: moved, this fails and names what disagreed -- the point of writing them out at all.
#: The SDK's two: onetrace 0.12.0 and onetrace-verify 0.12.0, each wheel's sha256 as PyPI serves it.
ONETRACE_WHL_SHA256 = "9a5ee04933667585a75a4168905592853ad3771d512b8ee61dba97e2989996ce"
ONETRACE_VERIFY_WHL_SHA256 = "a8d3f9b7a3a9fcf98f7a9d1a83065e3dba5bed09f205ba86a9bc47335885835e"
#: The pinned SDK's version, as its distribution and `onetrace.__version__` report it; and the
#: verifier's, the same (the two are released in series: 0.12.x with 0.12.x).
PINNED_SDK_VERSION = "0.12.0"
PINNED_VERIFY_VERSION = "0.12.0"
ONETRACE_LOCK_KEY = "onetrace==0.12.0"
ONETRACE_VERIFY_LOCK_KEY = "onetrace-verify==0.12.0"

_REQ = re.compile(r"^(?P<req>\S+)(?:\s*;[^\\\n]*)?\s*\\?\s*$\n\s*--hash=sha256:(?P<sha>[0-9a-f]{64})", re.M)  # fmt: skip


def lock_entries(lock=None) -> dict[str, str]:
    """{requirement (as written) -> pinned sha256}, parsed rather than assumed; of requirements.lock, or `lock`."""
    text = (lock or LOCK).read_text(encoding="utf-8")
    return {m.group("req"): m.group("sha") for m in _REQ.finditer(text)}


#: The verifier's crypto extra, exactly the versions the SDK pins at 0.2.0;
#: tests/test_signed_run.py holds each one's hashes.
CRYPTO_PINS = {"asn1crypto==1.5.1", "cffi==2.1.1", "cryptography==50.0.1", "pycparser==3.0", "rfc3161-client==1.0.9"}
#: The ID token's signature and claims, for sign-in through Microsoft Entra ID: PyJWT 2.15.1 from PyPI,
#: its wheel's sha256 and its sdist's, written here from PyPI's JSON. It reuses the pinned cryptography.
PYJWT_LOCK_KEY = "pyjwt==2.15.1"
PYJWT_WHL_SHA256 = "42d59d631f7768a1028a64c7ff581a9bf7519804daf91fc5b6c56e30eec5e193"
PYJWT_SDIST_SHA256 = "4f259e80cdfb6b3fc18a7de51fd1ef9ec79652f25019bae68975ca2468a34df8"


def test_the_lock_file_pins_exactly_these_things_by_hash(examined):
    entries = lock_entries()
    examined(len(entries), "hash-pinned requirements")
    assert (
        set(entries)
        == {
            ONETRACE_LOCK_KEY,
            ONETRACE_VERIFY_LOCK_KEY,
            PYJWT_LOCK_KEY,
        }
        | CRYPTO_AND_EXPLAIN_PINS
    ), (
        f"the lock file pins {sorted(entries)}; the SDK's two distributions, the crypto extra's five, PyJWT, "
        f"onetrace-explain with its keyring extra, and neighbours by input's are expected"
    )


def test_pyjwt_is_pinned_by_its_wheel_and_sdist_and_asks_for_nothing_unpinned(examined):
    """Its wheel's and its sdist's hashes, as PyPI lists them; the package names `pyjwt[crypto]`,
    whose one requirement on Python 3.11 and later, cryptography, the lock already pins."""
    import tomllib

    text = LOCK.read_text(encoding="utf-8")
    block = re.search(r"^pyjwt==2\.15\.1 \\\n((?:\s+--hash=sha256:[0-9a-f]{64}[^\n]*\n?)+)", text, re.M)
    examined(3, "the lock's PyJWT hashes, the dependency, cryptography pinned")
    assert block is not None, "requirements.lock has no pyjwt==2.15.1 block"
    assert set(re.findall(r"sha256:([0-9a-f]{64})", block.group(1))) == {PYJWT_WHL_SHA256, PYJWT_SDIST_SHA256}
    deps = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]["dependencies"]
    assert "pyjwt[crypto]==2.15.1" in deps, deps
    assert "cryptography==50.0.1" in CRYPTO_PINS


def test_onetrace_is_pinned_to_the_wheel_this_channel_verified(examined):
    entries = lock_entries()
    examined(1, "pin checked")
    assert entries.get(ONETRACE_LOCK_KEY) == ONETRACE_WHL_SHA256, entries


def test_onetrace_verify_is_pinned_to_the_wheel_this_channel_verified(examined):
    entries = lock_entries()
    examined(1, "pin checked")
    assert entries.get(ONETRACE_VERIFY_LOCK_KEY) == ONETRACE_VERIFY_WHL_SHA256, entries


def test_the_console_takes_any_0_12_release_and_the_lock_holds_the_one_tested(examined):
    """pyproject.toml takes onetrace and onetrace-verify `>=0.12,<0.13`; the lock holds 0.12.0 of each."""
    deps = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]["dependencies"]
    examined(2, "the SDK's two ranges")
    sdk = [d for d in deps if d.startswith(("onetrace>", "onetrace-verify"))]  # onetrace-explain: tests below
    assert sdk == ["onetrace>=0.12,<0.13", "onetrace-verify[crypto]>=0.12,<0.13"], deps
    assert {ONETRACE_LOCK_KEY, ONETRACE_VERIFY_LOCK_KEY} <= set(lock_entries())


def test_the_sdk_s_doctor_reads_the_pinned_pair_as_compatible(tmp_path, examined):
    """`onetrace doctor`, in an empty folder, on what this console installs: its compatibility
    line names the two pinned versions and says they are compatible, by the SDK's own table."""
    p = subprocess.run(
        [sys.executable, "-m", "onetrace", "doctor"], cwd=tmp_path, capture_output=True, text=True, timeout=120
    )
    examined(1, "doctor's compatibility line")
    line = (
        f"[ok]  onetrace and onetrace-verify: onetrace {PINNED_SDK_VERSION}, "
        f"onetrace-verify {PINNED_VERIFY_VERSION}: compatible"
    )
    assert line in [l.strip() for l in p.stdout.splitlines()], p.stdout
    assert p.returncode == 0, p.stdout + p.stderr


def test_a_wrong_hash_fails_the_install(examined):
    """Step 1's sabotage, verbatim: a wrong hash in the pin fails the install.

    Runs a real `pip install --require-hashes` into a throwaway venv-less target
    (`--target`, no venv needed) with one hash character flipped, and asserts pip refuses.
    Slow relative to the rest of this file (a real subprocess), which is what "runs the
    actual install" means here rather than parsing the lock file's text.

    RUN WITH THE NETWORK OFF. The real `requirements.lock` names
    `onetrace==0.1.2` and `onetrace-verify==0.1.2` as bare PyPI requirements (not a direct
    URL), so pip must resolve and download them before it ever gets to comparing hashes --
    a real earlier run of exactly this test timed out twice on a slow network, for reasons
    outside anything this repository controls. `tools/fetch_wheel_cache.py` caches both wheels
    once, hash-verified against the same reference this file already names; `--no-index
    --find-links <cache>` below makes an outbound connection structurally impossible for
    THIS call, not merely absent this time around.
    """
    import tempfile

    from tools.fetch_wheel_cache import CACHE as WHEEL_CACHE
    from tools.fetch_wheel_cache import check as wheel_cache_ready

    if not wheel_cache_ready():
        pytest.fail(
            f"the local wheel cache is not there or does not match: {WHEEL_CACHE}\n"
            f"    python tools/fetch_wheel_cache.py\n"
            f"This refuses rather than skips, and rather than falling back to the network."
        )

    examined(1, "wrong-hash install attempts")
    text = LOCK.read_text(encoding="utf-8")
    #: One character changed, whatever the hash begins with (0.2.0's onetrace wheel begins with "0").
    bad_sha = ("1" if ONETRACE_WHL_SHA256[0] == "0" else "0") + ONETRACE_WHL_SHA256[1:]
    assert bad_sha != ONETRACE_WHL_SHA256
    bad_text = text.replace(ONETRACE_WHL_SHA256, bad_sha)
    assert bad_sha in bad_text and ONETRACE_WHL_SHA256 not in bad_text.replace(bad_sha, "")

    with tempfile.TemporaryDirectory(prefix="onetrace-console-badpin-") as tmp:
        tmp_path = Path(tmp)
        bad_lock = tmp_path / "requirements.bad.lock"
        bad_lock.write_text(bad_text, encoding="utf-8")
        proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "pip",
                "install",
                "--require-hashes",
                "--no-index",
                "--find-links",
                str(WHEEL_CACHE),
                "--target",
                str(tmp_path / "target"),
                "-r",
                str(bad_lock),
            ],
            cwd=REPO,
            capture_output=True,
            text=True,
            timeout=30,
        )
    assert proc.returncode != 0, f"a wrong hash was accepted by pip; exit {proc.returncode}\n{proc.stdout}"
    combined = proc.stdout + proc.stderr
    assert "do not match the hashes" in combined.lower(), combined


@pytest.mark.skipif(
    not PINS_DOC.is_file(),
    reason="the repository's own record of its pins is left out of the public tree",
)
def test_the_pins_document_names_both_hashes(examined):
    doc = PINS_DOC.read_text(encoding="utf-8")
    shas = (ONETRACE_WHL_SHA256, ONETRACE_VERIFY_WHL_SHA256)
    examined(len(shas), "hashes checked against the record of its pins")
    for sha in shas:
        assert sha in doc, f"the record of its pins does not name {sha}"


@pytest.mark.skipif(
    not PINS_DOC.is_file(),
    reason="the repository's own record of its pins is left out of the public tree",
)
def test_the_pins_document_names_the_0_12_0_release_s_four_files_and_keeps_the_earlier_releases(examined):
    """The current section names 0.12.0's four files and says nothing of an index they are not on;
    the development wheels' section is gone; the sections before still name 0.11.0's, 0.10.0's, 0.9.1's, 0.9.0's, 0.8.0's,
    0.7.1's, 0.6.1's, 0.6.0's, 0.5.0's, 0.4.0's and 0.3.0's four."""
    from tests.test_pin_012 import (
        RELEASE_0_3_0,
        RELEASE_0_4_0,
        RELEASE_0_5_0,
        RELEASE_0_6_0,
        RELEASE_0_6_1,
        RELEASE_0_7_1,
        RELEASE_0_8_0,
        RELEASE_0_9_0,
        RELEASE_0_9_1,
        RELEASE_0_10_0,
        RELEASE_0_11_0,
        RELEASE_0_12_0,
    )

    doc = PINS_DOC.read_text(encoding="utf-8")
    now, before = doc.split("\n## Before", 1)
    earlier = {
        **RELEASE_0_11_0,
        **RELEASE_0_10_0,
        **RELEASE_0_9_1,
        **RELEASE_0_9_0,
        **RELEASE_0_8_0,
        **RELEASE_0_7_1,
        **RELEASE_0_6_1,
        **RELEASE_0_6_0,
        **RELEASE_0_5_0,
        **RELEASE_0_4_0,
        **RELEASE_0_3_0,
    }
    examined(len(RELEASE_0_12_0) + len(earlier), "files checked against the record of its pins")
    for name, sha in RELEASE_0_12_0.items():
        assert sha in now, f"the record of its pins' current section does not name {name}"
    assert "on no index" not in now and "--find-links" not in now and "development wheel" not in now
    for name, sha in earlier.items():
        assert sha in before, f"the record of its pins no longer names {name}"


def test_no_pythonpath_clone_apparatus_remains(examined):
    """ "Remove the PYTHONPATH clones and the pins to source trees." Checked, not
    promised: none of the files that used to make that mechanism work exist any more."""
    gone = ["requirements.local", "tools/make_pins.py", ".pins"]
    examined(len(gone), "removed paths checked for absence")
    present = [f for f in gone if (REPO / f).exists()]
    assert not present, f"still present, and should not be: {present}"


def test_a_stored_comparison_keyed_on_a_commit_is_never_returned_as_a_hit():
    """ "Stored reports keyed on commit:<sha> keys are recomputed, not relabelled."

    Nothing in this repository's own history is migrated by hand -- store/ is gitignored, so
    there is no committed data to migrate -- but the CODE PATH that makes an old key a miss
    rather than a silent hit is asserted here rather than trusted from the
    original test alone.
    """

    from onetrace_console.compare import comparison_key
    from tests.test_checks import _require_installed

    _require_installed()

    # A key computed as if the build digest were still commit-shaped must not equal today's
    # real key, which is what "recomputed, not relabelled" means at the code level: the
    # lookup in compare() compares held.sdk_build_digest to the CURRENT build's digest, and
    # a commit-shaped one will never match a wheel-shaped one.
    from onetrace_console.compare import sdk_build_digest, sdk_distribution_version

    old_style_key = comparison_key(
        "a" * 64, "b" * 64, sdk_distribution_version(), "commit:0000000000000000000000000000000000000000"
    )
    real_key = comparison_key("a" * 64, "b" * 64, sdk_distribution_version(), sdk_build_digest())
    assert old_style_key != real_key, (
        "a comparison keyed under a commit-shaped build digest collided with the real, "
        "wheel-shaped key -- it should be impossible for these to match"
    )


# ------------------------------------------------------- nothing is vendored or copied

#: Files that may mention these names without being a copy of them.
ALLOWED_TO_NAME_THEM = {
    "requirements.lock",
    PINS_DOC.name,
    "README.md",
    "DESIGN" + "_GAPS.md",
    "pyproject.toml",
    ".gitignore",
}


def tracked_files() -> list[str]:
    r = subprocess.run(["git", "ls-files", "-z"], cwd=REPO, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return [f for f in r.stdout.split("\0") if f]


def test_no_source_from_canary_or_onetrace_is_committed_here(examined):
    """ "Don't vendor it" and "don't copy it", as a check rather than a promise.

    The SDK's source is never copied here: a `.py` file with these names committed anywhere is
    a copy. The viewer is not in this list: it moved into this package (src/onetrace_console/viewer/,
    its PROVENANCE.md naming where it came from), and is this package's own source now.
    """
    files = tracked_files()
    examined(len(files), "tracked files scanned")
    assert files, "git ls-files reported nothing; this test would pass vacuously"
    copied = [
        f
        for f in files
        if Path(f).name in {"verify.py", "canonicalize.py", "verify_roots.py", "sdk_verify.py", "verifier_call.py"}
        or (
            Path(f).parts[:1] in (("viewer",), ("onetrace",), ("src", "onetrace"))
            and not f.startswith("tests/fixtures/")
        )
    ]
    assert not copied, f"source from a pinned repository is committed here: {copied}"


@pytest.mark.parametrize("package", ["onetrace", "viewer", "canary"])
def test_a_pinned_package_never_resolves_to_a_file_tracked_here(package):
    """It must come from an install, never from a committed copy.

    The property that matters is whether git TRACKS the file the package resolves to -- a
    copy would be committed, an install under `site-packages` is not -- so that is what is
    asked, rather than guessed from a path's shape.
    """
    import importlib.util

    try:
        spec = importlib.util.find_spec(package)
    except (ImportError, ValueError):
        return  # not importable at all: exactly right
    if spec is None or not spec.origin:
        return
    origin = Path(spec.origin).resolve()
    assert not _tracked_here(origin), (
        f"{package} resolves to {origin}, which is TRACKED in this repository. Depend on it, don't copy it."
    )


def _tracked_here(path: Path) -> bool:
    try:
        rel = path.relative_to(REPO)
    except ValueError:
        return False
    r = subprocess.run(["git", "ls-files", "--error-unmatch", rel.as_posix()], cwd=REPO, capture_output=True, text=True)
    return r.returncode == 0


#: Where each README says which SDK and verifier it installs.
_INSTALLS = re.compile(r"installs from PyPI alone: `onetrace` (\S+) and `onetrace-verify` (\S+),")


def readme_pin_problems(name: str, text: str) -> list[str]:
    """The versions a README says the console installs, against the exact pins in requirements.lock, each inside the
    range pyproject.toml takes."""
    from packaging.requirements import Requirement

    deps = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]["dependencies"]
    ranges = {r.name: r.specifier for r in map(Requirement, deps) if r.name in ("onetrace", "onetrace-verify")}
    pinned = {n: v for n, v in (k.split("==") for k in lock_entries()) if n in ("onetrace", "onetrace-verify")}
    out = [
        f"pyproject.toml takes {n}{ranges.get(n)}, which leaves out the {v} requirements.lock pins"
        for n, v in pinned.items()
        if n not in ranges or v not in ranges[n]
    ]
    said = _INSTALLS.findall(text)
    if said != [(pinned["onetrace"], pinned["onetrace-verify"])]:
        out.append(f"{name} says it installs {said}, requirements.lock pins {pinned}")
    return out


@pytest.mark.parametrize("name", ["README.md", "PYPI_DESCRIPTION.md"])
def test_each_readme_names_the_versions_the_console_pins(name, examined):
    examined(1, name)
    assert readme_pin_problems(name, (REPO / name).read_text(encoding="utf-8")) == []


def test_sabotage_a_readme_naming_another_sdk_version_is_named(examined):
    text = (REPO / "README.md").read_text(encoding="utf-8")
    stale = text.replace(f"`onetrace` {PINNED_SDK_VERSION} and", "`onetrace` 0.2.0 and", 1)
    examined(1, "planted README")
    assert stale != text and readme_pin_problems("README.md", stale) != []


#: cffi 2.1.1's wheels for each Python the console runs on (requires-python >=3.12, through 3.14), on Linux x86_64 and
#: on Windows amd64, each file's sha256 as PyPI's JSON serves it: pip installs the lock by hash on each.
CFFI_WHEELS = {
    "cffi-2.1.1-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl": (
        "c1453022f490d2459a11819d83ad1d586e9ff65a12ac3e705ffebd46d3685dcf"
    ),
    "cffi-2.1.1-cp312-cp312-win_amd64.whl": "f53e442b08449d42821fa4a4fba000095af9f62742a500f978a9f557ec44339a",
    "cffi-2.1.1-cp313-cp313-manylinux2014_x86_64.manylinux_2_17_x86_64.whl": (
        "a931079504ecc49efed7744c476a5c343a92fabf66dec2db95edb1b2fdc770e2"
    ),
    "cffi-2.1.1-cp313-cp313-win_amd64.whl": "1aa5645c30469b09530c4ebca77ebf8f17618293c58f8549cb1a543a50236e7d",
    "cffi-2.1.1-cp314-cp314-manylinux2014_x86_64.manylinux_2_17_x86_64.whl": (
        "b0431303acaea1089ad4b3e9ce4e6518193def1118d4073ca848635ee4ea2e96"
    ),
    "cffi-2.1.1-cp314-cp314-win_amd64.whl": "3222ba5d678f80a030e6afbcc33dc1ae5cb45facabb61cee2c7016b8432fde48",
}


@pytest.mark.parametrize(
    "lock", [LOCK, REPO / "src" / "onetrace_console" / "requirements.lock"], ids=["repo", "package"]
)
def test_cffi_is_pinned_for_each_python_on_linux_and_windows(lock, examined):
    text = lock.read_text(encoding="utf-8")
    block = text[text.index("cffi==2.1.1") :].split("\n", 1)[1]
    block = block[: re.search(r"^\S", block, re.M).start()]
    pinned = re.findall(r"--hash=sha256:([0-9a-f]{64})", block)
    examined(len(CFFI_WHEELS), "cffi wheels, by Python and platform")
    assert sorted(pinned) == sorted(CFFI_WHEELS.values()), sorted(set(CFFI_WHEELS.values()) - set(pinned))


#: onetrace-explain 0.3.4 with its keyring extra (1.2), installed with the console: keyring and what it asks for on
#: Python 3.12 and later, pywin32-ctypes on Windows only, SecretStorage and jeepney on Linux only. (Here at the file's
#: end, so the lines `tools/role_noun_exceptions.tsv` names above keep their numbers.)
EXPLAIN_PINS = {
    "onetrace-explain==0.3.5",
    "keyring==25.7.0",
    "jaraco.classes==3.4.0",
    "jaraco.functools==4.6.0",
    "jaraco.context==6.1.2",
    "more-itertools==11.2.1",
    "pywin32-ctypes==0.2.3",
    "secretstorage==3.5.0",
    "jeepney==0.9.0",
}
#: Neighbours by input's embedder and what it asks for, the console's own since 1.2: exactly what
#: requirements-neighbours.lock pins, each at the hash it gives, so the two locks never part.
NEIGHBOURS_LOCK = LOCK.parent / "requirements-neighbours.lock"
#: Every pin beside the SDK's and PyJWT (the name kept from before neighbours by input joined them).
CRYPTO_AND_EXPLAIN_PINS = CRYPTO_PINS | EXPLAIN_PINS | set(lock_entries(NEIGHBOURS_LOCK))


def test_the_lock_holds_neighbours_by_input_s_pins_as_its_own_lock_gives_them(examined):
    entries = lock_entries()
    theirs = lock_entries(NEIGHBOURS_LOCK)
    examined(len(theirs), "neighbours by input's pins")
    assert {k: entries[k] for k in theirs} == theirs
