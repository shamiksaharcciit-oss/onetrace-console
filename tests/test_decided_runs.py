"""Runs that already carry a decision, read as their check says, and moved between consoles whole.

Console 1.1 had two faults with decided runs:

1. A run decided with onetrace's own `onetrace decide` and then sent read "Couldn't check": onetrace-verify 0.11 writes
   lines about decisions after its summary line, and the report's reader allowed none there, so it found no summary.
   onetrace-verify itself passed the run.
2. A run decided at a console, downloaded (`record.tar`) and sent to another console was refused: the download carried
   the decision files without listing them in its `SHA256SUMS`, and a delivery's unlisted file is refused.

Each test failed on console 1.1's code. A decision made with `onetrace decide` after its run was sent is a separate
question (a delivery whose bytes differ from a held run's is refused, by design): it is not settled here.
"""

from __future__ import annotations

import io
import shutil
import subprocess
import tarfile
from pathlib import Path

import pytest

from tests.test_decide import _get, _post, _run, served  # noqa: F401 - `served`, a fixture requested by name
from tests.test_format_03 import _tar

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "format07" / "runs" / "demo-0.7"


def _onetrace() -> str:
    from tests.console_scripts import required_script

    return str(required_script("onetrace"))


def _decided_by_onetrace(tmp_path: Path) -> Path:
    """The 0.7 fixture run, decided "accepted" with onetrace's own command and a key made for tests."""
    folder = tmp_path / "decided"
    shutil.copytree(FIXTURE, folder)
    key = tmp_path / "keys" / "decider.pem"
    key.parent.mkdir()
    subprocess.run([_onetrace(), "keygen", "--out", str(key), "--test-only"], check=True, capture_output=True)
    subprocess.run(
        [
            _onetrace(),
            "decide",
            "--verdict",
            "accepted",
            "--key",
            str(key),
            "--decided-by",
            "role:tester",
            "--reason",
            "read and accepted",
            str(folder),
        ],
        check=True,
        capture_output=True,
    )
    assert (folder / "decisions" / "1.json").is_file()
    return folder


def _checked(store, data: bytes):
    from tests.test_checks import _require_installed

    _require_installed()
    from onetrace_console.checks import run_and_record
    from onetrace_console.ingest import accept

    got = accept(data, store)
    assert hasattr(got, "run"), got
    return run_and_record(got.run, store)


def test_a_run_decided_with_onetrace_and_then_sent_reads_as_its_check_says(tmp_path, examined):
    from onetrace_console import records
    from onetrace_console.store import Store

    #: Each in a console of its own: the two copies are one run, under one key.
    first, second = Store(tmp_path / "plain"), Store(tmp_path / "with-decision")
    plain = _checked(first, _tar(FIXTURE))
    decided = _checked(second, _tar(_decided_by_onetrace(tmp_path)))
    examined(2, "the run, plain and decided")
    assert records.state(plain, first) == records.YES
    assert records.state(decided, second) == records.YES


def test_a_run_decided_at_one_console_and_downloaded_is_taken_by_another(served, tmp_path, examined):  # noqa: F811
    from onetrace_console import decisions, records
    from onetrace_console.store import Store

    base, store, _ = served
    run = _run(store, "pzz-67")
    assert _post(f"{base}/decide", {"run": run.key, "choice": "close-out"})[0] == 200
    status, body = _get(f"{base}/runs/{run.key}/record.tar")
    assert status == 200, body[:300]
    with tarfile.open(fileobj=io.BytesIO(body)) as tar:
        names = tar.getnames()
    assert "decisions/1.json" in names
    other = Store(tmp_path / "other")
    taken = _checked(other, body)
    examined(1, "the downloaded decided run, sent to another console")
    assert records.state(taken, other) == records.state(run, store)
    assert [d.n for d in decisions.records(other, taken)] == [1]


@pytest.mark.skip(reason="held runs never gain files: a decision is made in the console or before sending")
def test_a_decision_made_with_onetrace_after_its_run_was_sent_reaches_the_console(tmp_path, store):
    """Send, then decide with `onetrace decide`, then send again: 1.1 refuses the second delivery (409, held with
    other bytes). Whether the console should take a delivery that only adds decisions is not settled."""


def test_a_run_decided_with_onetrace_after_it_was_sent_is_not_taken_again(tmp_path, examined):
    """The 1.2 notes' third clause: a run decided with `onetrace decide` after it was sent, and sent again, is not taken
    again, as a held run never changes. The second delivery is refused (its bytes differ from the held run's), and the
    held run keeps its files: no decision is added, and it reads as before.

    A regression guard, not a fail-first: it passes over 1.1.0's code too, as 1.1.0 already refused that delivery.
    Its evidence is a mutation: with intake's refusal of a held run's other bytes taken out, it fails."""
    from onetrace_console import decisions, records
    from onetrace_console.ingest import accept
    from onetrace_console.store import Store

    store = Store(tmp_path / "store")
    held = _checked(store, _tar(FIXTURE))
    before = (records.state(held, store), store.get_run(held.key).listing)
    again = accept(_tar(_decided_by_onetrace(tmp_path)), store)
    examined(1, "a run decided after it was sent, sent again")
    assert not hasattr(again, "run"), "a held run is never taken again with other bytes"
    assert (records.state(held, store), store.get_run(held.key).listing) == before
    assert decisions.records(store, store.get_run(held.key)) == []
