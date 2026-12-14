"""1.1's known issue: after a run was moved to another team, a tokenizer was picked, or a run was checked against an
expectations file, `export-static` exported nothing from that store ("the store holds what this export does not know
how to filter"). Each of the three is now known to the export:

- `moved` (a run's old key, after a team move): a console's redirect from old addresses, which a static export has no
  server for: left out, as the follow-ups are;
- `tokenizers` (picked on a model step's page): copied into the folder the export draws from, so a listed run's tokens
  read as the console shows them; no tokenizer file is in the export;
- `expectations-after` (a run checked against a file named after it ran): a listed run's kept result is copied, so its
  page shows the rows declared after the run as served; an unlisted run's is not.
"""

from __future__ import annotations

import json

import pytest

from tests.conftest import demo_copy


@pytest.fixture
def source(shared_demo, tmp_path):
    from onetrace_console.store import Store

    folder = demo_copy(shared_demo, tmp_path / "demo")
    return folder / "store", Store(folder / "store" / "store")


def _plant(data, store, listed, unlisted):
    from onetrace_console import expectations_after, token_upload

    root = data / "store"
    (root / store.MOVED).mkdir(exist_ok=True)
    (root / store.MOVED / f"{'a' * 64}.json").write_text(json.dumps({"key": listed.key}), encoding="utf-8")
    picked = root / token_upload.FOLDER / ("b" * 64)
    picked.mkdir(parents=True)
    (picked / token_upload.KEPT).write_text(json.dumps({"format": token_upload.FORMAT, "files": {}}), encoding="utf-8")
    for run, seal in ((listed, "sha256:" + "c" * 64), (unlisted, "sha256:" + "d" * 64)):
        entry = {
            "format": expectations_after.FORMAT,
            "run": run.key,
            "file": "after.json",
            "file_sha256": "e" * 64,
            "seal": seal,
            "when": "2026-12-10T00:00:00+00:00",
            "rows": [
                {"name": expectations_after.ROW_FILE, "result": "PASS", "detail": "sealed"},
                {"name": f"expect read_invoice.total (declared after the run, {seal})", "result": "PASS",
                 "detail": "planted for the export"},
            ],
        }  # fmt: skip
        (root / expectations_after.FOLDER).mkdir(exist_ok=True)
        (root / expectations_after.FOLDER / f"{run.key}.json").write_text(json.dumps(entry), encoding="utf-8")


def test_a_store_holding_all_three_exports_and_shows_what_it_kept(source, tmp_path, monkeypatch, examined):
    from onetrace_console import export_static

    data, store = source
    runs = [r for r in store.runs() if r.run_id.startswith("pzz-6")]
    listed, unlisted = runs[0], runs[1]
    _plant(data, store, listed, unlisted)
    #: The folder the export draws from, kept for a look after (it is removed once the export is written).
    seen = {}
    real = export_static._scratch

    def watched(src, keys, into):
        got = real(src, keys, into)
        seen["names"] = sorted(p.relative_to(into).as_posix() for p in into.rglob("*") if p.is_file())
        return got

    monkeypatch.setattr(export_static, "_scratch", watched)
    written = export_static.export(data, [listed.key], tmp_path / "out")
    examined(len(written), "exported files")
    page = (tmp_path / "out" / "runs" / listed.key / "case.html").read_text(encoding="utf-8")
    assert "planted for the export" in page, "the listed run's rows declared after the run are not shown"
    names = seen["names"]
    assert f"store/expectations-after/{listed.key}.json" in names
    assert f"store/expectations-after/{unlisted.key}.json" not in names
    assert any(n.startswith(f"store/tokenizers/{'b' * 64}/") for n in names)
    assert not any(n.startswith("store/moved/") for n in names)
    assert not any("tokenizers" in p for p in written), "a tokenizer file is in the export"
