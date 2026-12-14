"""1.1's known issue: a static export showed signed runs as "Signed, key not trusted" even where the console trusts the
key. The export draws its pages through the console's start, with no trust file; the start checks again every run
whose stored check ran with another trust file, so each was checked again with none. The export now draws from the
stored checks as they are, which are what the console serving the store shows, and checks nothing again.
"""

from __future__ import annotations

import re

import pytest

from tests.conftest import demo_copy

SIGNED = re.compile(r'data-rung="signed"[^>]*data-state="([a-z-]+)"')


@pytest.fixture(scope="module")
def demo(shared_demo, tmp_path_factory):
    from onetrace_console.store import Store

    folder = demo_copy(shared_demo, tmp_path_factory.mktemp("export-signed") / "demo")
    return folder, Store(folder / "store" / "store")


def _served_state(folder, key: str) -> str | None:
    """The signed rung as the demo's console drew it, with its trust file."""
    page = (folder / "store" / "pages" / "runs" / key / "case.html").read_text(encoding="utf-8")
    found = SIGNED.search(page)
    return found.group(1) if found else None


def test_a_run_signed_by_a_trusted_key_exports_as_served(demo, tmp_path, examined):
    from onetrace_console.export_static import export

    folder, store = demo
    trusted = [r for r in store.runs() if _served_state(folder, r.key) == "yes"]
    assert trusted, "the demo holds no run signed by a trusted key"
    run = trusted[0]
    export(folder / "store", [run.key], tmp_path / "out")
    page = (tmp_path / "out" / "runs" / run.key / "case.html").read_text(encoding="utf-8")
    found = SIGNED.search(page)
    examined(1, "exported record page")
    assert found is not None, "the exported page has no signed rung"
    assert found.group(1) == "yes", f"exported as {found.group(1)!r}, served as 'yes'"
    assert "Signed, key not trusted" not in page


def test_the_export_checks_no_run_again(demo, tmp_path, monkeypatch, examined):
    from onetrace_console import checks
    from onetrace_console.export_static import export

    folder, store = demo
    run = next(r for r in store.runs() if _served_state(folder, r.key) == "yes")
    ran = []
    monkeypatch.setattr(checks, "run_and_record", lambda *a, **k: ran.append(a))
    export(folder / "store", [run.key], tmp_path / "out")
    examined(1, "export")
    assert ran == []
