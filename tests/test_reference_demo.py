"""The reference demo pipeline (examples/reference-demo): release 1's screenshots come from it.

    The reference demo pipeline. A small sample agent run built with onetrace, with
    no onedoor in it. It has two runs, a day apart, where the model stage writes a different
    value from the same inputs.

Checked here: the committed runs are exactly what the script produces; both verify; the model
stage reads the same inputs in both and writes a different value, and that is where the two
first differ; they are a day apart and say in the record that the demo set their clock; and
no authorization records are anywhere in them.

Verified and compared with onetrace's own commands -- the same ones this console runs (see
`checks.py` and `compare.py`) -- and, now that format 0.2 is accepted, loaded
through the console's own path: ingest, check, compare, the run pages, the Overview and the
Diff page.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from html import unescape
from pathlib import Path

import pytest

from tests.conftest import whole_folds

REPO = Path(__file__).resolve().parent.parent
DEMO = REPO / "examples" / "reference-demo"
RUNS = DEMO / "runs"
DAYS = {1: "2026-09-28T10:00:00Z", 2: "2026-09-29T10:00:00Z"}


def _files(run: Path) -> list[str]:
    """Every file of a run, less the recorder's own lock file, which is not part of it."""
    return sorted(p.relative_to(run).as_posix() for p in run.rglob("*") if p.is_file() and p.name != ".lock")


def _receipts(run: Path) -> list[dict]:
    manifest = json.loads((run / "MANIFEST.json").read_bytes().decode("utf-8"))
    return [json.loads((run / e["file"]).read_bytes().decode("utf-8")) for e in manifest["chain"]]


def _stage(run: Path, name: str) -> dict:
    return next(r for r in _receipts(run) if r["stage"]["name"] == name)


@pytest.fixture(scope="module")
def regenerated(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("demo")
    for day, at in DAYS.items():
        subprocess.run(
            [
                sys.executable,
                "-B",
                str(DEMO / "demo.py"),
                str(out / f"day-{day}"),
                f"demo-run-{day}",
                str(day),
                "--at",
                at,
            ],
            check=True,
            capture_output=True,
        )
    return out


#: The committed runs were recorded by onetrace 0.3.0, in format 0.2, and signed with a demo key that
#: no longer exists; they are kept as recorded. The pinned SDK (0.4.0) records the same runs in
#: format 0.3: measured, the only differences are the format's minor version in the manifest and each
#: receipt, the manifest's new `outputs_kept`, and the digests those change. Every other byte is the
#: same.
COMMITTED_FORMAT = ("stage-receipt-chain/0.2", "stage-receipt/0.2")
_DIGEST = re.compile(rb"[0-9a-f]{64}")


#: The later formats the pinned SDK has recorded the demo in: 0.3; since onetrace 0.7, 0.4; since onetrace 0.8, 0.5;
#: since onetrace 0.10, 0.6; since onetrace 0.11, 0.7.
LATER = ("0.3", "0.4", "0.5", "0.6", "0.7")
#: Format 0.4's close receipt (onetrace's `docs/format.md`, "The close receipt"): the chain's last
#: entry, which every 0.4 receipt declares last. It is not a step. Format 0.5 writes it as 0.4 does: measured, the
#: demo's 0.5 bytes are its 0.4 bytes but for the format's minor and the digests that change.
CLOSE = "onetrace.close"
CLOSING = ("0.4", "0.5", "0.6", "0.7")


def same_run_in_a_later_format(committed: bytes, made: bytes, closed_complete: bool = False) -> bool:
    """`made` is `committed` recorded in format 0.3 or 0.4: the same JSON once its 64-hex digests are
    masked, its format strings read as 0.2, its manifest's `outputs_kept: all` left out, and in 0.4 the
    close receipt set aside -- the chain's last entry, if it is the close receipt's, the close stage a
    receipt declares last, and that entry's bytes in the size of an earlier receipt read as an input.
    And where the run's close receipt reads `complete` (`closed_complete`), a 0.4 step's `incomplete`
    reads as `complete`: in 0.4 only the close receipt can (the format's second reading rule). Nothing
    else."""
    try:
        a, b = (json.loads(_DIGEST.sub(b"<digest>", x).decode("utf-8")) for x in (committed, made))
    except ValueError:
        return False
    if not (isinstance(a, dict) and isinstance(b, dict)):
        return False
    fmt = b.get("format")
    if fmt in [f"stage-receipt-chain/{v}" for v in LATER] + [f"stage-receipt/{v}" for v in LATER]:
        b["format"] = fmt.rsplit("/", 1)[0] + "/0.2"
    if fmt in [f"stage-receipt-chain/{v}" for v in CLOSING] + [f"stage-receipt/{v}" for v in CLOSING]:
        chain = b.get("chain")
        if isinstance(chain, list) and chain and isinstance(chain[-1], dict) and chain[-1].get("stage") == CLOSE:
            b["chain"] = chain[:-1]
        coverage = b.get("coverage")
        if isinstance(coverage, dict) and (coverage.get("declared_stages") or [None])[-1] == CLOSE:
            coverage["declared_stages"] = coverage["declared_stages"][:-1]
        if (
            closed_complete
            and isinstance(coverage, dict)
            and coverage.get("completeness") == "incomplete"
            and ((a.get("coverage") or {}).get("completeness")) == "complete"
        ):
            coverage["completeness"] = "complete"
        #: An earlier receipt read as an input is that receipt's bytes, which declare the close stage
        #: too: longer by exactly its entry in the list.
        for item in b.get("inputs") or []:
            if (
                isinstance(item, dict)
                and str(item.get("name", "")).startswith("receipt:")
                and isinstance(item.get("bytes"), str)
                and item["bytes"].isdigit()
            ):
                item["bytes"] = str(int(item["bytes"]) - len(f',"{CLOSE}"'))
    if b.get("outputs_kept") == "all" and "outputs_kept" not in a:
        del b["outputs_kept"]
    if fmt in [f"stage-receipt-chain/{v}" for v in UNDECLARED_TRUST] + [f"stage-receipt/{v}" for v in UNDECLARED_TRUST]:
        _undeclared_trust_set_aside(a, b)
    return a == b


#: Format 0.6 (onetrace 0.10) lists `output_trust` among a receipt's `assertions.undeclared` where the stage leaves
#: its output's trust unstated, as the demo's stages do: measured, the demo's 0.6 bytes are its 0.5 bytes but for
#: that member, the format's minor and the digests that change. An earlier receipt read as an input is longer by
#: exactly `,"undeclared":["output_trust"]` where that receipt carries it (its comma apart where `assertions` was
#: empty).
#: Format 0.7 (onetrace 0.11) writes the demo as 0.6 does: measured, its bytes are the 0.6 bytes but for the format's
#: minor and the digests that change.
UNDECLARED_TRUST = ("0.6", "0.7")
_TRUST = "output_trust"
_TRUST_MEMBER = ',"undeclared":["output_trust"]'


def _undeclared_trust_set_aside(a: dict, b: dict) -> None:
    """`b` read without the one member format 0.6 adds where `a` lacks it: `output_trust` in `undeclared` (the
    list left out where that empties it), and that member's bytes in each earlier receipt read as an input."""
    assertions = b.get("assertions")
    had = (a.get("assertions") or {}).get("undeclared") if isinstance(a.get("assertions"), dict) else None
    if isinstance(assertions, dict) and isinstance(assertions.get("undeclared"), list):
        if _TRUST in assertions["undeclared"] and _TRUST not in (had or []):
            assertions["undeclared"] = [u for u in assertions["undeclared"] if u != _TRUST]
            if not assertions["undeclared"] and had is None:
                del assertions["undeclared"]
    for mine, theirs in zip(b.get("inputs") or [], a.get("inputs") or []):
        if (
            isinstance(mine, dict)
            and isinstance(theirs, dict)
            and str(mine.get("name", "")).startswith("receipt:")
            and str(mine.get("bytes", "")).isdigit()
            and str(theirs.get("bytes", ""))
            in {str(int(mine["bytes"]) - n) for n in (len(_TRUST_MEMBER), len(_TRUST_MEMBER) - 1)}
        ):
            mine["bytes"] = theirs["bytes"]


def _close_receipt(run: Path) -> str | None:
    """The run's close receipt's file, where it is in format 0.4 and the chain's last entry."""
    from onetrace_console.viewer.record import is_close

    chain = json.loads((run / "MANIFEST.json").read_bytes()).get("chain") or []
    if not chain:
        return None
    last = chain[-1]["file"]
    return last if is_close(json.loads((run / last).read_bytes())) else None


def test_the_committed_runs_are_what_the_script_produces(regenerated, examined):
    """Every file the script writes: byte for byte, or -- the manifest and the receipts, which the
    pinned SDK records in a later format -- the same run in that later format and nothing else, a 0.4
    run's close receipt set aside (`same_run_in_a_later_format`). The
    signatures beside the chain are not the script's: they were added after, with a demo key that no
    longer exists (the README says so), so they are held by the signing tests below, and are the
    only files the script does not make."""
    checked = 0
    for day in DAYS:
        committed, made = _files(RUNS / f"day-{day}"), _files(regenerated / f"day-{day}")
        signed = {rel for rel in committed if str(rel).replace("\\", "/").startswith("signatures/")}
        assert [str(rel).replace("\\", "/") for rel in sorted(signed)] == ["signatures/1.json"], day
        committed = [rel for rel in committed if rel not in signed]
        close = _close_receipt(regenerated / f"day-{day}")
        made = [rel for rel in made if rel != close]
        closed_complete = (
            close is not None
            and json.loads((regenerated / f"day-{day}" / close).read_bytes())["coverage"]["completeness"] == "complete"
        )
        assert committed == made, day
        assert json.loads((RUNS / f"day-{day}" / "MANIFEST.json").read_bytes())["format"] == COMMITTED_FORMAT[0]
        for rel in committed:
            x, y = (RUNS / f"day-{day}" / rel).read_bytes(), (regenerated / f"day-{day}" / rel).read_bytes()
            recorded = rel == "MANIFEST.json" or str(rel).replace("\\", "/").startswith("receipts/")
            assert x == y or (recorded and same_run_in_a_later_format(x, y, closed_complete)), rel
            checked += 1
    examined(checked, "files of the two committed runs compared with a fresh generation")


def test_sabotage_a_changed_value_in_a_regenerated_receipt_is_named(regenerated, examined):
    """Beyond the format, one changed value is still a difference."""
    rel = "receipts/05-model.json"
    x, y = (RUNS / "day-1" / rel).read_bytes(), (regenerated / "day-1" / rel).read_bytes()
    examined(2, "planted receipts")
    assert same_run_in_a_later_format(x, y)
    assert not same_run_in_a_later_format(x, y.replace(b'"model"', b'"modeL"', 1))
    later = re.search(rb'"stage-receipt/0\.[34567]"', y).group(0)
    assert not same_run_in_a_later_format(x, y.replace(later, b'"stage-receipt/0.8"', 1))
    #: In 0.4, only the close stage declared last is set aside: another stage declared is a difference;
    #: and a last step's `incomplete` reads as `complete` only where the close receipt reads so.
    last = "receipts/07-config-applied.json"
    lx, ly = (RUNS / "day-1" / last).read_bytes(), (regenerated / "day-1" / last).read_bytes()
    if re.search(rb'"stage-receipt/0\.[4567]"', ly):
        assert same_run_in_a_later_format(lx, ly, closed_complete=True)
        assert not same_run_in_a_later_format(lx, ly, closed_complete=False)
    if re.search(rb'"stage-receipt/0\.[4567]"', y):
        assert not same_run_in_a_later_format(x, y.replace(b'"onetrace.close"]', b'"onetrace.closed"]', 1))


def _data(receipt: dict) -> list[str]:
    """The digests of what a stage read, less the upstream receipts it read (each of which records
    its own times, so differs from day to day without the data differing)."""
    return [i["digest"] for i in receipt["inputs"] if not i["name"].startswith("receipt:")]


def test_the_model_reads_the_same_inputs_and_writes_a_different_value():
    one, two = (_stage(RUNS / f"day-{d}", "model") for d in DAYS)
    assert _data(one) == _data(two) and len(_data(one)) == 3
    assert [i["name"] for i in one["inputs"]] == [i["name"] for i in two["inputs"]]
    assert [o["digest"] for o in one["outputs"]] != [o["digest"] for o in two["outputs"]]
    values = [
        json.loads((RUNS / f"day-{d}" / "artifacts" / "05-model" / "model-output.json").read_bytes())["action"][
            "changes"
        ]["auth_env"]
        for d in DAYS
    ]
    assert values == ["production", "staging"]
    assert one["instrument"]["rederivable"] == "false", "declared not re-runnable"


def test_the_runs_are_a_day_apart_and_the_record_says_the_demo_set_the_clock():
    firsts = [_stage(RUNS / f"day-{d}", "request") for d in DAYS]
    assert [r["time"]["started"][:10] for r in firsts] == ["2026-09-28", "2026-09-29"]
    for r in firsts:
        assert r["assertions"]["constants"]["clock"] == (
            "set by the demo; the times in this record were not read from a clock"
        )


def test_there_are_no_authorization_records_anywhere_in_the_demo():
    """No policy engine is in it, so nothing in it could carry one."""
    for path in DEMO.rglob("*"):
        if path.is_file():
            text = path.read_bytes().decode("utf-8", errors="replace").lower()
            assert "onedoor" not in text and "decision_ref" not in text, path


def _verifier() -> str:
    """The pinned `onetrace-verify` this interpreter installed, as `checks.REPEAT_COMMAND` names it."""
    from tests.console_scripts import console_script

    found = console_script("onetrace-verify")
    if found is None:
        pytest.fail("onetrace-verify is not installed; see the repository's record of its pins")
    return str(found)


def test_both_runs_verify(examined):
    for day in DAYS:
        run = RUNS / f"day-{day}"
        done = subprocess.run([_verifier(), "."], cwd=run, capture_output=True, text=True)
        examined(1, f"day {day}'s run, by the pinned verifier")
        assert done.returncode == 0, done.stdout[-600:]
        assert re.search(r"\d+ pass, 0 fail, \d+ not-run\s+->\s+PASS", done.stdout), done.stdout[-300:]


def test_the_first_difference_is_the_model_stage_and_only_its_seed_differs(tmp_path):
    """`python -m onetrace diff`, as `compare.py` runs it."""
    done = subprocess.run(
        [sys.executable, "-m", "onetrace", "diff", str(RUNS / "day-1"), str(RUNS / "day-2"), "--out", str(tmp_path)],
        capture_output=True,
    )
    report = json.loads((tmp_path / "diff.json").read_bytes().decode("utf-8"))
    assert report["envelope"] == "diverged", done.stdout[-400:]
    #: A graph comparison: the SDK names a frontier, every node where the runs first differ.
    assert (report["shape"], report["mode"]) == ("dag", "two-run")
    assert report["first_difference_frontier"] == ["model"]
    assert [(r["node"], r["verdict"]) for r in report["ladder"]] == [
        ("request", "same"),
        ("context", "same"),
        ("tests#1", "same"),
        ("tests#2", "same"),
        ("model", "FIRST DIFFERENCE"),
        ("proposal", "downstream"),
        ("config applied", "downstream"),
    ]
    model = next(r for r in report["ladder"] if r["node"] == "model")
    #: Of the model's recorded settings, only the seed differs (and so the digest over them).
    settings = [a for a in model["annotations"] if not a.startswith("output ")]
    assert len(settings) == 2 and "constant seed differs" in settings
    assert settings[0].startswith("instrument config_digest differs")


def test_the_store_takes_exactly_the_listed_formats():
    """Formats 0.3, 0.4, 0.5 and 0.6 added, and the store's lists are exactly these -- a format
    joins or leaves them only by changing this test."""
    from onetrace_console.ingest import MANIFEST_FORMATS, RECEIPT_FORMATS

    assert MANIFEST_FORMATS == (
        "stage-receipt-chain/0.6",
        "stage-receipt-chain/0.5",
        "stage-receipt-chain/0.4",
        "stage-receipt-chain/0.3",
        "stage-receipt-chain/0.2",
        "stage-receipt-chain/0.1",
        "stage-receipt-chain/0.0-preview",
    )
    assert RECEIPT_FORMATS == (
        "stage-receipt/0.6",
        "stage-receipt/0.5",
        "stage-receipt/0.4",
        "stage-receipt/0.3",
        "stage-receipt/0.2",
        "stage-receipt/0.1",
        "stage-receipt/0.0-preview",
    )
    fmt = json.loads((RUNS / "day-1" / "MANIFEST.json").read_bytes())["format"]
    assert fmt in MANIFEST_FORMATS, "the demo's own format is one the store implements"


# ------------------------------------------------ through the console's own path


def _delivery(folder: Path, extra: dict[str, bytes] | None = None) -> bytes:
    """A delivery as a sender makes it: the manifest, its chain, any files beside the chain,
    and a SHA256SUMS covering every one of them."""
    import hashlib
    import io
    import tarfile

    from onetrace_console.ingest import SUMS_NAME

    manifest = json.loads((folder / "MANIFEST.json").read_bytes().decode("utf-8"))
    files = {"MANIFEST.json": (folder / "MANIFEST.json").read_bytes()}
    for entry in manifest["chain"]:
        files[entry["file"]] = (folder / entry["file"]).read_bytes()
    files.update(extra or {})
    files[SUMS_NAME] = ("\n".join(f"{hashlib.sha256(b).hexdigest()}  {p}" for p, b in files.items()) + "\n").encode(
        "utf-8"
    )
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for path, blob in files.items():
            info = tarfile.TarInfo(name=path)
            info.size, info.mtime = len(blob), 0
            tar.addfile(info, io.BytesIO(blob))
    return buf.getvalue()


@pytest.fixture(scope="module")
def loaded(tmp_path_factory):
    """Both runs delivered to a store, checked and compared, as the console does it."""

    from onetrace_console.checks import run_and_record
    from onetrace_console.compare import compare
    from onetrace_console.ingest import accept
    from onetrace_console.store import Store
    from tests.test_checks import FIXED_RAN_AT, _require_installed

    _require_installed()
    store = Store(tmp_path_factory.mktemp("demo-store") / "store")
    runs = []
    for day, at in DAYS.items():
        accepted = accept(_delivery(RUNS / f"day-{day}"), store, received_at=at.replace("Z", "+00:00"))
        assert getattr(accepted, "run", None) is not None, getattr(accepted, "rows", accepted)
        runs.append(run_and_record(accepted.run, store, ran_at=FIXED_RAN_AT))
    comparison = compare(runs[0], runs[1], store, ran_at=FIXED_RAN_AT)
    return store, runs, comparison


def test_the_console_ingests_and_checks_both_runs(loaded):
    _, runs, _ = loaded
    assert [r.check_verdict for r in runs] == ["holds", "holds"]
    #: Six declared stages, seven receipts: the tests stage's failed attempt is one of them.
    assert [r.stage_count for r in runs] == [6, 6]
    assert [r.recorded_count for r in runs] == [7, 7]


def test_the_console_compares_them_to_the_model_stage(loaded):
    from onetrace_console.compare import DIFF

    store, _, comparison = loaded
    report = json.loads(store.get(dict(comparison.verb(DIFF).reports)["diff.json"]))
    assert report["first_difference_frontier"] == ["model"]


def test_each_run_page_renders_with_its_ladder_and_no_records(loaded):
    from onetrace_console.pages import AUTHORIZATION, CASE, render_execution

    store, runs, _ = loaded
    for run in runs:
        pages = render_execution(run, store, generated_at="2026-09-29T12:00:00+00:00").pages
        case = unescape(re.sub(r"<[^>]+>", " ", whole_folds(pages[CASE])))
        assert "No records · This console does not record authorization." in re.sub(r"\s+", " ", case)
        #: The check holds, and was run without `--require-artifacts` (the pinned verifier
        #: has no such flag), so rung 1 is "not checked", never yes, as it was confirmed
        #: earlier.
        assert 'data-rung="records-agree" data-state="not-checked"' in pages[CASE]
        assert "did not require the run's output files" in case
        assert "No authorization records for this run" in pages[AUTHORIZATION]


def test_the_overview_and_the_diff_page_show_it(loaded):
    from onetrace_console.render import COUNTS, HOME, render_all, render_diff

    store, _, comparison = loaded
    pages = render_all(store, generated_at="x")
    home = re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", whole_folds(pages[HOME]))))
    counts = re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", pages[COUNTS])))
    #: Changed vs baseline, a card before the Overview led with its pipelines, is on All counts.
    assert "1 run of 2 — changed vs baseline" in counts
    assert "P1 · stage model · settings changed" in home
    assert "First difference · model" in home, "the recent runs name the frontier"
    diff = re.sub(
        r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", whole_folds(render_diff(comparison, store, generated_at="x"))))
    )
    #: A graph pair: model's own setting is recorded as differing, so the page names it, by its
    #: node, and says nothing of it being not established.
    assert "model: seed differs." in diff
    assert "Why model's output differs is not established by this evidence." not in diff


def test_files_beside_the_chain_are_accepted_kept_and_not_the_chain(tmp_path):
    """0.2.0 adds anchors/<n>.json and signatures/<n>.json outside the chain. The store
    must not refuse a run for having them, must keep them, and must not treat them as part of
    the chain. Placeholders here -- and since 0.2.0 checks anchors/, a placeholder anchor FAILs
    (the test is written to the 0.2.0 verdict)."""
    from onetrace_console.checks import run_and_record
    from onetrace_console.ingest import accept, bundle
    from onetrace_console.store import Store
    from tests.test_checks import FIXED_RAN_AT, _require_installed

    _require_installed()
    beside = {"anchors/1.json": b'{"placeholder":"anchor"}', "signatures/1.json": b'{"placeholder":"signature"}'}
    store = Store(tmp_path / "store")
    accepted = accept(_delivery(RUNS / "day-1", beside), store)
    assert getattr(accepted, "run", None) is not None, getattr(accepted, "rows", accepted)
    run = accepted.run
    listed = dict(run.listing)
    for path, data in beside.items():
        assert path in listed and store.get(listed[path]) == data, f"{path} is kept, byte for byte"
    manifest = json.loads(store.get(listed["MANIFEST.json"]))
    chain = [e["file"] for e in manifest["chain"]]
    assert not set(beside) & set(chain), "they are not in the chain"
    #: Six declared stages, seven receipts: one is the tests stage's failed attempt.
    assert (run.stage_count, run.recorded_count) == (6, 7)
    import io
    import tarfile

    with tarfile.open(fileobj=io.BytesIO(bundle(run, store))) as tar:
        names = tar.getnames()
    assert all(p in names for p in beside), "the bundle hands them back"
    #: The 0.2.0 verdict: the 0.2.0 verifier checks anchors/, and a placeholder
    #: is not an anchor record, so its row FAILs and the run contradicts. The row is read as a
    #: record beside the chain, and the anchors' caveat after the summary as the
    #: verifier's own line. Since the third development build (246ca51) signatures/ has rows
    #: too: the placeholder signature is not a signature record, so it FAILs as well, and what a
    #: signature does not show is the last line.
    checked = run_and_record(run, store, ran_at=FIXED_RAN_AT)
    assert checked.check_verdict == "contradicts", (checked.check_verdict, checked.check_note)
    stored = json.loads(store.get(checked.check_report).decode("utf-8"))["stdout"]
    assert "[FAIL   ] anchors/1.json: originality -- malformed anchor record" in stored
    assert "[FAIL   ] signatures/1.json: signature -- malformed signature record" in stored
    tail = stored.rstrip("\n").split("\n")[-2:]
    assert tail[0].startswith("anchors show this record existed"), tail
    assert tail[1].startswith("a signature does not show: "), tail
    from onetrace_console.pages import CASE, RUN_PROOF, render_execution

    drawn = render_execution(checked, store, generated_at="2026-10-06T12:00:00+00:00").pages
    #: The answer trail is on "Proof" for a run whose records don't hold up.
    case = drawn[CASE] + drawn[RUN_PROOF]
    assert 'data-state="contradicts"' in case, "the page reads the anchor row and contradicts"


# ------------------------------------------------------------------------ the demo as a graph

#: The approved graph, over stage names, as the run page's design draws it.
APPROVED = {
    ("request", "context"),
    ("request", "tests"),
    ("request", "model"),
    ("context", "model"),
    ("tests", "model"),
    ("model", "proposal"),
    ("proposal", "config applied"),
}


def _manifest(run: Path) -> dict:
    return json.loads((run / "MANIFEST.json").read_bytes().decode("utf-8"))


def _both(regenerated) -> list[Path]:
    """The committed runs and the script's own fresh output: the shape is the script's, not only
    the committed files'."""
    return [base / f"day-{day}" for base in (RUNS, regenerated) for day in DAYS]


def test_each_run_records_board_2_s_graph_and_its_approved_plan(regenerated, examined):
    for run in _both(regenerated):
        day = run.name
        m = _manifest(run)
        assert {(e["from"], e["to"]) for e in m["declared_edges"]} == APPROVED
        assert len(m["declared_edges"]) == len(APPROVED)
        observed = [(e["from"], e["to"]) for e in m["edges"]]
        #: The request feeds both attempts of the tests stage; the model reads the one that ran.
        assert observed == [
            ("request", "context"),
            ("request", "tests#1"),
            ("request", "tests#2"),
            ("request", "model"),
            ("context", "model"),
            ("tests#2", "model"),
            ("model", "proposal"),
            ("proposal", "config applied"),
        ], day
        assert {(a.split("#")[0], b.split("#")[0]) for a, b in observed} == APPROVED, (
            "every link is in the approved graph, and every approved link was used"
        )
        examined(len(observed), f"{run.parent.name}/{day}'s recorded links")


def test_the_tests_stage_s_failed_attempt_is_kept_and_says_the_demo_set_it(regenerated):
    for run in _both(regenerated):
        receipts = {(r["stage"]["name"], r["stage"].get("instance")): r for r in _receipts(run)}
        first, second = receipts[("tests", "1")], receipts[("tests", "2")]
        assert first["outcome"]["class"] == "error" and first["outcome"]["status"] == "TimeoutError"
        assert first["outcome"]["body"] == (
            "set by the demo to show a retry: the first attempt raises this instead of running; nothing timed out"
        )
        assert not first["outputs"], "the failed attempt wrote nothing"
        assert second["outcome"] == {"class": "ok"} and second["outputs"]
        model_reads = [i["name"] for i in receipts[("model", None)]["inputs"]]
        assert "receipt:tests#2" in model_reads and "receipt:tests#1" not in model_reads


def test_the_run_page_draws_the_graph_with_the_retry_folded_and_its_failure_shown(loaded):
    from onetrace_console.pages import CASE, render_execution

    store, runs, _ = loaded
    case = render_execution(runs[1], store, generated_at="2026-09-29T12:00:00+00:00").pages[CASE]
    graph = re.search(r'<section data-section="graph">.*?</section>', case, re.S).group(0)
    labels = re.findall(r"<text[^>]*>([^<]*)</text>", graph)
    assert "tests ×2" in labels, labels
    for name in ("request", "context", "model", "proposal", "config applied"):
        assert name in labels, (name, labels)
    assert 'data-failed="yes"' in graph, "the failed attempt stays visible"
    assert "recorded as a straight line" not in graph


# ------------------------------------------- item 5's signing: a demo key, "test key (demo)"


def test_both_runs_are_signed_by_the_demo_key_the_trust_file_names():
    """Each run's signature covers its own chain head, beside the chain,
    by the one key the demo's trust file names, labelled "test key (demo)"."""
    trust = json.loads((DEMO / "trust.json").read_text(encoding="utf-8"))
    assert trust["format"] == "onetrace-trust/0.1"
    ((entry),) = trust["keys"]
    assert entry["label"] == "test key (demo)"
    for day in ("day-1", "day-2"):
        manifest = json.loads((RUNS / day / "MANIFEST.json").read_text(encoding="utf-8"))
        record = json.loads((RUNS / day / "signatures" / "1.json").read_text(encoding="utf-8"))
        assert record["chain_head"] == manifest["chain_head"], day
        assert record["key_id"] == entry["key_id"], day
        assert "signatures/1.json" not in [e["file"] for e in manifest["chain"]], "beside the chain"


def test_the_demo_trust_file_is_the_demos_only():
    """Trust files only a demo's own, and nowhere else: the console's own default names none.
    This example's names its deleted test key. The package's is the demo store's (0.1.1,
    the trust question): its builder's, byte for byte, naming the public-seed key with a label that
    says what such a key proves. The hosted demo's kept inputs (deploy/fly/kept/) carry that same
    file, byte for byte."""
    import subprocess

    from onetrace_console.demo_store import keys

    tracked = subprocess.run(
        ["git", "ls-files"], cwd=DEMO.parent.parent, capture_output=True, text=True, check=True
    ).stdout.split()
    shipped, kept = "src/onetrace_console/demo_store/trust.json", "deploy/fly/kept/trust.json"
    assert [p for p in tracked if p.endswith("trust.json")] == [kept, "examples/reference-demo/trust.json", shipped]
    assert (REPO / shipped).read_bytes() == keys.trust_file_bytes() == (REPO / kept).read_bytes()
    ((entry),) = json.loads((REPO / shipped).read_text(encoding="utf-8"))["keys"]
    assert entry["label"] == keys.TRUSTED_LABEL and "not who signed it" in entry["label"]
    default = json.loads((DEMO.parent.parent / "config" / "default.json").read_text(encoding="utf-8"))
    assert default["trust_file"] is None


@pytest.mark.parametrize("with_trust", [True, False], ids=["demo-trust-file", "no-trust-file"])
def test_the_console_reads_the_demo_signature_as_its_trust_file_says(tmp_path, with_trust):
    from onetrace_console.checks import run_and_record
    from onetrace_console.ingest import accept
    from onetrace_console.store import Store
    from tests.test_checks import FIXED_RAN_AT, _require_installed
    from tests.test_signed_run import _signed_rung

    _require_installed()
    store = Store(tmp_path / "store")
    sig = (RUNS / "day-1" / "signatures" / "1.json").read_bytes()
    run = accept(_delivery(RUNS / "day-1", {"signatures/1.json": sig}), store).run
    run = run_and_record(run, store, ran_at=FIXED_RAN_AT, trust_file=str(DEMO / "trust.json") if with_trust else None)
    key_id = json.loads(sig)["key_id"]
    expected = (
        ("yes", f"Yes · test key (demo) · {key_id}")
        if with_trust
        else ("signed-untrusted", f"Signed, key not trusted · {key_id}")
    )
    assert _signed_rung(run, store) == expected
