"""Decide, a run's fourth step: its page, its choices, and the signed decision record a press makes.

The page asks what should happen with the run, names the baseline a decision would be made against, and offers the
choices: flag for follow-up (its own form), close out, mark as benchmark (not offered for a run whose step was
refused), ask for a reading first, and re-run up to this step (planned, doing nothing). A press on close out or
benchmark makes onetrace's own decision record, `onetrace-decision/0.1`, by `onetrace.decision_record.decide`, signed
with the key this console's Settings card shows, stored in the console's store beside the run (never in the run's
received folder), read back and checked. When the run is fetched its decisions go with it as `decisions/<n>.json`,
and onetrace-verify reads them as it reads any decision: with `--deciders` naming the console's key and the verdict,
the decision is in force, and `--require-accepted` holds. A console with no key refuses to decide, saying why, and
writes nothing. A public console draws the page read-only and takes no press.
"""

from __future__ import annotations

import hashlib
import io
import json
import subprocess
import tarfile
import urllib.error
import urllib.parse
import urllib.request

import pytest

from tests.conftest import demo_copy
from tests.http_limits import limit


def _get(url: str) -> tuple[int, bytes]:
    try:
        with urllib.request.urlopen(url, timeout=limit(30)) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def _page(url: str) -> tuple[int, str]:
    status, body = _get(url)
    return status, body.decode("utf-8", "replace")


def _post(url: str, fields: dict) -> tuple[int, str]:
    req = urllib.request.Request(url, data=urllib.parse.urlencode(fields).encode(), method="POST")
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    try:
        with urllib.request.urlopen(req, timeout=limit(60)) as r:
            return r.status, r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def _folder_digest(path) -> str:
    h = hashlib.sha256()
    for p in sorted(x for x in path.rglob("*") if x.is_file()):
        h.update(p.relative_to(path).as_posix().encode() + b"\0" + p.read_bytes())
    return h.hexdigest()


def _serve(server, folder, monkeypatch, tmp_path):
    from onetrace_console.audit import Audit, AuditLog
    from onetrace_console.serve import Handler
    from onetrace_console.store import Store

    base, _root = server
    root = folder / "store"
    store = Store(root / "store")
    monkeypatch.setattr(Handler, "store_root", root)
    monkeypatch.setattr(Handler, "store", store)
    log = AuditLog(tmp_path / "audit_log", head_location=tmp_path / "heads.jsonl")
    monkeypatch.setattr(Handler, "audit", Audit(log))
    return base, store, log


@pytest.fixture
def served(server, shared_demo, monkeypatch, tmp_path):
    """A local console serving a copy of the demo's own build, with the audit log on: its key is the demo key."""
    return _serve(server, demo_copy(shared_demo, tmp_path / "demo"), monkeypatch, tmp_path)


@pytest.fixture
def served_not_demo(server, shared_demo, monkeypatch, tmp_path):
    """The same runs, in a store that is not the demo's own build (no build record beside it): no key of its own."""
    from onetrace_console import demo_store

    folder = demo_copy(shared_demo, tmp_path / "demo")
    (folder / demo_store.BUILD_RECORD).rename(tmp_path / "build-record-aside.json")
    return _serve(server, folder, monkeypatch, tmp_path)


def _run(store, prefix: str):
    return next(r for r in store.runs() if r.run_id.startswith(prefix))


def _demo_key_id() -> str:
    from onetrace_console.demo_store.keys import TRUSTED_SEED, key_id

    return key_id(TRUSTED_SEED)


def _fetched(base: str, run, dest):
    """The run as the console serves it for download, unpacked into `dest`."""
    status, body = _get(f"{base}/runs/{run.key}/record.tar")
    assert status == 200, body[:300]
    dest.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(body)) as tar:
        names = tar.getnames()
        tar.extractall(dest, filter="data")
    return names


def _verify(folder, *args) -> tuple[int, dict]:
    from tests.console_scripts import required_script

    out = subprocess.run(
        [str(required_script("onetrace-verify")), "--json", *args, str(folder)],
        capture_output=True,
        text=True,
        timeout=limit(120),
    )
    return out.returncode, json.loads(out.stdout)


def _deciders(path, key_id: str, verdicts: list[str]):
    path.write_text(
        json.dumps(
            {
                "format": "onetrace-decider-trust/0.1",
                "deciders": [{"key_id": key_id, "label": "this console's key", "verdicts": verdicts}],
            }
        ),
        encoding="utf-8",
    )
    return path


# ----------------------------------------------------------------------------------------------------- the page


def test_the_decide_page_offers_the_mockup_s_choices_for_a_run_stopped_by_policy(served, examined):
    base, store, _ = served
    run = _run(store, "pzz-67")
    status, page = _page(f"{base}/runs/{run.key}/decide")
    examined(1, "Decide page")
    assert status == 200, page[:300]
    assert "Step 4 of 4" in page
    assert f"What should happen with {run.run_id}?" in page
    assert "Your decision is a signed record of its own, appended next to the run." in page
    assert "It names the baseline it was made against: pzz-66" in page
    #: Flag for follow-up is its own form; close out is a press; benchmark is not offered for a stopped run.
    assert 'data-decide-choice="flag"' in page and 'href="follow-up"' in page
    assert 'data-decide="close-out"' in page and "Close out: stopped by policy" in page
    assert 'data-decide-choice="benchmark" data-state="not-offered"' in page and "Not offered here" in page
    assert 'data-decide="benchmark"' not in page
    assert 'data-decide-choice="reading"' in page and "Ask for a reading first" in page
    assert 'data-decide-choice="rerun" data-state="planned"' in page and "Planned" in page
    #: The key line, as the Settings card names the key.
    assert (
        "Signing key: demo key. It is public, so the signature shows the decision is unchanged, not who made it."
        in page
    )
    assert "A later decision is appended; nothing is edited." in page


def test_every_page_of_a_run_leads_to_its_decide_page_at_step_4(served, examined):
    from onetrace_console import trail

    base, store, _ = served
    run = _run(store, "pzz-67")
    status, page = _page(f"{base}/runs/{run.key}/compared.html")
    examined(1, "the run's page")
    assert status == 200 and f'<a href="decide">{trail.DECIDE}</a>' in page


def test_the_settings_page_shows_the_signing_key_card(served, examined):
    base, _store, _ = served
    status, page = _page(f"{base}/settings.html")
    examined(1, "Settings page")
    assert status == 200
    assert 'data-setting="signing-key"' in page and "Signing key" in page and "Demo key" in page
    assert "Signs your decisions. The demo key is public, so it does not show who decided." in page
    assert _demo_key_id() in page


# ------------------------------------------------------------------------------------------------- the record


def test_close_out_makes_a_signed_decision_record_kept_beside_the_run(served, examined):
    from onetrace_console import decisions

    base, store, log = served
    run = _run(store, "pzz-67")
    listing = run.listing
    status, page = _post(f"{base}/decide", {"run": run.key, "choice": "close-out"})
    examined(1, "close-out press")
    assert status == 200, page[:500]
    kept = store.root / "decisions" / run.key / "1.json"
    assert kept.is_file()
    rec = json.loads(kept.read_bytes())
    assert rec["format"] == "onetrace-decision/0.1"
    assert rec["verdict"] == "accepted" and rec["subject"] == {"kind": "run"}
    assert rec["run"] == run.run_id and rec["chain_head"] == run.chain_head and rec["prev"] == "-"
    assert rec["reason"]["text"].startswith("Closed out: stopped by policy")
    assert rec["signature"]["key_id"] == _demo_key_id()
    #: The run's own record is unchanged: its listing names no decision.
    assert store.get_run(run.key).listing == listing
    assert not any(p.startswith("decisions/") for p, _k in listing)
    #: Read back and checked: every row onetrace-verify gives the record reads PASS with the console's key.
    got = decisions.records(store, run)
    assert [(d.n, d.verdict, d.choice, d.sound, d.by_console_key) for d in got] == [
        (1, "accepted", "close-out", True, True)
    ]
    assert "Decided: closed out" in page and "decisions/1.json" in page
    assert [e["event"] for e in log.entries() if e["event"].startswith("decision")] == ["decision.made"]


def test_a_close_out_s_reason_names_the_choice_and_the_baseline_run(served, examined):
    """The reason written into the record says what was chosen and names the run the decision was made against:
    for pzz-67, the good run it is compared with."""
    from onetrace_console import decisions

    base, store, _ = served
    run = _run(store, "pzz-67")
    against = decisions.baseline(run, store)
    assert against.startswith("pzz-66"), against
    assert _post(f"{base}/decide", {"run": run.key, "choice": "close-out"})[0] == 200
    rec = json.loads((store.root / "decisions" / run.key / "1.json").read_bytes())
    examined(1, "close-out record")
    text = rec["reason"]["text"]
    assert text.startswith("Closed out: stopped by policy"), text
    assert text.endswith(f" Made against {against}."), text


def test_a_benchmark_s_reason_names_the_choice_and_the_baseline_run(served, examined):
    """As for close out: a benchmark's reason says it was marked as the benchmark, and names the run it was made
    against."""
    from onetrace_console import decisions

    base, store, _ = served
    run = _run(store, "pzz-68")
    against = decisions.baseline(run, store)
    assert against and against != run.run_id, against
    assert _post(f"{base}/decide", {"run": run.key, "choice": "benchmark"})[0] == 200
    rec = json.loads((store.root / "decisions" / run.key / "1.json").read_bytes())
    examined(1, "benchmark record")
    assert rec["reason"]["text"] == f"Marked as this pipeline's benchmark. Made against {against}.", rec["reason"]


def test_a_later_decision_is_appended_and_the_earlier_one_kept(served, examined):
    from onetrace_console import decisions

    base, store, _ = served
    run = _run(store, "pzz-67")
    assert _post(f"{base}/decide", {"run": run.key, "choice": "close-out"})[0] == 200
    first = (store.root / "decisions" / run.key / "1.json").read_bytes()
    assert _post(f"{base}/decide", {"run": run.key, "choice": "close-out"})[0] == 200
    examined(2, "presses")
    assert (store.root / "decisions" / run.key / "1.json").read_bytes() == first
    second = json.loads((store.root / "decisions" / run.key / "2.json").read_bytes())
    assert second["prev"] == "sha256:" + hashlib.sha256(first).hexdigest()
    assert [d.n for d in decisions.records(store, run)] == [1, 2]
    assert decisions.last(store, run).n == 2


def test_a_fetched_run_carries_its_decision_and_onetrace_verify_reads_it_in_force(served, tmp_path, examined):
    base, store, _ = served
    run = _run(store, "pzz-67")
    assert _post(f"{base}/decide", {"run": run.key, "choice": "close-out"})[0] == 200
    names = _fetched(base, run, tmp_path / "fetched")
    assert "decisions/1.json" in names
    folder = tmp_path / "fetched"
    trusted = _deciders(tmp_path / "deciders.json", _demo_key_id(), ["accepted"])
    code, report = _verify(folder, "--deciders", str(trusted), "--require-accepted")
    examined(3, "onetrace-verify reads of the fetched run")
    sig = [r for r in report["rows"] if str(r.get("name", "")).startswith("decisions/1.json: signature")]
    assert sig and all(r["result"] == "PASS" for r in sig), sig
    assert report["decisions_in_force"][0]["verdict"] == "accepted", report.get("decisions_in_force")
    assert code == 0, report.get("summary")
    #: Without --deciders the console's key may decide nothing: the record reads signed, not trusted, and
    #: --require-accepted fails.
    code, report = _verify(folder, "--require-accepted")
    assert code == 1
    #: A deciders file that lets the key reject only: the acceptance is not in force.
    other = _deciders(tmp_path / "deciders-reject.json", _demo_key_id(), ["rejected"])
    code, _report = _verify(folder, "--deciders", str(other), "--require-accepted")
    assert code == 1


def test_benchmark_on_a_run_that_was_not_stopped_records_and_marks_it(served, examined):
    from onetrace_console import benchmarks, decisions

    base, store, _ = served
    run = _run(store, "pzz-68")
    status, page = _page(f"{base}/runs/{run.key}/decide")
    assert 'data-decide="benchmark"' in page
    status, page = _post(f"{base}/decide", {"run": run.key, "choice": "benchmark"})
    examined(1, "benchmark press")
    assert status == 200, page[:500]
    (d,) = decisions.records(store, run)
    assert d.verdict == "accepted" and d.choice == "benchmark" and d.sound
    assert benchmarks.mark_of(store, run.key) is not None


def test_benchmark_is_refused_for_a_run_stopped_by_policy(served, examined):
    from onetrace_console import decisions

    base, store, _ = served
    run = _run(store, "pzz-67")
    before = _folder_digest(store.root)
    status, page = _post(f"{base}/decide", {"run": run.key, "choice": "benchmark"})
    examined(1, "refused press")
    assert status == 400 and decisions.NOT_A_BENCHMARK in page
    assert _folder_digest(store.root) == before


def test_a_stored_record_changed_afterwards_reads_unsound(served, examined):
    """Sabotage: the read-back check is onetrace-verify's own, so a stored record altered after signing is no longer
    sound, and the page says so rather than drawing it as decided."""
    from onetrace_console import decisions

    base, store, _ = served
    run = _run(store, "pzz-67")
    assert _post(f"{base}/decide", {"run": run.key, "choice": "close-out"})[0] == 200
    kept = store.root / "decisions" / run.key / "1.json"
    kept.write_bytes(kept.read_bytes().replace(b"Closed out", b"Closed  out"))
    (d,) = decisions.records(store, run)
    examined(1, "altered record")
    assert not d.sound
    assert any(r["outcome"] == "FAIL" and r["check"].endswith("signature") for r in d.rows), d.rows


# ---------------------------------------------------------------------------------------------- the refusals


def test_with_no_key_a_press_is_refused_saying_why_and_nothing_is_kept(served_not_demo, examined):
    from onetrace_console import decisions

    base, store, log = served_not_demo
    run = _run(store, "pzz-67")
    assert decisions.signing_key(store) is None
    before = _folder_digest(store.root)
    status, page = _post(f"{base}/decide", {"run": run.key, "choice": "close-out"})
    examined(1, "refused press")
    assert status == 400 and decisions.NOT_DECIDED.format(why=decisions.NO_KEY) in page
    assert _folder_digest(store.root) == before, "a refused press wrote into the store"
    assert [e for e in log.entries() if e["event"].startswith("decision")] == []


def test_an_own_key_on_the_settings_card_signs_the_decision(served_not_demo, tmp_path, examined):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from onetrace_verify.signatures import key_id_of

    from onetrace_console import decisions

    base, store, _ = served_not_demo
    key = Ed25519PrivateKey.generate()
    (store.root / decisions.KEY_FILE).write_bytes(
        key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    )
    want = key_id_of(key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw))
    got = decisions.signing_key(store)
    assert got is not None and got.kind == "own" and got.key_id == want
    status, page = _page(f"{base}/settings.html")
    assert "Your key" in page and want in page
    run = _run(store, "pzz-67")
    status, page = _post(f"{base}/decide", {"run": run.key, "choice": "close-out"})
    examined(2, "settings card and press with an own key")
    assert status == 200, page[:500]
    (d,) = decisions.records(store, run)
    assert d.key_id == want and d.sound


def test_the_console_s_own_key_is_the_file_decision_key_pem_in_the_store_s_folder(served_not_demo, examined):
    """The name is the one the site and the Settings card give: a key put at `decision-key.pem` in the store's own
    folder, by that literal name, is the key the console signs with."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from onetrace_verify.signatures import key_id_of

    from onetrace_console import decisions

    _base, store, _ = served_not_demo
    assert decisions.KEY_FILE == "decision-key.pem"
    key = Ed25519PrivateKey.generate()
    (store.root / "decision-key.pem").write_bytes(
        key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    )
    got = decisions.signing_key(store)
    examined(1, "key file")
    want = key_id_of(key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw))
    assert got is not None and got.kind == "own" and got.key_id == want


def test_a_public_console_draws_the_page_and_takes_no_press(served, monkeypatch, examined):
    from onetrace_console import decisions
    from onetrace_console.config import Config
    from onetrace_console.serve import Handler

    base, store, _ = served
    monkeypatch.setattr(Handler, "config", Config(public=True, sign_in={**Config().sign_in, "enabled": False}))
    run = _run(store, "pzz-67")
    status, page = _page(f"{base}/runs/{run.key}/decide")
    assert status == 200 and decisions.PUBLIC in page and 'data-decide="' not in page
    status, _ = _post(f"{base}/decide", {"run": run.key, "choice": "close-out"})
    examined(2, "public page and press")
    assert status == 403
    assert not (store.root / "decisions").exists()
