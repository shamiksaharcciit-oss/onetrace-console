"""A stored run checked again on request (on request only, never at start; the new result shows its own verifier
version beside the old one). A press on the run's "As it is now" page checks it again with the
verifier installed now; the check it held before is kept and listed beside the new one, each with the verifier that
made it; the chips follow the newest. A public console has no press. An export carries a listed run's earlier checks.
"""

from __future__ import annotations

import json
import re
from html import unescape

from onetrace_console import check_again, checks
from tests.test_decide import _page, _post, _run, served  # noqa: F401 - a fixture, requested by name


def _section(page: str) -> str:
    found = re.search(r'<section data-section="checks" id="checks">.*?</section>', page, re.S)
    return unescape(found.group(0)) if found else ""


def _as_if_checked_before_versions_were_kept(store, run):
    """The run's stored check made to read as one stored before a report named its verifier (console 1.1 or earlier):
    its report again, without the `verifier` member."""
    from dataclasses import replace

    from onetrace_console.home import _envelope

    envelope = dict(_envelope(run, store))
    envelope.pop("verifier", None)
    key = store.put(json.dumps(envelope, indent=1, sort_keys=True).encode("utf-8"))
    older = replace(run, check_report=key)
    store.put_run(older)
    return older


def test_the_page_offers_the_press_and_says_the_run_was_checked_once(served, examined):
    from onetrace_console.serve import Handler, _render_run_pages

    base, store, _ = served
    run = _run(store, "pzz-66")
    #: The served copy is the public demo's build, drawn without presses: drawn again as this local console draws it.
    _render_run_pages(run, store, Handler.store_root, Handler.config)
    status, page = _page(f"{base}/runs/{run.key}/compared.html")
    said = _section(page)
    examined(1, "As it is now")
    assert status == 200 and said, page[:300]
    assert check_again.ONCE in said
    assert f'action="{check_again.PATH}"' in page and check_again.PRESS in said
    assert check_again.NOW.format(verdict="Records agree", verifier="onetrace-verify 0.11.0") in said, said


def test_a_press_checks_again_keeps_the_earlier_check_and_names_both_verifiers(served, examined):
    base, store, log = served
    run = _as_if_checked_before_versions_were_kept(store, _run(store, "pzz-66"))
    old_report = run.check_report
    status, page = _post(f"{base}{check_again.PATH}", {"run": run.key})
    examined(1, "press")
    assert status == 200, page[:500]
    now = store.get_run(run.key)
    assert now.check_report != old_report, "not checked again"
    kept = check_again.earlier(store, run.key)
    assert [(c["report"], c["verifier"]) for c in kept] == [(old_report, checks.EARLIER_VERIFIER)]
    assert store.get(old_report) is not None, "the earlier report is gone"
    said = _section(page)
    assert "by onetrace-verify 0.11.0" in said and checks.EARLIER_VERIFIER in said, said
    assert [e["event"] for e in log.entries() if e["event"] == "run.checked-again"] == ["run.checked-again"]


def test_a_second_press_keeps_both_earlier_checks_newest_first_on_the_page(served, examined):
    base, store, _ = served
    run = _run(store, "pzz-66")
    _post(f"{base}{check_again.PATH}", {"run": run.key})
    _status, page = _post(f"{base}{check_again.PATH}", {"run": run.key})
    examined(2, "presses")
    assert len(check_again.earlier(store, run.key)) == 2
    assert len(re.findall(r'data-check-earlier="\d"', page)) == 2


def test_an_unknown_run_is_refused_and_nothing_is_kept(served, examined):
    base, store, _ = served
    status, _ = _post(f"{base}{check_again.PATH}", {"run": "f" * 64})
    examined(1, "press")
    assert status == 404
    assert not (store.root / check_again.FOLDER).exists()


def test_a_public_page_has_no_press(served, examined):
    _base, store, _ = served
    run = _run(store, "pzz-66")
    examined(1, "section")
    assert "<form" not in check_again.section(run, store, public=True)


def test_an_export_carries_a_listed_run_s_earlier_checks(served, tmp_path, examined):
    from onetrace_console.export_static import export

    base, store, _ = served
    run = _run(store, "pzz-66")
    _post(f"{base}{check_again.PATH}", {"run": run.key})
    export(store.root.parent, [run.key], tmp_path / "out")
    page = (tmp_path / "out" / "runs" / run.key / "compared.html").read_text(encoding="utf-8")
    examined(1, "exported page")
    assert len(re.findall(r'data-check-earlier="\d"', page)) == 1


def test_the_role_table_holds_the_press_as_the_admin_s(examined):
    from onetrace_console import roles

    examined(2, "sign-in kinds")
    assert roles.required_role("POST", check_again.PATH) == roles.ADMIN
    assert roles.required_role("POST", check_again.PATH, oidc=True) == roles.ADMIN
