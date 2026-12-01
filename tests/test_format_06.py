"""Format 0.6 (`stage-receipt-chain/0.6`, `stage-receipt/0.6`), what onetrace 0.10 writes.

1. The intake names 0.6 among the formats it stores, beside 0.3 to 0.5. A 0.6 run's verdict must come from a verifier
   that checks 0.6: onetrace-verify 0.9.1 reads a 0.6 run and says PASS without checking its new members. So while the
   verifier beside the console is older than 0.10, a 0.6 run is refused (422), saying which verifier it needs and which
   is here, and nothing is stored.
2. A later major (1.0) is still refused, naming every format this console stores, 0.6 among them. A later 0.x minor is
   read as 0.6 (tests/test_format_07_later_minor.py).
3. With a verifier of 0.10 or later, the intake's format check lets a 0.6 run through.
4. Storing real 0.6 runs, and their completeness check and expectations, waits for the onetrace 0.10 pin: its 0.6 runs
   are those tests' fixtures. Each says so as its reason.
"""

from __future__ import annotations

import pytest

from tests.test_format_03 import _unknown, refused_problems, runs  # noqa: F401  (`runs` is a fixture)

WAITS = "waits for the onetrace 0.10 pin: the 0.6 runs it stores come from that release"


def _rows(got) -> list[str]:
    return [r for r in getattr(got, "rows", ()) or ()]


@pytest.mark.parametrize(
    ("part", "fmt"), [("chain", "stage-receipt-chain/0.6"), ("receipt", "stage-receipt/0.6")], ids=["chain", "receipt"]
)
def test_a_0_6_run_is_refused_while_the_verifier_is_older_than_0_10(runs, store, part, fmt, examined):  # noqa: F811
    from onetrace_console import ingest
    from onetrace_console.ingest import Rejection, accept

    have = ingest.verifier_version() if hasattr(ingest, "verifier_version") else "0.9.1"
    if have and tuple(int(x) for x in have.split(".")[:2]) >= (0, 10):
        pytest.skip(f"the verifier here is onetrace-verify {have}, which checks 0.6")
    examined(1, f"0.6 {part}")
    before = list(store.runs())
    got = accept(_unknown(runs["plain"], part, fmt), store)
    assert isinstance(got, Rejection) and got.status == 422, got
    said = " ".join(_rows(got)) + got.body
    assert "onetrace-verify 0.10 or later" in said and fmt in said, said[:600]
    assert list(store.runs()) == before


def test_a_later_major_is_refused_naming_every_format_stored_0_6_among_them(runs, store, examined):  # noqa: F811
    from onetrace_console.ingest import accept

    examined(2, "1.0 deliveries")
    for part, fmt, stored in (
        ("chain", "stage-receipt-chain/1.0", "stage-receipt-chain/0.6"),
        ("receipt", "stage-receipt/1.0", "stage-receipt/0.6"),
    ):
        data = _unknown(runs["plain"], part, fmt)
        assert refused_problems(data, store, fmt) == [], fmt
        got = accept(data, store)
        assert stored in " ".join(_rows(got)) + got.body, (fmt, got.body[:400])


def test_with_a_verifier_of_0_10_the_format_check_lets_a_0_6_run_through(runs, store, monkeypatch, examined):  # noqa: F811
    from onetrace_console import ingest
    from onetrace_console.ingest import accept

    monkeypatch.setattr(ingest, "verifier_version", lambda: "0.10.0", raising=False)
    examined(1, "0.6 manifest, verifier 0.10")
    got = accept(_unknown(runs["plain"], "chain", "stage-receipt-chain/0.6"), store)
    about_format = [r for r in _rows(got) if "stage-receipt-chain/0.6" in r]
    assert about_format == [], about_format


@pytest.mark.skip(reason=WAITS)
def test_a_0_6_run_from_onetrace_0_10_is_stored_and_checked_by_its_verifier():
    raise AssertionError("not reached")


@pytest.mark.skip(reason=WAITS)
def test_a_0_6_run_s_completeness_is_checked_and_its_expectations_read():
    raise AssertionError("not reached")
