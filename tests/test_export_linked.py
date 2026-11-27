"""A static export of a store holding the cross-service link's kept pair checks (`service_link.keep_linked_checks`,
kept for every linked pair a console holds): exported, the check copied where both its runs are listed, as a
comparison is, and drawn on their pages as the console draws it; left out where one run isn't listed. A folder the
export doesn't know is still refused, by name."""

from __future__ import annotations

import pytest

from tests.test_service_link import HERE, _store, _text

PASS_ROW = "[PASS ] linked runs match -- link-billing: names link-desk at billing_call; the head returned is its"


@pytest.fixture(scope="module", autouse=True)
def _installed():
    from tests.test_checks import _require_installed

    _require_installed()


@pytest.fixture
def linked(tmp_path):
    from onetrace_console import service_link

    store, keys = _store(tmp_path / "data", {n: HERE / n for n in ("link-desk", "link-billing")})
    assert service_link.keep_linked_checks(store) == 1
    return tmp_path / "data", keys


def _case_page(out, key: str) -> str:
    (page,) = [p for p in out.rglob("case.html") if p.parent.name == key]
    return _text(page.read_text(encoding="utf-8"))


def test_both_runs_listed_the_pair_check_is_exported_and_drawn(linked, tmp_path, examined):
    from onetrace_console.export_static import export

    source, keys = linked
    export(source, [keys["link-desk"], keys["link-billing"]], tmp_path / "out")
    kept = list((tmp_path / "out").rglob("linked_checks/*.json"))
    examined(2, "the callee's exported page and the kept checks")
    assert PASS_ROW in _case_page(tmp_path / "out", keys["link-billing"])
    assert kept == [], "the export's own store is not shipped, only its pages"


def test_one_run_listed_the_pair_check_is_left_out(linked, tmp_path):
    from onetrace_console.export_static import export

    source, keys = linked
    export(source, [keys["link-billing"]], tmp_path / "out")
    assert PASS_ROW not in _case_page(tmp_path / "out", keys["link-billing"])


def test_a_folder_the_export_does_not_know_is_still_refused_by_name(linked, tmp_path):
    from onetrace_console.export_static import ExportError, export

    source, keys = linked
    (source / "store" / "something_new").mkdir()
    with pytest.raises(ExportError, match=r"does not know how to filter: \['something_new'\]"):
        export(source, [keys["link-billing"]], tmp_path / "out")
