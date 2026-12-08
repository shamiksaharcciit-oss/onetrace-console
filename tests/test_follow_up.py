"""Flag for follow-up (`follow_up`): a person flags a run for follow-up on the run's own page for it,
`runs/<key>/follow-up`, with a title, a priority of their own and the finding, prefilled from the record.

A flag is this console's note about a run, kept in the console's store (`follow-ups/<run key>.json`), never in the
run's record: onetrace's decision record (`onetrace-decision/0.1`) has the verdicts accepted, rejected and reversed and
no other, and onetrace-verify reads every file of a run's `decisions/` as a record, so a flag kept there would either
fail the run's check or change the decision in force. A flag is signed when created, with the key the Settings card
shows (the decision's key), and checked when read; with no key, no flag is made. Closing one adds a signed entry;
nothing is edited.

The store is P12's runs, delivered as the console takes them, with the good run compared with the misread one.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import replace
from html import unescape
from pathlib import Path

import pytest

from tests.http_limits import limit
from tests.test_roles_enforcement import roles_enabled  # noqa: F401 - a fixture, requested by name

GOOD, MISREAD = "pzz-66-invoice-agent-good", "pzz-67-invoice-agent-misread"


@pytest.fixture(scope="module")
def p12(tmp_path_factory):
    """P12's runs, recorded and delivered, and the good run compared with the misread one."""
    from onetrace_console import demo_store
    from onetrace_console.compare import compare
    from onetrace_console.config import Config
    from onetrace_console.demo_store import onedoor_demo
    from onetrace_console.folder_load import deliver_one
    from onetrace_console.store import Store
    from tests.test_checks import _require_installed

    _require_installed()
    root = tmp_path_factory.mktemp("follow-up")
    runs = root / "runs"
    runs.mkdir()
    issuer = onedoor_demo.Issuer()
    specs = [s for s in demo_store.runs() if s.pipeline == "p12"]
    for spec in specs:
        demo_store._record(spec, runs / spec.folder, issuer)
    issuer.write_beside(runs)
    store = Store(root / "store")
    config = Config(sign_in={**Config().sign_in, "enabled": False})
    held = {}
    for spec in specs:
        got = deliver_one(runs / spec.folder, store, config)
        assert got.run is not None, got.refused
        held[spec.folder] = got.run
    compare(held[GOOD], held[MISREAD], store)
    return store, held


@pytest.fixture
def fresh(p12, tmp_path):
    """A copy of the store, its flags this test's own."""
    from onetrace_console.store import Store

    store, held = p12
    shutil.copytree(store.root, tmp_path / "store")
    copy = Store(tmp_path / "store")
    _own_key(copy)
    return copy, held


def _own_key(store):
    """An own Ed25519 key on the store's Settings card (`decisions.KEY_FILE`); its key id."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from onetrace_verify.signatures import key_id_of

    from onetrace_console import decisions

    key = Ed25519PrivateKey.generate()
    (store.root / decisions.KEY_FILE).write_bytes(
        key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    )
    return key_id_of(key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw))


def _tree(root) -> dict:
    """Every file under `root` but the flags' folder, by its path, with its bytes' digest."""
    from onetrace_console import follow_up

    return {
        str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file() and p.relative_to(root).parts[0] != follow_up.FOLDER
    }


# ------------------------------------------------------------------------------------------------- what a flag is


def test_a_flag_is_not_one_of_the_decision_record_s_verdicts(examined):
    """The format's verdicts are accepted, rejected and reversed; a record with any other, or with a member it doesn't
    name, does not read as one. So a flag is the console's own record, kept apart."""
    from onetrace_verify import decision_records as dr

    from onetrace_console import follow_up

    assert dr.VERDICTS == ("accepted", "rejected", "reversed")
    assert follow_up.KIND not in dr.VERDICTS
    assert any("unknown member" in p for p in dr.record_problems({"format": dr.FORMAT, "priority": "high"}))
    assert follow_up.FORMAT == "onetrace-console-follow-up/1" and follow_up.FOLDER == "follow-ups"
    examined(3, "verdicts")


def test_flagging_writes_the_console_s_record_and_nothing_of_the_run_s(fresh, examined):
    from onetrace_console import follow_up

    store, held = fresh
    run = held[MISREAD]
    before = _tree(store.root)
    flag = follow_up.add(
        store,
        run,
        {"title": "Proposed 100 times the invoice", "priority": "high", "note": "Read 40.00 as 4,000.00"},
        by="ana",
    )
    assert _tree(store.root) == before, "a flag changes no file of the run's, the store's index or a comparison's"
    assert not list(store.root.rglob("decisions")), "no decisions folder anywhere: a flag is not a decision record"
    doc = json.loads((store.root / follow_up.FOLDER / f"{run.key}.json").read_text(encoding="utf-8"))
    assert doc["format"] == follow_up.FORMAT and doc["run"] == run.key
    [entry] = doc["entries"]
    assert {k: entry[k] for k in ("n", "kind", "title", "priority", "note", "by")} == {
        "n": 1,
        "kind": "flag",
        "title": "Proposed 100 times the invoice",
        "priority": "high",
        "note": "Read 40.00 as 4,000.00",
        "by": "ana",
    }
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", entry["at"])
    assert entry["against"] == held[GOOD].key, "the run it was compared with when flagged"
    assert flag.open and flag.n == 1
    examined(1, "flag")


def test_closing_adds_an_entry_and_edits_none(fresh, examined):
    from onetrace_console import follow_up

    store, held = fresh
    run = held[MISREAD]
    follow_up.add(store, run, {"title": "One", "priority": "low", "note": ""}, by="ana")
    follow_up.add(store, run, {"title": "Two", "priority": "medium", "note": ""}, by="ben")
    path = store.root / follow_up.FOLDER / f"{run.key}.json"
    first = json.loads(path.read_text(encoding="utf-8"))["entries"]
    assert follow_up.open_count(store) == 2
    follow_up.close(store, run, 1, "Seen to", by="ben")
    entries = json.loads(path.read_text(encoding="utf-8"))["entries"]
    assert entries[:2] == first, "the flags as made, unchanged"
    assert {k: entries[2][k] for k in ("n", "kind", "closes", "note", "by")} == {
        "n": 3,
        "kind": "closed",
        "closes": 1,
        "note": "Seen to",
        "by": "ben",
    }
    flags = follow_up.flags(store, run.key)
    assert [(f.title, f.open, f.closed_by) for f in flags] == [("One", False, "ben"), ("Two", True, None)]
    assert follow_up.open_count(store) == 1 and [f.title for f in follow_up.open_flags(store)] == ["Two"]
    with pytest.raises(follow_up.Refused, match="closed already"):
        follow_up.close(store, run, 1, "", by="ben")
    with pytest.raises(follow_up.Refused, match="no follow-up"):
        follow_up.close(store, run, 9, "", by="ben")
    examined(3, "entries")


def test_each_entry_is_signed_with_the_settings_card_s_key_and_checked_when_read(fresh, examined):
    import base64

    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    from onetrace_verify.canonicalize import canonicalize

    from onetrace_console import decisions, follow_up

    store, held = fresh
    run = held[MISREAD]
    want = decisions.signing_key(store).key_id
    follow_up.add(store, run, {"title": "One", "priority": "low", "note": ""}, by="ana")
    follow_up.close(store, run, 1, "Seen to", by="ana")
    path = store.root / follow_up.FOLDER / f"{run.key}.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    prev = "-"
    for entry in doc["entries"]:
        sig = entry["signature"]
        assert sig["alg"] == "ed25519" and sig["key_id"] == want
        assert entry["prev"] == prev
        #: Its whole numbers as decimal strings: the canonical form takes no number.
        body = {k: (str(v) if isinstance(v, int) else v) for k, v in entry.items() if k != "signature"}
        message = (follow_up.FORMAT + ":").encode() + canonicalize({"format": follow_up.FORMAT, "run": run.key, **body})
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(sig["public_key"])).verify(
            base64.b64decode(sig["value"]), message
        )
        prev = "sha256:" + hashlib.sha256(message).hexdigest()
    [flag] = follow_up.flags(store, run.key)
    assert flag.sound and flag.key_id == want and flag.signed_with == "Your key" and not flag.open
    # An entry edited after it was signed reads unsound, and a closing that doesn't read sound closes nothing.
    doc["entries"][0]["title"] = "Two"
    doc["entries"][1]["note"] = "Edited"
    path.write_text(json.dumps(doc), encoding="utf-8")
    [flag] = follow_up.flags(store, run.key)
    assert not flag.sound and flag.problem and flag.open
    assert follow_up.open_count(store) == 0, "an unsound flag is not counted"
    examined(2, "signed entries")


def test_with_no_signing_key_no_flag_is_made(p12, tmp_path, examined):
    from onetrace_console import decisions, follow_up
    from onetrace_console.store import Store

    store, held = p12
    shutil.copytree(store.root, tmp_path / "store")
    store = Store(tmp_path / "store")
    assert decisions.signing_key(store) is None
    with pytest.raises(follow_up.Refused, match="no signing key"):
        follow_up.add(store, held[MISREAD], {"title": "t", "priority": "low", "note": ""}, by="ana")
    assert not (store.root / follow_up.FOLDER).exists()
    examined(1, "store with no key")


@pytest.mark.parametrize(
    "form, refused",
    [
        ({"title": "", "priority": "low", "note": ""}, "a title"),
        ({"title": "x" * 201, "priority": "low", "note": ""}, "at most 200"),
        ({"title": "two\nlines", "priority": "low", "note": ""}, "one line"),
        ({"title": "t", "priority": "urgent", "note": ""}, "Low, Medium or High"),
        ({"title": "t", "priority": "low", "note": "n" * 2001}, "at most 2,000"),
    ],
)
def test_a_flag_that_can_t_be_made_is_refused_and_nothing_is_written(fresh, form, refused, examined):
    from onetrace_console import follow_up

    store, held = fresh
    with pytest.raises(follow_up.Refused, match=refused):
        follow_up.add(store, held[MISREAD], form, by="ana")
    assert not (store.root / follow_up.FOLDER).exists()
    examined(1, "form")


def test_every_flag_skips_what_can_t_be_read_and_runs_the_store_doesn_t_hold(fresh, examined):
    from onetrace_console import follow_up

    store, held = fresh
    follow_up.add(store, held[MISREAD], {"title": "Mine", "priority": "medium", "note": ""}, by="ana")
    folder = store.root / follow_up.FOLDER
    (folder / ("b" * 64 + ".json")).write_text(
        json.dumps(
            {
                "format": follow_up.FORMAT,
                "run": "b" * 64,
                "entries": [
                    {
                        "n": 1,
                        "kind": "flag",
                        "title": "Not here",
                        "priority": "low",
                        "note": "",
                        "against": None,
                        "by": "x",
                        "at": "2026-12-01T00:00:00Z",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    (folder / (held[GOOD].key + ".json")).write_text("{not json", encoding="utf-8")
    assert [f.title for f in follow_up.every_flag(store)] == ["Mine"]
    assert follow_up.open_count(store) == 1
    examined(3, "files")


def test_the_form_is_prefilled_from_the_record(fresh, examined):
    """The finding says what the run's page says: the comparison it names and its headline, and the record's own
    state. The title is the finding's headline, read from the record's values: before the noise fields are set aside,
    the first differing field as recorded; after, what the step proposed against what the run read."""
    from onetrace_console import follow_up
    from onetrace_console.demo_store import invoice_agent

    store, held = fresh
    with store.reading():
        title, note, against = follow_up.prefill(held[MISREAD], store)
    assert against is not None and against.key == held[GOOD].key
    assert title == (
        f"P1 at read_invoice: read_at {invoice_agent.READ_AT['misread']} in this run, "
        f"{invoice_agent.READ_AT['good']} in the baseline"
    )
    assert f"Compared with {GOOD}: " in note
    assert "Records agree" in note
    assert "noise fields set aside" not in note, "nothing is marked noise yet"
    from onetrace_console import noise
    from onetrace_console.overview import pipelines

    [pipeline] = pipelines(store)
    noise.add(store, pipeline, "read_invoice", "read_at")
    with store.reading():
        title, note, _against = follow_up.prefill(held[MISREAD], store)
    assert "With the noise fields set aside, the first difference that matters is at propose_payment." in note
    assert title == "P1 proposed 4,000.00 EUR for a 40.00 EUR invoice", "off the demo's build: the pipeline's label"
    examined(3, "fields")


HEADLINE = "Invoice agent proposed 4,000.00 EUR for a 40.00 EUR invoice"


def _title_input(html: str) -> str:
    m = re.search(r'<input type="text" name="title" value="([^"]*)"', html)
    assert m is not None, "the title's input"
    return unescape(m.group(1))


def test_pzz_67_s_page_prefills_the_finding_s_headline(served, monkeypatch, examined):
    """On the demo's own build, its noise fields set aside as the demo marks them, the Title reads as the mockup's:
    the pipeline's name, the step's verb, this run's proposal with its unit, and the invoice the run read."""
    from onetrace_console import demo_store, frame

    base, store, held, _log = served
    assert demo_store.mark_noise(store) == ["P1"]
    monkeypatch.setattr(frame, "is_demo_build", lambda store: True)
    status, html = _get(f"{base}/runs/{held[MISREAD].key}/follow-up")
    assert status == 200, html[:300]
    assert _title_input(html) == HEADLINE
    examined(1, "page")


def _offer_run(folder, run_id: str, claim: str, offered: str):
    """A two-step run of another pipeline: `read_claim` reads a claim of `claim`, `offer_refund` offers `offered`."""
    from onetrace.emit import Instrument, Recorder

    out = folder / run_id
    rec = Recorder(
        str(out),
        run_id=run_id,
        declared_stages=["read_claim", "offer_refund"],
        manifest=Path(__file__),
        policy="fail-closed",
        anchor_reason="a test",
    )

    def read_claim(ctx):
        ctx.read_memory(claim.encode(), "text/plain", name="claim", trust_class="externally-sourced")
        return ctx.write_json("claim.json", {"number": "C-17", "amount": claim})

    def offer_refund(ctx, got):
        ctx.read_receipt("read_claim")
        return ctx.write_json("offer.json", {"claim": "C-17", "refund_usd": offered})

    got = rec.run_node("read_claim", None, Instrument("claim-reader", "reader", "1.0.0", {}), read_claim)
    rec.run_node("offer_refund", None, Instrument("refund-offer", "model", "1.0.0", {}), offer_refund, got)
    rec.close()
    return out


def test_another_run_gets_its_own_headline_from_its_own_values(fresh, tmp_path, examined):
    """A run of another pipeline, with other values, steps and unit: its title is read from its own record."""
    from onetrace_console import follow_up
    from onetrace_console.compare import compare
    from onetrace_console.config import Config
    from onetrace_console.folder_load import deliver_one

    store, _held = fresh
    config = Config(sign_in={**Config().sign_in, "enabled": False})
    runs = {}
    for run_id, offered in (("refund-1-good", "80.00"), ("refund-2-tenfold", "800.00")):
        got = deliver_one(_offer_run(tmp_path / "runs", run_id, "80.00 USD", offered), store, config)
        assert got.run is not None, got.refused
        runs[run_id] = got.run
    compare(runs["refund-1-good"], runs["refund-2-tenfold"], store)
    with store.reading():
        title, _note, against = follow_up.prefill(runs["refund-2-tenfold"], store)
    assert against is not None and against.key == runs["refund-1-good"].key
    assert title == "P2 offered 800.00 USD for an 80.00 USD claim"
    assert title != HEADLINE
    examined(1, "run")


def test_a_run_whose_record_lacks_the_values_gets_what_it_has(fresh, examined):
    """With no field whose unit the run's input names, the title is the first differing field as recorded (above);
    with no comparison at all, the run's name."""
    from onetrace_console import follow_up

    store, held = fresh
    lone = held["pzz-68-invoice-agent-fingerprint-changed"]
    with store.reading():
        title, note, against = follow_up.prefill(lone, store)
    assert against is None
    assert title == "pzz-68-invoice-agent-fingerprint-changed"
    examined(1, "run")


# ------------------------------------------------------------------------------------------------- the page, served


def _post(url: str, fields: dict) -> tuple[int, str]:
    req = urllib.request.Request(url, data=urllib.parse.urlencode(fields).encode(), method="POST")
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    try:
        with urllib.request.urlopen(req, timeout=limit(30)) as r:
            return r.status, r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def _get(url: str) -> tuple[int, str]:
    try:
        with urllib.request.urlopen(url, timeout=limit(30)) as r:
            return r.status, r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


@pytest.fixture
def served(server, p12, monkeypatch, tmp_path):
    """The console, serving a copy of P12's store, with the audit log on."""
    from onetrace_console.audit import Audit, AuditLog
    from onetrace_console.serve import Handler
    from onetrace_console.store import Store

    base, root = server
    store, held = p12
    shutil.copytree(store.root, root / "copy")
    monkeypatch.setattr(Handler, "store", Store(root / "copy"))
    _own_key(Handler.store)
    log = AuditLog(tmp_path / "audit_log", head_location=tmp_path / "heads.jsonl")
    monkeypatch.setattr(Handler, "audit", Audit(log))
    return base, Handler.store, held, log


def _text(html: str) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", html)))


def test_the_page_draws_the_form_in_the_mockup_s_words(served, examined):
    from onetrace_console import decisions, follow_up

    base, store, held, _log = served
    status, html = _get(f"{base}/runs/{held[MISREAD].key}/follow-up")
    assert status == 200, html[:300]
    text = _text(html)
    assert f"Flag {MISREAD} for follow-up" in text
    for words in (
        "Title",
        "Priority",
        "your priority, not the verifier's",
        "Low",
        "Medium",
        "High",
        "Finding (from the record)",
        follow_up.KEPT_APART,
        follow_up.KEY_OWN.format(key_id=decisions.signing_key(store).key_id),
        "Sign and flag",
    ):
        assert words in text, words
    assert 'action="/follow-up"' in html
    assert re.search(r'<input type="radio" name="priority" value="medium" checked', html), "Medium, as drawn"
    assert f"Compared with {GOOD}: " in unescape(html), "the finding, prefilled"
    assert follow_up.NONE_YET in text
    examined(1, "page")


def test_a_flag_made_on_the_page_is_drawn_on_it_and_is_an_audit_entry(served, examined):
    from onetrace_console import follow_up

    base, store, held, log = served
    key = held[MISREAD].key
    status, html = _post(
        base + "/follow-up",
        {
            "run": key,
            "action": "flag",
            "title": "Proposed 4,000.00 for a 40.00 invoice",
            "priority": "high",
            "note": "First difference at propose_payment.",
        },
    )
    assert status == 200, html[:300]
    text = _text(html)
    assert follow_up.FLAGGED in text
    assert "Proposed 4,000.00 for a 40.00 invoice" in text and "High" in text and "Open" in text
    assert follow_up.NO_SIGN_IN in text, "who flagged: with sign-in off, the console says so"
    from onetrace_console import decisions

    key_id = decisions.signing_key(store).key_id
    assert follow_up.SIGNED_WITH.format(key="Your key", key_id=key_id) in text, "which key signed it"
    assert [f.title for f in follow_up.flags(store, key)] == ["Proposed 4,000.00 for a 40.00 invoice"]
    [entry] = [e for e in log.entries() if e["event"] == "follow_up.flagged"]
    assert entry["object"] == key and entry["detail"] == {"priority": "high", "n": 1}
    status, html = _post(base + "/follow-up", {"run": key, "action": "close", "n": "1", "note": "Seen to"})
    assert status == 200 and follow_up.CLOSED_SAID.format(n=1) in _text(html)
    assert follow_up.open_count(store) == 0
    assert [e["event"] for e in log.entries() if e["event"].startswith("follow_up.")] == [
        "follow_up.flagged",
        "follow_up.closed",
    ]
    examined(2, "presses")


TYPED = "Mallory, typed into the form"


def test_who_flagged_is_the_signed_in_account_never_a_name_typed_into_the_form(served, roles_enabled, examined):
    """With sign-in on, the flag and its audit entry name the account the session is signed in as. A name sent in
    the form, under any field that could carry one, is not taken."""
    from onetrace_console import follow_up
    from tests.test_roles_enforcement import _sign_in

    base, store, held, log = served
    session, csrf = _sign_in(base)
    assert session and csrf, "signed in as alice"
    key = held[MISREAD].key
    fields = {
        "run": key,
        "action": "flag",
        "title": "Proposed 4,000.00 for a 40.00 invoice",
        "priority": "high",
        "csrf_token": csrf,
        **{name: TYPED for name in ("by", "who", "name", "user", "flagged_by", "author")},
    }
    req = urllib.request.Request(base + "/follow-up", data=urllib.parse.urlencode(fields).encode(), method="POST")
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    req.add_header("Cookie", f"onetrace_session={session}; onetrace_csrf={csrf}")
    req.add_header("X-CSRF-Token", csrf)
    with urllib.request.urlopen(req, timeout=limit(30)) as r:
        status, html = r.status, r.read().decode("utf-8")
    examined(1, "a signed-in press with a typed name")
    assert status == 200, html[:300]
    [flag] = follow_up.flags(store, key)
    assert flag.by == "alice", flag.by
    assert follow_up.BY.format(by="alice", at=flag.at) in _text(html)
    [entry] = [e for e in log.entries() if e["event"] == "follow_up.flagged"]
    assert entry["actor"] == "alice", entry
    kept = "".join(p.read_text(encoding="utf-8") for p in (store.root / follow_up.FOLDER).rglob("*") if p.is_file())
    logged = "".join(p.read_text(encoding="utf-8") for p in log.root.glob("*.jsonl"))
    assert TYPED not in kept and TYPED not in logged and TYPED not in html


def test_a_refused_flag_says_why_and_writes_nothing(served, examined):
    from onetrace_console import follow_up

    base, store, held, log = served
    key = held[MISREAD].key
    status, html = _post(base + "/follow-up", {"run": key, "action": "flag", "title": "", "priority": "low"})
    assert status == 400 and "a title" in _text(html)
    assert follow_up.flags(store, key) == [] and not [e for e in log.entries() if e["event"].startswith("follow_up.")]
    status, _ = _post(base + "/follow-up", {"run": "c" * 64, "action": "flag", "title": "t", "priority": "low"})
    assert status == 404
    examined(2, "refused presses")


def test_a_public_console_draws_the_flags_and_takes_no_press(served, monkeypatch, examined):
    from onetrace_console import follow_up
    from onetrace_console.serve import Handler

    base, store, held, _log = served
    key = held[MISREAD].key
    follow_up.add(store, held[MISREAD], {"title": "Kept", "priority": "low", "note": ""}, by="ana")
    monkeypatch.setattr(Handler, "config", replace(Handler.config, public=True))
    status, html = _get(f"{base}/runs/{key}/follow-up")
    assert status == 200 and "Kept" in html and "<form" not in html.split('data-page="follow-up"', 1)[1]
    assert follow_up.PUBLIC in _text(html)
    status, _ = _post(base + "/follow-up", {"run": key, "action": "flag", "title": "t", "priority": "low"})
    assert status == 403
    assert len(follow_up.flags(store, key)) == 1
    examined(1, "public console")
