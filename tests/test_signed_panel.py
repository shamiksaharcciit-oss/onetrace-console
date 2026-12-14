"""Signed, the panel at the top of a run's page once a decision is made on it, and the trail's fourth step.

1. A decision record (onetrace-decision/0.1, made here by onetrace's own writer, `onetrace.decision_record.decide`)
   kept beside the demo's misread run: the run's page opens with the panel straight under the trail -- the verdict,
   who decided, the key's chip and name, when, the reason, the rule that nothing is edited, and the next run that
   needs attention -- and the trail's fourth step says the decision in force, linked to the panel.
2. A sound record by a key this console does not trust says so, is not in force, and the step says none is.
3. Sabotage: a record changed after it was signed is drawn as contradicting its record, naming the failed row.
4. A reversal is the last decision in force; records the run was received with are read as kept ones are; on a console
   that is not the demo's own build the demo key decides nothing.
5. The console's own decision, made by Decide's press and signed with the key the Settings card shows, reads in force:
   with the store's own key on a console that is not the demo's build, as with the demo key on the demo's.
6. With no record: no panel, and the step is the way to the run's Decide page; a sealed page's step says no decision.
7. The next run is the one after this in the Overview's attention order (planted).
"""

from __future__ import annotations

import html
import json
import os
import re
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from onetrace_console import decisions, signed

MISREAD = "pzz-67-invoice-agent-misread"
AT = "2026-12-04T18:00:00Z"


def _text(part: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", part))).strip()


@pytest.fixture(scope="module")
def built(shared_demo, tmp_path_factory):
    """A copy of the built demo, the misread run in it, and a folder to make records in."""
    from onetrace_console.store import Store
    from tests.conftest import demo_copy

    folder = demo_copy(shared_demo, tmp_path_factory.mktemp("signed") / "demo")
    store = Store(folder / "store" / "store")
    run = next(r for r in store.runs() if r.run_id == MISREAD)
    return SimpleNamespace(store=store, run=run, work=tmp_path_factory.mktemp("signed-work"))


def _key(work: Path, seed: str) -> str:
    from cryptography.hazmat.primitives import serialization

    from onetrace_console.demo_store import keys

    path = work / f"key-{keys.key_id(seed)[7:19]}.pem"
    if not path.exists():
        pem = keys._private(seed).private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        )
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(pem)
    return str(path)


def _decide(b, name: str, *made) -> dict[str, bytes]:
    """Each of `made` ((seed, verdict, kwargs)) recorded in turn on a fresh copy of the run by onetrace's own writer;
    the records by file name."""
    from onetrace.decision_record import decide

    from onetrace_console.checks import materialise

    run_dir = materialise(b.run, b.store, b.work / name)
    for seed, verdict, kw in made:
        decide(run_dir, verdict, key=_key(b.work, seed), decided_by="ana", decided_at=AT, **kw)
    return {p.name: p.read_bytes() for p in sorted((run_dir / "decisions").iterdir())}


def _set_aside(b) -> None:
    import shutil

    kept = b.store.kept_path(decisions.FOLDER, b.run.key, kind="run")
    if kept.exists():
        shutil.move(str(kept), str(b.work / f"set-aside-{len(list(b.work.iterdir()))}"))


def _keep(b, records: dict[str, bytes]) -> None:
    """The records kept beside the run in the store, in place of any kept before."""
    _set_aside(b)
    kept = b.store.kept_path(decisions.FOLDER, b.run.key, kind="run")
    kept.mkdir(parents=True)
    for name, data in records.items():
        (kept / name).write_bytes(data)


def _pages(b) -> dict[str, str]:
    from onetrace_console.pages import render_execution

    return render_execution(b.run, b.store, generated_at=AT).pages


def _step_4(page: str) -> str:
    nav = re.search(r'<nav class="trail" data-section="trail"[^>]*>(.*?)</nav>', page, re.S)
    assert nav, "no trail"
    li = re.search(r'<li data-trail-step="4"[^>]*>(.*?)</li>', nav.group(1), re.S)
    assert li, "no fourth step"
    return li.group(1)


def _panel(page: str) -> str:
    m = re.search(r'<section class="signed-decision".*?</section>', page, re.S)
    assert m, "no Signed panel"
    return m.group(0)


def _demo():
    from onetrace_console.demo_store import keys

    return keys.TRUSTED_SEED


def test_the_run_page_opens_with_the_signed_decision_under_its_trail(built, examined):
    from onetrace_console import chips

    _keep(built, _decide(built, "accepted", (_demo(), "accepted", {"reason": "the deny held; nothing was paid"})))
    page = _pages(built)[signed.PAGE]
    panel = _panel(page)
    examined(1, "run page")
    assert 'data-state="in-force"' in panel and 'id="signed-decision"' in panel
    assert f"Accepted · by ana · demo key · {AT}" in _text(panel)
    demo_key = next(c for c in chips.CHIPS if c.slug == "demo-key")
    assert chips.chip(demo_key) in panel
    assert "Reason: the deny held; nothing was paid" in _text(panel)
    assert signed.SIGNED_LINE in _text(panel)
    assert "data-next-run" in panel and signed.NEXT in html.unescape(panel)
    #: Straight under the trail, above the run's own head.
    assert page.index("</nav>", page.index('<nav class="trail"')) + len("</nav>") == page.index(panel)


def test_the_trail_s_fourth_step_says_the_decision_in_force(built, examined):
    from onetrace_console import trail

    _keep(built, _decide(built, "accepted4", (_demo(), "accepted", {"reason": "ok"})))
    pages = _pages(built)
    unsealed = [n for n in pages if n not in ("answer.html", "case.html", "proof.html")]
    examined(len(unsealed), "pages of the run not sealed")
    for name in unsealed:
        step = _step_4(pages[name])
        assert "Decide" in _text(step), name
        assert "Accepted · demo key" in _text(step), name
        assert f'href="{signed.PAGE}#{signed.SECTION}"' in step, name
        #: The way to decide again is the step's own name.
        assert f'<span class="trail-name"><a href="decide">{trail.STEPS[3]}</a></span>' in step, name


def test_a_record_by_a_key_not_trusted_says_so_and_is_not_in_force(built, examined):
    from onetrace_console import chips
    from onetrace_console.demo_store import keys

    _keep(built, _decide(built, "untrusted", (keys.UNTRUSTED_SEED, "accepted", {"reason": "ok"})))
    pages = _pages(built)
    panel = _panel(pages[signed.PAGE])
    examined(1, "run page")
    assert 'data-state="untrusted"' in panel
    assert chips.chip(next(c for c in chips.LADDER if c.slug == "key-not-trusted")) in panel
    assert signed.UNTRUSTED.format(key_id=keys.key_id(keys.UNTRUSTED_SEED)) in _text(panel)
    assert signed.NONE_IN_FORCE in _text(panel)
    assert "demo key" not in _text(panel)
    assert signed.STEP_4_NOT_IN_FORCE in _text(_step_4(pages[signed.PAGE]))


def test_sabotage_a_record_changed_after_signing_contradicts_its_record(built, examined):
    from onetrace.canonical import canonicalize

    from onetrace_console import chips

    records = _decide(built, "tampered", (_demo(), "rejected", {"reason": "over the limit"}))
    rec = json.loads(records["1.json"])
    rec["verdict"] = "accepted"
    records["1.json"] = canonicalize(rec)
    _keep(built, records)
    pages = _pages(built)
    panel = _panel(pages[signed.PAGE])
    examined(1, "run page")
    assert 'data-state="bad"' in panel
    assert chips.chip(next(c for c in chips.CHIPS if c.slug == "contradicts")) in panel
    assert "This decision record does not hold when checked: decisions/1.json: signature:" in _text(panel)
    assert signed.NONE_IN_FORCE in _text(panel)
    assert signed.STEP_4_NOT_IN_FORCE in _text(_step_4(pages[signed.PAGE]))


def test_a_reversal_is_the_last_decision_in_force(built, examined):
    records = _decide(
        built,
        "reversal",
        (_demo(), "accepted", {"reason": "ok"}),
        (_demo(), "reversed", {"reason": "the amount was wrong", "reverses": 1}),
    )
    _keep(built, records)
    reading = signed.read(built.run, built.store)
    examined(len(reading.made), "records")
    assert [m.state for m in reading.made] == ["in-force", "in-force"]
    assert reading.in_force.n == 2 and reading.in_force.said == "Reversed record 1"
    assert "Reversed record 1 · demo key" in _text(signed.step_4(built.run, built.store, sealed=False))


def test_records_the_run_was_received_with_are_read(built, examined):
    records = _decide(built, "received", (_demo(), "rejected", {"reason": "no", "step": "receipts/04-pay.json"}))
    _set_aside(built)
    run = replace(
        built.run, listing=built.run.listing + tuple((f"decisions/{n}", built.store.put(d)) for n, d in records.items())
    )
    reading = signed.read(run, built.store)
    examined(1, "record received with the run")
    assert reading.in_force is not None and reading.in_force.said == "Step receipts/04-pay.json: rejected"


def test_off_the_demo_s_own_build_the_demo_key_decides_nothing(built, monkeypatch, examined):
    from onetrace_console import frame

    _keep(built, _decide(built, "offdemo", (_demo(), "accepted", {"reason": "ok"})))
    monkeypatch.setattr(frame, "is_demo_build", lambda store: False)
    reading = signed.read(built.run, built.store)
    examined(1, "record")
    assert signed.deciders(built.store) == {}
    assert reading.in_force is None and reading.last.state == "untrusted"


def test_the_console_s_own_decision_with_its_own_key_reads_in_force(built, monkeypatch, examined):
    """Off the demo's build, with an Ed25519 key in the store's folder (the Settings card's own key), Decide's press
    signs with it and the panel and step 4 read the decision in force, by "your key"; the demo key decides nothing."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from onetrace_console import decisions, frame

    monkeypatch.setattr(frame, "is_demo_build", lambda store: False)
    _set_aside(built)
    pem_path = Path(built.store.root) / decisions.KEY_FILE
    assert not pem_path.exists()
    pem_path.write_bytes(
        Ed25519PrivateKey.generate().private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        )
    )
    try:
        decisions.decide(built.store, built.run, decisions.CLOSE_OUT, decided_by="ana")
        page = _pages(built)[signed.PAGE]
    finally:
        import shutil

        shutil.move(str(pem_path), str(built.work / "own-key-set-aside.pem"))
    panel = _panel(page)
    examined(1, "run page")
    assert 'data-state="in-force"' in panel
    assert "Accepted · by ana · your key · " in _text(panel)
    assert "Accepted · your key" in _text(_step_4(page))


def test_the_demo_build_s_own_press_reads_in_force(built, examined):
    from onetrace_console import decisions

    _set_aside(built)
    made = decisions.decide(built.store, built.run, decisions.CLOSE_OUT, decided_by="you")
    page = _pages(built)[signed.PAGE]
    examined(1, "run page")
    assert made.n == 1
    assert 'data-state="in-force"' in _panel(page)
    assert "Accepted · demo key" in _text(_step_4(page))


def test_with_no_record_there_is_no_panel_and_the_step_leads_to_decide(shared_demo, examined):
    from onetrace_console import trail
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    run = next(r for r in store.runs() if r.run_id == MISREAD)
    pages = folder / "store" / "pages" / "runs" / run.key
    compared = (pages / signed.PAGE).read_text("utf-8")
    examined(2, "pages")
    assert 'class="signed-decision"' not in compared
    go = f'<a href="decide">{trail.DECIDE}</a>'
    assert go in _step_4(compared) and f"#{signed.SECTION}" not in _step_4(compared)
    sealed = (pages / "case.html").read_text("utf-8")
    assert go in _step_4(sealed) and f"#{signed.SECTION}" not in _step_4(sealed)


# --- the next run, in the Overview's attention order (planted) --------------------------------------------------------


def _runs(*names):
    return [SimpleNamespace(key=f"{i:064x}", run_id=n) for i, n in enumerate(names, start=1)]


@pytest.fixture
def order(monkeypatch):
    from onetrace_console import overview

    runs = _runs("pzz-67", "pzz-68", "p9-48")
    monkeypatch.setattr(overview, "needs_attention", lambda store: [("contradicts", r) for r in runs])
    return runs


def _reading(**kw):
    base = dict(n=1, said="Accepted", reason="", by="ana", key="demo key", key_id="sha256:" + "0" * 64, at=AT)
    made = signed.Made(**{**base, "state": "in-force", **kw})
    return signed.Reading(made=(made,), in_force=made if made.state == "in-force" else None)


def test_the_next_run_is_the_one_after_this_in_attention_order(order, examined):
    nxt = [signed.next_run(r, None) for r in order]
    examined(len(nxt), "runs in attention order")
    assert [r.run_id for r in nxt] == ["pzz-68", "p9-48", "pzz-67"]
    drawn = signed.panel(_reading(), order[1], store=None)
    assert f'href="../{order[2].key}/compared.html" data-next-run>{html.escape(signed.NEXT)}</a>' in drawn


def test_a_run_not_in_the_attention_order_leads_to_its_first(order, examined):
    outside = SimpleNamespace(key="f" * 64, run_id="p1-01")
    examined(1, "run outside the order")
    assert signed.next_run(outside, None).run_id == "pzz-67"


def test_with_no_other_run_needing_attention_there_is_no_link(monkeypatch, examined):
    from onetrace_console import overview

    only = _runs("pzz-67")
    monkeypatch.setattr(overview, "needs_attention", lambda store: [("contradicts", only[0])])
    examined(1, "panel")
    assert "data-next-run" not in signed.panel(_reading(), only[0], store=None)
