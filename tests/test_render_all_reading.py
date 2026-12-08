"""`render_all` reads the store within one reading, as the server draws its pages.

The server opens a reading (`Store.reading`) around every drawing, so its pages read each record once. A direct call
to `render_all` opened none, so each page it drew listed and read the store again. `render_all` opens its own
reading now, or uses the one already open: nested readings are one reading.
"""

from __future__ import annotations

AT = "2026-11-27T00:00:00+00:00"


def _three(tmp_path, monkeypatch):
    """A store of three run records, and a count of its listings of `runs/`."""
    from onetrace_console.store import Store

    store = Store(tmp_path / "store")
    for k in ("ab", "cd", "ef"):
        record = store.root / "runs" / f"{k * 32}.json"
        record.parent.mkdir(parents=True, exist_ok=True)
        record.write_text("{}", encoding="utf-8")
    listed = []
    real = Store._records

    def counted(self, folder):
        if folder == "runs":
            listed.append(folder)
        return real(self, folder)

    monkeypatch.setattr(Store, "_records", counted)
    return store, listed


def test_a_direct_render_all_lists_the_store_once(tmp_path, monkeypatch, examined):
    from onetrace_console.render import HOME, render_all

    store, listed = _three(tmp_path, monkeypatch)
    pages = render_all(store, generated_at=AT)
    examined(len(pages), "pages drawn from a store of three records")
    assert HOME in pages and len(pages) > 1
    assert len(listed) == 1, len(listed)


def test_within_a_reading_already_open_render_all_uses_it(tmp_path, monkeypatch, examined):
    from onetrace_console.render import render_all

    store, listed = _three(tmp_path, monkeypatch)
    with store.reading():
        store.runs()
        render_all(store, generated_at=AT)
        render_all(store, generated_at=AT)
    examined(2, "drawings in one reading")
    assert len(listed) == 1, len(listed)
