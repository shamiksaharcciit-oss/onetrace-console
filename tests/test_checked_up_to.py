"""`CHECKED_UP_TO`, the newest format this console's verifier checks, can't drift from the verifier installed.

onetrace-verify exposes only the major it implements (`IMPLEMENTED_CHAIN_MAJOR`, `IMPLEMENTED_RECEIPT_MAJOR`), not the
newest minor it checks, so the console keeps the constant and a table beside it (`VERIFIER_CHECKS`: the verifier's
major.minor to the newest format it checks). The installed verifier must be in the table, and the table must give
`CHECKED_UP_TO`: a verifier upgraded without the table, or the constant changed alone, fails here.
"""

from __future__ import annotations

import importlib.metadata

import pytest


def _held(table: dict, constant: tuple, installed: str) -> None:
    major_minor = ".".join(installed.split(".")[:2])
    assert major_minor in table, f"onetrace-verify {installed} isn't in VERIFIER_CHECKS: say what it checks"
    assert table[major_minor] == constant, (
        f"onetrace-verify {installed} checks up to {table[major_minor]}, but CHECKED_UP_TO is {constant}"
    )


def test_the_installed_verifier_checks_exactly_up_to_checked_up_to():
    from onetrace_console.viewer.record import CHECKED_UP_TO, VERIFIER_CHECKS

    _held(VERIFIER_CHECKS, CHECKED_UP_TO, importlib.metadata.version("onetrace-verify"))


def test_sabotage_the_constant_changed_alone_fails():
    from onetrace_console.viewer.record import VERIFIER_CHECKS

    with pytest.raises(AssertionError, match="but CHECKED_UP_TO is"):
        _held(VERIFIER_CHECKS, (0, 9), importlib.metadata.version("onetrace-verify"))


def test_sabotage_the_verifier_upgraded_without_the_table_fails():
    from onetrace_console.viewer.record import CHECKED_UP_TO, VERIFIER_CHECKS

    with pytest.raises(AssertionError, match="isn't in VERIFIER_CHECKS"):
        _held(VERIFIER_CHECKS, CHECKED_UP_TO, "0.13.0")


def test_sabotage_the_table_s_version_changed_alone_fails():
    from onetrace_console.viewer.record import CHECKED_UP_TO

    with pytest.raises(AssertionError, match="isn't in VERIFIER_CHECKS"):
        _held({"0.13": (0, 8)}, CHECKED_UP_TO, importlib.metadata.version("onetrace-verify"))
