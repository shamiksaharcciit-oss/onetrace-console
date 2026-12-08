"""A run whose receipts use a later 0.x format (0.7) is read as onetrace's format rule for a later minor says.

The fixture (`tests/fixtures/format07`, its README says where it came from) is one public demo run recorded by onetrace
0.10.0 (0.6), the same run with only its format strings set to 0.7 and every digest, link and chain head recomputed,
and that 0.7 copy with a synthetic decision entry carrying a member this console does not know
(`approval_presented`).

1. Each 0.7 run is taken in, checked with the same verdict as its 0.6 copy, read back as stored, and exported byte for
   byte as it was delivered.
2. Its case page draws, and it compares with the 0.6 run.
3. A member the console doesn't know is kept as stored and drawn as nothing on any page: it appears only inside the
   receipt printed whole as recorded (the pages' raw layer, `<pre data-layer="3">`), which is the record itself, and
   in onetrace-verify's own reason on it, where the verifier checks it (`decisions: approval presented`, from
   onetrace-verify 0.11): that reason is the verifier's words, read from the run's check report and drawn on its case
   page exactly as it gives them, not the console's reading.
4. A later major (1.x), or another family, is still refused, naming every format this console stores; a minor below
   0.6 reads as before.
"""

from __future__ import annotations

import io
import re
import tarfile
from html import escape
from pathlib import Path

import pytest

from tests.test_format_03 import _tar, refused_problems

RUNS = Path(__file__).resolve().parent / "fixtures" / "format07" / "runs"
RAN_AT = "2026-11-30T12:00:00+00:00"
LATER = ("demo-0.7", "demo-0.7-approval")


def _bytes_of(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def _bundled(data: bytes) -> dict[str, bytes]:
    out = {}
    with tarfile.open(fileobj=io.BytesIO(data)) as t:
        for m in t.getmembers():
            if m.isfile():
                out[m.name] = t.extractfile(m).read()
    return out


@pytest.fixture
def stored(store):
    from tests.test_checks import _require_installed

    _require_installed()
    from onetrace_console.checks import run_and_record
    from onetrace_console.ingest import accept

    got = {name: accept(_tar(RUNS / name), store) for name in ("demo-0.6", *LATER)}
    #: Each run's check report, recorded as the console's intake records it: its pages are drawn from it.
    for result in got.values():
        if getattr(result, "run", None) is not None:
            run_and_record(result.run, store, ran_at=RAN_AT)
    return store, got


def test_each_0_7_run_is_taken_in_and_checked_as_its_0_6_copy_is(stored, examined):
    from onetrace_console.checks import run_and_record

    store, got = stored
    examined(len(LATER), "0.7 runs")
    for name, result in got.items():
        assert getattr(result, "run", None) is not None, (name, getattr(result, "body", result))
    base = run_and_record(got["demo-0.6"].run, store, ran_at=RAN_AT)
    for name in LATER:
        run = got[name].run
        assert run.format == "stage-receipt-chain/0.7", (name, run.format)
        back = store.get_run(run.key)
        assert back is not None and (back.run_id, back.format) == (run.run_id, run.format), name
        checked = run_and_record(run, store, ran_at=RAN_AT)
        assert checked.check_verdict == base.check_verdict, (name, checked.check_verdict, base.check_verdict)


def test_each_0_7_run_is_exported_byte_for_byte_as_delivered(stored, examined):
    from onetrace_console.ingest import bundle

    store, got = stored
    examined(len(LATER), "0.7 runs")
    for name in LATER:
        sent = _bytes_of(RUNS / name)
        back = _bundled(bundle(got[name].run, store))
        assert {k: v for k, v in back.items() if k in sent} == sent, name


def test_each_0_7_run_draws_its_case_page_and_compares_with_the_0_6_run(stored, tmp_path, examined):
    from onetrace_console.compare import compare
    from onetrace_console.pages import render_execution

    store, got = stored
    examined(len(LATER), "0.7 runs")
    base = got["demo-0.6"].run
    for name in LATER:
        run = store.get_run(got[name].run.key)
        pages = dict(render_execution(run, store, generated_at=RAN_AT).pages)
        assert "case.html" in pages and run.run_id in pages["case.html"], name
        comparison = compare(base, run, store, ran_at=RAN_AT, work_root=tmp_path / name)
        assert comparison is not None and comparison.run_b == run.key, name


def _verifier_reasons(run, store, words) -> list[str]:
    """onetrace-verify's own reasons, from the run's stored check report, that quote one of `words`: where the verifier
    checks the member (onetrace-verify 0.11 on, row `decisions: approval presented`), its reason names what it read."""
    from onetrace_console.bounded_json import load_json_bounded
    from onetrace_console.viewer.report import parse

    report = parse(load_json_bounded(store.get(run.check_report).decode("utf-8"), "the check report"))
    return [f.detail for f in report.findings if any(w in f.detail for w in words)]


def test_a_member_the_console_does_not_know_is_kept_and_drawn_nowhere(stored, examined):
    from onetrace_console.ingest import bundle
    from onetrace_console.pages import render_execution

    store, got = stored
    run = store.get_run(got["demo-0.7-approval"].run.key)
    receipt = _bundled(bundle(run, store))["receipts/01-document-in.json"]
    assert b"approval_presented" in receipt, "the member was not kept as stored"
    pages = dict(render_execution(run, store, generated_at=RAN_AT).pages)
    examined(len(pages), "pages of the run")
    raw = re.compile(r'<pre data-layer="3">.*?</pre>', re.S)
    words = ("approval_presented", "placeholder-packet-format", "stated_by_caller")
    reasons = [escape(r, quote=True) for r in _verifier_reasons(run, store, words)]
    for reason in reasons:
        assert reason in raw.sub("", pages["case.html"]), ("the verifier's reason is not drawn as it gave it", reason)
    for page_name, page in pages.items():
        drawn = raw.sub("", page)
        for reason in reasons:
            drawn = drawn.replace(reason, "")
        for word in words:
            assert word not in drawn, (page_name, word)


@pytest.mark.parametrize(
    ("part", "fmt"),
    [
        ("chain", "stage-receipt-chain/1.0"),
        ("receipt", "stage-receipt/1.0"),
        ("chain", "another-chain/0.7"),
    ],
    ids=["1.x chain", "1.x receipt", "another family"],
)
def test_a_later_major_or_another_family_is_still_refused(store, part, fmt, examined):
    from tests.test_format_03 import _unknown

    examined(1, fmt)
    data = _unknown(RUNS / "demo-0.6", part, fmt)
    assert refused_problems(data, store, fmt) == [], fmt


def test_the_formats_read_as_0_6(examined):
    from onetrace_console import ingest

    examined(6, "formats")
    assert ingest.known_format("stage-receipt-chain/0.7") == "stage-receipt-chain/0.6"
    assert ingest.known_format("stage-receipt/0.12") == "stage-receipt/0.6"
    assert ingest.known_format("stage-receipt-chain/0.6") == "stage-receipt-chain/0.6"
    assert ingest.known_format("stage-receipt-chain/0.4") == "stage-receipt-chain/0.4"
    assert ingest.known_format("stage-receipt-chain/1.0") is None
    assert ingest.known_format("stage-receipt-chain/0.7-preview") is None


def test_sabotage_a_store_that_reads_no_later_minor_is_named(store, monkeypatch, examined):
    from onetrace_console import ingest
    from onetrace_console.ingest import Rejection, accept

    monkeypatch.setattr(ingest, "LATER_FROM", 8)
    examined(1, "0.7 delivery, sabotaged store")
    got = accept(_tar(RUNS / "demo-0.7"), store)
    assert isinstance(got, Rejection) and got.status == 422, got
    assert "stage-receipt-chain/0.7" in " ".join(got.rows) + got.body
