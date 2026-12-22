"""A record a newer onetrace wrote reads "Partly checked", naming what this console's verifier doesn't check; never
"Records agree", and never beside "Contradicts its record".

The pinned onetrace-verify checks up to the format it reads (0.11: 0.7; 0.12: 0.8). A receipt or the manifest labelled
newer (a later minor, or any major above 0) may hold members it passes without reading. Where the check held for the rest, rung 1 reads "Partly checked" with
"Partly checked: written by a newer onetrace; format <labels> parts not checked by this console.", each newer label
once. A changed file still reads "Contradicts its record", alone.

The runs are the public 0.7 fixture, and it with receipts labelled 0.9 (`tests/test_format_08_notice.py`), or its
manifest labelled 0.9: newer than either verifier reads.
"""

from __future__ import annotations

import json
import re
import shutil

from tests.test_format_03 import _tar
from tests.test_format_08_notice import FIXTURE, NEWER, _canonical, _pages, _stored, _with_08_members

PARTLY = "Partly checked: written by a newer onetrace; format {labels} parts not checked by this console."


def _text(run, store) -> str:
    """The run's pages as words: tags dropped, as a reader sees them."""
    return re.sub(r"<[^>]+>", "", _pages(run, store))


def test_receipts_labelled_0_8_read_partly_checked_naming_the_label_once(tmp_path, store, examined):
    from onetrace_console import records

    run = _stored(store, _with_08_members(tmp_path / "run08"))
    examined(1, "the 0.9 run")
    assert records.state(run, store) == "partly-checked"
    assert records.runs_in([run], store, records.YES) == ()
    pages = _text(run, store)
    assert PARTLY.format(labels=NEWER) in pages
    assert "Records agree" not in [line.strip() for line in pages.splitlines()]


def test_a_manifest_labelled_0_8_reads_partly_checked_naming_the_manifest_s_label(tmp_path, store, examined):
    from onetrace_console import records

    folder = tmp_path / "manifest08"
    shutil.copytree(FIXTURE, folder)
    manifest = json.loads((folder / "MANIFEST.json").read_bytes())
    manifest["format"] = "stage-receipt-chain/0.9"
    (folder / "MANIFEST.json").write_bytes(_canonical(manifest))
    run = _stored(store, folder)
    examined(1, "the run with a 0.9 manifest")
    assert records.state(run, store) == "partly-checked"
    assert PARTLY.format(labels="stage-receipt-chain/0.9") in _text(run, store)


def test_a_receipt_labelled_1_0_read_by_the_viewer_is_partly_checked_never_records_agree(tmp_path, store, examined):
    """Intake refuses a later major; a record reached any other way still never reads as intact."""
    from onetrace_console.checks import agree_state
    from onetrace_console.ingest import accept

    run = _stored(store, FIXTURE)
    envelope = json.loads(store.get(run.check_report).decode("utf-8"))
    folder = tmp_path / "major1"
    shutil.copytree(FIXTURE, folder)
    manifest = json.loads((folder / "MANIFEST.json").read_bytes())
    first = folder / manifest["chain"][0]["file"]
    receipt = json.loads(first.read_bytes())
    receipt["format"] = "stage-receipt/1.0"
    first.write_bytes(_canonical(receipt))
    examined(1, "a record with a receipt labelled 1.0")
    assert agree_state(folder, envelope) == {"agree": "partly-checked", "agree_why": "newer-format"}
    assert not hasattr(accept(_tar(folder), store), "run"), "intake refuses a later major"


def test_a_newer_run_with_a_changed_file_reads_only_contradicts_its_record(tmp_path, store, examined):
    from onetrace_console import records

    folder = _with_08_members(tmp_path / "changed08")
    kept = sorted(p for p in (folder / "artifacts").rglob("*") if p.is_file())[0]
    kept.write_bytes(kept.read_bytes() + b"changed\n")
    run = _stored(store, folder)
    examined(1, "the 0.9 run with a changed file")
    assert records.state(run, store) == records.NO
    pages = _text(run, store)
    assert "Partly checked" not in pages, "the run reads only Contradicts its record"


def test_a_0_7_run_reads_records_agree_as_before(store, examined):
    from onetrace_console import records

    run = _stored(store, FIXTURE)
    examined(1, "the 0.7 run")
    assert records.state(run, store) == records.YES
    assert "Partly checked" not in _text(run, store)


def test_none_of_it_is_needed_to_say_why_a_count_is_not_checked(tmp_path, store, examined):
    """The reason a count gave for the 0.9 run ("parts newer than its check reads") is gone with the state: the state
    says it."""
    from onetrace_console import records

    run = _stored(store, _with_08_members(tmp_path / "run08b"))
    examined(1, "the 0.9 run")
    assert records.why(run, store) == ""
    assert not hasattr(records, "NEWER_PARTS")
