"""An exported run page shows its decisions as the console serving the source store shows them.

Which key may decide is the source console's: the store's own key (`decisions.KEY_FILE`), or the demo key on the
demo's own build (`frame.is_demo_build`). The export renders from a scratch folder elsewhere, which is not the demo's
build and holds no private key, so it takes that trust from the source store when it is made.

1. From the demo's own build, a decision signed with the demo key on a listed run: the exported run page draws it in
   force with the demo key's chip, its panel and trail step the same as the served page's.
2. From a store with its own key, not the demo's build: the same, by "your key".
3. A sound decision by a key the source console does not trust stays untrusted in the export, as it is served.
4. No private key's bytes in any exported file, nor in the folder the export renders from.
"""

from __future__ import annotations

import base64
import html
import re
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

from onetrace_console import decisions, signed

MISREAD = "pzz-67-invoice-agent-misread"
AT = "2026-12-04T18:00:00Z"


def _text(part: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", part))).strip()


@pytest.fixture(scope="module")
def demo(shared_demo, tmp_path_factory):
    """A copy of the built demo (its data folder is `folder/store`), and the misread run in it."""
    from onetrace_console.store import Store
    from tests.conftest import demo_copy

    folder = demo_copy(shared_demo, tmp_path_factory.mktemp("export-trust") / "demo")
    store = Store(folder / "store" / "store")
    run = next(r for r in store.runs() if r.run_id == MISREAD)
    return SimpleNamespace(
        data=folder / "store", store=store, run=run, work=tmp_path_factory.mktemp("export-trust-work")
    )


@pytest.fixture(scope="module")
def own(demo, tmp_path_factory):
    """The demo's data folder copied where it is not the demo's own build, with its own Ed25519 key."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from onetrace_console import frame
    from onetrace_console.store import Store

    data = tmp_path_factory.mktemp("export-trust-own") / "plain" / "data"
    shutil.copytree(demo.data, data, symlinks=True)
    store = Store(data / "store")
    assert not frame.is_demo_build(store)
    pem = Ed25519PrivateKey.generate().private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    (store.root / decisions.KEY_FILE).write_bytes(pem)
    run = next(r for r in store.runs() if r.run_id == MISREAD)
    return SimpleNamespace(
        data=data, store=store, run=run, pem=pem, work=tmp_path_factory.mktemp("export-trust-own-work")
    )


def _clear(b) -> None:
    """The run's kept decisions set aside, so each test starts with none."""
    kept = b.store.kept_path(decisions.FOLDER, b.run.key, kind="run")
    if kept.exists():
        shutil.move(str(kept), str(b.work / f"set-aside-{len(list(b.work.iterdir()))}"))


def _served(b) -> str:
    from onetrace_console.pages import render_execution

    return render_execution(b.run, b.store, generated_at=AT).pages[signed.PAGE]


def _export(b, tmp_path: Path) -> tuple[Path, dict[str, str]]:
    from onetrace_console.export_static import export

    out = tmp_path / "out"
    return out, export(b.data, [b.run.key], out)


def _exported(out: Path, b) -> str:
    return (out / "runs" / b.run.key / signed.PAGE).read_text(encoding="utf-8")


def _drawn(page: str) -> dict:
    """What the Signed panel and the trail's fourth step say: the panel's state and record, its key's chip, its line,
    every line under it, and the step's words. The link to the next run is left out: an export lists its own runs."""
    m = re.search(r'<section class="signed-decision"[^>]*>(.*?)</section>', page, re.S)
    assert m, "no Signed panel"
    head = m.group(0)[: m.group(0).index(">") + 1]
    first = re.search(r"<p>(.*?) <strong>(.*?)</strong></p>", m.group(1), re.S)
    assert first, "no panel line"
    nav = re.search(r'<nav class="trail" data-section="trail"[^>]*>(.*?)</nav>', page, re.S)
    assert nav, "no trail"
    step = re.search(r'<li data-trail-step="4"[^>]*>(.*?)</li>', nav.group(1), re.S)
    assert step, "no fourth step"
    said = re.search(rf'<a href="{re.escape(signed.PAGE)}#{signed.SECTION}">(.*?)</a>', step.group(1), re.S)
    return {
        "state": re.search(r'data-state="([^"]*)"', head).group(1),  # type: ignore[union-attr]
        "record": re.search(r'data-record="([^"]*)"', head).group(1),  # type: ignore[union-attr]
        "chip": first.group(1),
        "line": _text(first.group(2)),
        "under": [_text(p) for p in re.findall(r'<p class="sub"[^>]*>(.*?)</p>', m.group(1), re.S)],
        "step": _text(said.group(1)) if said else "",
    }


def _chip(slug: str) -> str:
    from onetrace_console import chips

    return chips.chip(next(c for c in chips.CHIPS + chips.LADDER if c.slug == slug))


def _secrets(*pems: bytes) -> list[bytes]:
    """Every form of a private key that could sign: the PEMs given and the demo keys' own, their raw bytes, hex and
    base64, and the PEM marker itself."""
    from cryptography.hazmat.primitives import serialization

    from onetrace_console.demo_store import keys

    out = [b"PRIVATE KEY"]
    privates = [serialization.load_pem_private_key(p, password=None) for p in pems]
    privates += [keys._private(keys.TRUSTED_SEED), keys._private(keys.UNTRUSTED_SEED)]
    for private in privates:
        raw = private.private_bytes(  # type: ignore[union-attr]
            serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption()
        )
        der = private.private_bytes(  # type: ignore[union-attr]
            serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        )
        out += [raw, raw.hex().encode(), base64.b64encode(raw), base64.b64encode(der)]
    out += [p.strip() for p in pems]
    return out


def _no_secret(out: Path, files, secrets: list[bytes]) -> int:
    for rel in files:
        data = (out / rel).read_bytes()
        for secret in secrets:
            assert secret not in data, rel
    return len(files)


def test_a_demo_key_decision_on_the_demo_s_build_exports_in_force_as_served(demo, tmp_path, examined):
    _clear(demo)
    made = decisions.decide(demo.store, demo.run, decisions.CLOSE_OUT, decided_by="you")
    served = _drawn(_served(demo))
    assert served["state"] == signed.IN_FORCE_STATE and served["chip"] == _chip("demo-key")
    out, files = _export(demo, tmp_path)
    exported = _drawn(_exported(out, demo))
    examined(2, "run pages, served and exported")
    assert exported == served
    assert exported["record"] == str(made.n) and f"· {signed.DEMO_KEY} ·" in exported["line"]
    assert signed.NONE_IN_FORCE not in exported["under"] and exported["step"].endswith(f"· {signed.DEMO_KEY}")
    examined(_no_secret(out, files, _secrets()), "exported files read for a private key")


def test_a_store_s_own_key_decision_exports_in_force_as_served(own, tmp_path, examined):
    _clear(own)
    decisions.decide(own.store, own.run, decisions.CLOSE_OUT, decided_by="ana")
    served = _drawn(_served(own))
    assert served["state"] == signed.IN_FORCE_STATE and "· your key ·" in served["line"]
    out, files = _export(own, tmp_path)
    exported = _drawn(_exported(out, own))
    examined(2, "run pages, served and exported")
    assert exported == served
    examined(_no_secret(out, files, _secrets(own.pem)), "exported files read for a private key")


def test_a_key_the_source_console_does_not_trust_stays_untrusted_in_the_export(demo, tmp_path, examined):
    from onetrace_console.demo_store import keys
    from tests.test_signed_panel import _decide, _keep

    _clear(demo)
    _keep(demo, _decide(demo, "untrusted", (keys.UNTRUSTED_SEED, "accepted", {"reason": "ok"})))
    served = _drawn(_served(demo))
    assert served["state"] == signed.UNTRUSTED_STATE and served["chip"] == _chip("key-not-trusted")
    out, files = _export(demo, tmp_path)
    exported = _drawn(_exported(out, demo))
    examined(2, "run pages, served and exported")
    assert exported == served
    assert signed.NONE_IN_FORCE in exported["under"]
    examined(_no_secret(out, files, _secrets()), "exported files read for a private key")


def test_the_demo_key_decides_nothing_in_an_export_from_a_store_that_is_not_the_demo_s_build(own, tmp_path, examined):
    """The demo key is trusted on the demo's own build only: from a store that is not, the export does not trust it
    either, as that store's console does not."""
    from onetrace_console.demo_store import keys
    from tests.test_signed_panel import _decide, _keep

    _clear(own)
    _keep(own, _decide(own, "demo-off-build", (keys.TRUSTED_SEED, "accepted", {"reason": "ok"})))
    served = _drawn(_served(own))
    assert served["state"] == signed.UNTRUSTED_STATE
    out, _files = _export(own, tmp_path)
    examined(2, "run pages, served and exported")
    assert _drawn(_exported(out, own)) == served


def test_the_folder_the_export_renders_from_holds_no_private_key(own, tmp_path, monkeypatch, examined):
    """The store's own key is read in the source store to say which key is trusted; it is not copied into the export's
    scratch folder, where nothing needs to sign."""
    from onetrace_console import export_static

    _clear(own)
    decisions.decide(own.store, own.run, decisions.CLOSE_OUT, decided_by="ana")
    real, seen, secrets = export_static._scratch, [], _secrets(own.pem)

    def scratch(source, keys, into):
        store = real(source, keys, into)
        #: Read while it is there: the export removes its scratch folder when it is done.
        for path in (p for p in Path(into).rglob("*") if p.is_file()):
            data = path.read_bytes()
            seen.append((path, path.name == decisions.KEY_FILE or any(s in data for s in secrets)))
        return store

    monkeypatch.setattr(export_static, "_scratch", scratch)
    out, files = _export(own, tmp_path)
    examined(len(seen), "files in the export's scratch folder")
    assert [path for path, holds in seen if holds] == []
    assert _drawn(_exported(out, own))["state"] == signed.IN_FORCE_STATE
