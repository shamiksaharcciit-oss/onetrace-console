"""A run with a receipt labelled format 0.8 never reads "Records agree" while its check knows only 0.7.

onetrace 0.12 labels a receipt `stage-receipt/0.8` where it holds a member new in 0.8; the manifest stays 0.7. The
pinned onetrace-verify 0.11 passes such a run without checking what those members say. So where the check held and any
receipt's own label is above 0.7, the run is "Partly checked", with one sentence saying why, on its page, in every list and
count; and a step whose receipt is labelled 0.8 says that sentence where it would say "Checked — it holds."

The run is the public 0.7 fixture (`tests/fixtures/format07/runs/demo-0.7`) with format 0.8's members added as the build
lane's note and amendment 1 give them, on the four receipts that carry one, each digest, link and chain head recomputed
(`_with_08_members`). What the members say is false on purpose: the check 0.11 makes cannot see it.

1. That run reads "Partly checked" with the sentence, on its page, in the lists and counts; never "Records agree".
2. The same run stored by an earlier derivation reads so once re-derived at start, with no new check.
3. That run with one output file changed still reads "Contradicts its record".
4. The 0.7 run it was made from reads as before.
5. A step whose receipt is labelled 0.8 says the sentence, not "Checked — it holds."; a 0.7 step says it as before.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import re
import shutil
from html import unescape
from pathlib import Path

import pytest

from tests.test_format_03 import _tar

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "format07" / "runs" / "demo-0.7"
SENTENCE = "Partly checked: written by a newer onetrace; format stage-receipt/0.8 parts not checked by this console."
#: What a step whose receipt is labelled 0.8 says where its own check held.
STEP = "Checked, except its format stage-receipt/0.8 parts, which this console doesn't check."
HOLDS = "Checked — it holds."
ZERO = "sha256:" + "0" * 64
#: Format 0.8's members, as the note and amendment 1 give them, by the stage whose receipt carries them.
MEMBERS = {
    "document in": {"agent_run": {"step": "another step", "agent": "planner", "parent": {"executor": "no such step"}}},
    "cleaned": {
        "state_access": [
            {"of": "state_writes", "at": "9", "store": "none", "key_digest": ZERO, "written_by": "role:nobody"}
        ],
        "graph_changes": [
            {
                "at": "9",
                "store": "none",
                "key_digest": ZERO,
                "graph_form": "graph-merkle/1",
                "pre_digest": ZERO,
                "post_digest": ZERO,
            }
        ],
    },
    "split": {"permit_verification": {"status": "refused", "repeat": "false"}},
    "onetrace.close": {
        "rules": [
            {
                "name": "check first",
                "kind": "sequence",
                "over": ["checked", "split"],
                "pattern": "checked before split",
                "mode": "record",
            }
        ],
        "rules_checked": [{"name": "check first", "outcome": "fail", "at": "split", "detail": "split ran first"}],
    },
}


def _canonical(d) -> bytes:
    return json.dumps(d, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def _with_08_members(out: Path) -> Path:
    """The 0.7 fixture copied to `out`, its four receipts given 0.8's members and labelled 0.8, every digest that
    named a changed receipt replaced, the manifest left at 0.7."""
    shutil.copytree(FIXTURE, out)
    manifest = json.loads((out / "MANIFEST.json").read_bytes())
    new: dict[str, str] = {}
    size: dict[str, int] = {}

    def sub(x):
        if isinstance(x, dict):
            return {k: sub(v) for k, v in x.items()}
        if isinstance(x, list):
            return [sub(v) for v in x]
        return new.get(x, x) if isinstance(x, str) else x

    for c in manifest["chain"]:
        path = out / c["file"]
        receipt = sub(json.loads(path.read_bytes()))
        for i in receipt["inputs"]:
            if i["digest"] in size:
                i["bytes"] = str(size[i["digest"]])
        if c["stage"] in MEMBERS:
            receipt.update(MEMBERS[c["stage"]])
            receipt["format"] = "stage-receipt/0.8"
        data = _canonical(receipt)
        path.write_bytes(data)
        digest = "sha256:" + hashlib.sha256(data).hexdigest()
        new[c["digest"]] = digest
        size[digest] = len(data)
    (out / "MANIFEST.json").write_bytes(_canonical(sub(manifest)))
    return out


def _stored(store, folder: Path):
    from tests.test_checks import _require_installed

    _require_installed()
    from onetrace_console.checks import run_and_record
    from onetrace_console.ingest import accept

    got = accept(_tar(folder), store)
    assert hasattr(got, "run"), got
    return run_and_record(got.run, store)


def _words(page: str) -> str:
    """A page's text as a reader sees it: the label a sentence quotes from the record is marked up, the words aren't."""
    return re.sub(r"<[^>]+>", "", page)


def _pages(run, store) -> str:
    from onetrace_console.pages import render_execution

    return unescape("\n".join(render_execution(run, store, generated_at="2026-12-10T00:00:00+00:00").pages.values()))


@pytest.fixture
def run08(tmp_path, store):
    return _stored(store, _with_08_members(tmp_path / "run08"))


def test_the_0_8_run_reads_not_checked_with_its_sentence_everywhere(run08, store, examined):
    from onetrace_console import records

    examined(1, "the 0.8 run")
    assert records.state(run08, store) == records.PARTLY_CHECKED
    assert records.runs_in([run08], store, records.YES) == ()
    assert records.runs_in([run08], store, records.PARTLY_CHECKED) == (run08,)
    assert SENTENCE in records.said(run08, store) or SENTENCE in _words(_pages(run08, store))
    pages = _pages(run08, store)
    assert SENTENCE in _words(pages)
    assert "Records agree" not in [line.strip() for line in pages.splitlines()]


def test_the_same_run_stored_by_an_earlier_derivation_reads_so_once_re_derived(run08, store, examined):
    from onetrace_console import records
    from onetrace_console.checks import DERIVED, rederive

    #: As an earlier console stored it: "Records agree", under the derivation before this one.
    older = dataclasses.replace(run08, derived="derivation-15", agree=records.YES, agree_why="")
    store.put_run(older)
    assert records.state(older, store) == records.YES
    report = older.check_report
    again = rederive(older, store)
    examined(1, "the 0.8 run re-derived")
    assert DERIVED != "derivation-15"
    assert records.state(again, store) == records.PARTLY_CHECKED
    assert again.check_report == report, "the check was run again"


def test_the_0_8_run_with_a_changed_file_still_contradicts_its_record(tmp_path, store, examined):
    from onetrace_console import records

    folder = _with_08_members(tmp_path / "changed08")
    kept = sorted(p for p in (folder / "artifacts").rglob("*") if p.is_file())[0]
    kept.write_bytes(kept.read_bytes() + b"changed\n")
    run = _stored(store, folder)
    examined(1, "the 0.8 run with a changed file")
    assert records.state(run, store) == records.NO


def test_the_0_7_run_reads_as_before(store, examined):
    from onetrace_console import records

    run = _stored(store, FIXTURE)
    examined(1, "the 0.7 run")
    assert records.state(run, store) == records.YES
    assert SENTENCE not in _words(_pages(run, store))


def test_a_0_8_step_says_the_sentence_and_a_0_7_step_says_it_holds(run08, store, examined):
    """The steps' cards, on the run's case page: of the 0.7 run's four steps each says it holds; in the 0.8 run only
    the one whose receipt stays 0.7 ("checked") does, and the three labelled 0.8 say the sentence instead."""
    from onetrace_console.pages import render_execution

    def case(run):
        return unescape(render_execution(run, store, generated_at="2026-12-10T00:00:00+00:00").pages["case.html"])

    page07, page08 = case(_stored(store, FIXTURE)), case(run08)
    examined(2, "case pages")
    holds07, holds08 = page07.count(HOLDS), page08.count(HOLDS)
    assert holds07 and holds07 % 4 == 0, holds07
    per_step = holds07 // 4
    assert holds08 == per_step, (holds08, per_step)
    assert _words(page08).count(STEP) >= 3 * per_step, _words(page08).count(STEP)
    assert STEP not in _words(page07)


def test_a_destination_for_runs_whose_records_agree_takes_the_0_7_run_and_not_the_0_8_run(run08, store, examined):
    """Forwarding set to "only runs whose records agree" sends a run only where its check reads "records agree": the
    0.8 run reads "not checked", so it is no longer sent; the 0.7 run it was made from still is."""
    from onetrace_console.forwarding import CHECK_WORDS, Destination, check_words
    from onetrace_console.pages import run_answers

    dest = Destination(id="d", name="d", endpoint="https://example.invalid", runs="agree")
    run07 = _stored(store, FIXTURE)
    words08, words07 = (check_words({"list": run_answers(r, store)}) for r in (run08, run07))
    examined(2, "runs offered to a destination")
    assert words08 == CHECK_WORDS["partly-checked"] and not dest.takes(words08)
    assert words07 == CHECK_WORDS["yes"] and dest.takes(words07)
