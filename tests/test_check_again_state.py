"""Check again, and a run's "Records agree" state wherever it is read.

- The checks section's "Now:" says the run's state as its chip does (`records.state`): a partly checked run reads
  "Partly checked" there, never "Records agree".
- After a check, the Runs page's chip and its `agree:` filter read the run's state from its record, not from an index
  row written before (`index_source.held`).
- A run with no reading of its own check kept reads its receipts' and manifest's format labels before it can read
  "Records agree": one labelled newer than the check reads is partly checked.
- Two presses of Check again at once each keep the check they replaced: the earlier-checks list is read and written
  under the run's lock.

The partly checked run is the public 0.7 fixture with receipts labelled 0.9 (`tests/test_format_08_notice.py`).
"""

from __future__ import annotations

import dataclasses
import threading

from tests.test_format_08_notice import FIXTURE, _stored, _with_08_members


def _partly(tmp_path, store):
    return _stored(store, _with_08_members(tmp_path / "run08"))


def test_now_says_the_chip_s_state_for_a_partly_checked_run(tmp_path, store, examined):
    from onetrace_console import check_again, records

    run = _partly(tmp_path, store)
    assert records.state(run, store) == records.PARTLY_CHECKED
    section = check_again.section(run, store, public=False)
    examined(1, "the checks section of a partly checked run")
    assert f"Now: {records.CHIP_WORD[records.PARTLY_CHECKED]}, by " in section
    assert "Now: Records agree" not in section


def test_now_says_records_agree_for_a_run_whose_records_agree(store, examined):
    from onetrace_console import check_again, records

    run = _stored(store, FIXTURE)
    examined(1, "the checks section of the 0.7 run")
    assert records.state(run, store) == records.YES
    assert f"Now: {records.CHIP_WORD[records.YES]}, by " in check_again.section(run, store, public=False)


def test_a_row_from_the_index_reads_records_agree_from_the_run_s_record(tmp_path, store, examined):
    from onetrace_console import index_source, records, run_index

    run = _partly(tmp_path, store)
    #: An index row written while the run read "Records agree": before a check that found it partly checked.
    doc = {"runs": [{"key": run.key, run_index.LIST: {"records-agree": records.YES}}], "comparisons": []}
    shown = index_source.held(doc, store, None)
    examined(1, "an index row written before the run's check")
    assert [e[run_index.LIST]["records-agree"] for e in shown["runs"]] == [records.PARTLY_CHECKED]


#: A run with no reading of its own check kept: the viewer refused its record, or it was stored before one was kept.
def _no_reading(run):
    return dataclasses.replace(run, agree="", agree_why="")


def test_with_no_reading_kept_a_receipt_labelled_newer_reads_partly_checked(tmp_path, store, examined):
    from onetrace_console import records

    run = _no_reading(_partly(tmp_path, store))
    examined(1, "the 0.9 run, its reading taken away")
    assert records.state(run, store) == records.PARTLY_CHECKED


def test_with_no_reading_kept_a_manifest_labelled_newer_reads_partly_checked(tmp_path, store, examined):
    import json
    import shutil

    from onetrace_console import records
    from tests.test_format_08_notice import _canonical

    folder = tmp_path / "manifest08"
    shutil.copytree(FIXTURE, folder)
    manifest = json.loads((folder / "MANIFEST.json").read_bytes())
    manifest["format"] = "stage-receipt-chain/0.9"
    (folder / "MANIFEST.json").write_bytes(_canonical(manifest))
    run = _no_reading(_stored(store, folder))
    examined(1, "the run with a 0.9 manifest, its reading taken away")
    assert records.state(run, store) == records.PARTLY_CHECKED


def test_with_no_reading_kept_a_0_7_run_reads_records_agree_as_before(store, examined):
    from onetrace_console import records

    run = _no_reading(_stored(store, FIXTURE))
    examined(1, "the 0.7 run, its reading taken away")
    assert records.state(run, store) == records.YES


def test_two_presses_at_once_each_keep_the_check_they_replaced(store, monkeypatch, examined):
    from onetrace_console import check_again, checks

    run = _stored(store, FIXTURE)
    monkeypatch.setattr(checks, "run_and_record", lambda run, store, **k: run)
    #: Each press waits here, once it has read the list, for the other to read it too (at most two seconds): a list
    #: read and written outside the run's lock is read twice before either press writes it.
    both = threading.Barrier(2, timeout=2)
    write = check_again._write

    def waiting_write(path, doc):
        try:
            both.wait()
        except threading.BrokenBarrierError:
            pass
        write(path, doc)

    monkeypatch.setattr(check_again, "_write", waiting_write)
    presses = [
        threading.Thread(target=check_again.check_again, args=(run, store, {}), kwargs={"when": when})
        for when in ("2026-12-15T10:00:00Z", "2026-12-15T10:00:01Z")
    ]
    for p in presses:
        p.start()
    for p in presses:
        p.join(30)
    examined(2, "two presses of Check again at once")
    assert sorted(c["replaced"] for c in check_again.earlier(store, run.key)) == [
        "2026-12-15T10:00:00Z",
        "2026-12-15T10:00:01Z",
    ]
