"""Field-level matching (`field_values`; `docs/design/field_matching.md`): a comparison's "Fields" tab, every field that
differs at every step; a search of a pipeline's runs by a field; and the runs with the same value at one step and path.
A value is read only from a kept output whose bytes match its receipt's digest; else digest equality is all that is
said. The store is P12's four runs, delivered as the console takes them (`test_noise_fields.p12`)."""

from __future__ import annotations

import re
from html import unescape

from tests.test_noise_fields import GOOD, MISREAD, _page, _pipeline, fresh, p12  # noqa: F401 - fixtures, by name

FINGERPRINT = "pzz-68-invoice-agent-fingerprint-changed"

TAB = re.compile(r'<section class="tab-panel" id="compare-tab-fields" data-tab-panel="fields">.*?</section>', re.S)


def _tab(page: str) -> str:
    [tab] = TAB.findall(page)
    return tab


def _step(tab: str, stage: str) -> str:
    m = re.search(rf'<div class="field-step" data-field-step="{stage}">.*?</div><!--/field-step-->', tab, re.S)
    assert m, stage
    return m.group(0)


def _text(html: str) -> str:
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", html)).split())


# ------------------------------------------------------------------------------------------------- view 1


def test_the_fields_tab_lists_every_field_that_differs_with_both_values(fresh, examined):
    store, held = fresh
    page = _page(store, held)
    tab = _tab(page)
    invoice = _text(_step(tab, "read_invoice"))
    raw = _step(tab, "read_invoice")
    assert (
        "read_at" in invoice and 'datetime="2026-11-13T09:00:00Z"' in raw and 'datetime="2026-11-14T09:00:00Z"' in raw
    )
    proposal = _step(tab, "propose_payment")
    row = re.search(r'<tr data-field-path="proposal\.json pay_eur">.*?</tr>', proposal, re.S).group(0)
    assert '"40.00"' in _text(row) and '"4,000.00"' in _text(row)
    assert 'href="../runs/' in row and "same-value?step=propose_payment" in unescape(row), "linked to view 3"
    #: The first difference stays as 0.9.1 draws it.
    assert re.search(r'<h2 data-section="headline">[^<]*<code>read_invoice</code>', page)
    examined(2, "steps")


def test_a_step_the_same_by_digest_is_one_line(fresh, examined):
    store, held = fresh
    tab = _tab(_page(store, held))
    assert "the same, by digest" in _text(_step(tab, "recall_vendor"))
    examined(1, "step")


def test_a_noise_field_is_listed_marked_and_folded(fresh, examined):
    from onetrace_console import noise

    store, held = fresh
    noise.add(store, _pipeline(store), "read_invoice", "read_at")
    invoice = _step(_tab(_page(store, held)), "read_invoice")
    folded = re.search(r'<details data-fields="noise">.*?</details>', invoice, re.S).group(0)
    assert "read_at" in folded and "noise" in _text(folded)
    assert "1 field marked noise" in _text(folded)
    examined(1, "noise field")


def _reading(monkeypatch, run, stage_path: str, give):
    """Each read of `run`'s stored file at `stage_path` (an artifact's path) answers `give(its bytes)`; every other read,
    the store's own."""
    from onetrace_console import stage_pages
    from onetrace_console.ingest import same_file

    mine = {same_file(p): k for p, k in run.listing}
    real = stage_pages._read

    def read(files, s, path):
        #: This run's files alone: runs whose outputs are equal hold one object, under each run's own listing.
        got = real(files, s, path)
        if same_file(path) == same_file(stage_path) and files == mine and got is not None:
            return give(got)
        return got

    monkeypatch.setattr(stage_pages, "_read", read)


def test_an_output_not_kept_shows_both_digests_and_no_value(fresh, monkeypatch, examined):
    store, held = fresh
    _reading(monkeypatch, held[MISREAD], "artifacts/03-propose-payment/proposal.json", lambda b: None)
    step = _text(_step(_tab(_page(store, held)), "propose_payment"))
    assert "proposal.json" in step and "not kept" in step and "digests differ" in step
    assert '"4,000.00"' not in step
    examined(1, "output")


def test_bytes_that_do_not_match_their_digest_are_never_shown_as_a_value(fresh, monkeypatch, examined):
    store, held = fresh
    _reading(monkeypatch, held[MISREAD], "artifacts/03-propose-payment/proposal.json", lambda b: b'{"pay_eur": "1.00"}')
    step = _text(_step(_tab(_page(store, held)), "propose_payment"))
    assert "the kept bytes don't match the digest its receipt gives" in step
    assert '"1.00"' not in step and '"4,000.00"' not in step
    examined(1, "output")


def test_a_public_drawing_has_the_tab_and_a_static_export_drops_its_links(fresh, examined):
    from onetrace_console.export_static import without_run_tools
    from onetrace_console.frame import rendering

    store, held = fresh
    with rendering(onedoor=False, sign_in=False, public=True):
        page = _page(store, held)
    assert '"4,000.00"' in _text(_tab(page))
    exported = without_run_tools(_page(store, held))
    assert "same-value?" not in exported and '"4,000.00"' in _text(_tab(exported))
    examined(2, "drawings")


# ------------------------------------------------------------------------------------------------- view 2


def _search(store, **params) -> str:
    from onetrace_console import field_pages

    return field_pages.search_page(store, _pipeline(store), params, public=False)


def _listed(page: str, key: str) -> list[str]:
    m = re.search(rf'<section data-field-list="{key}"><h2>[^<]*</h2><ul class="plain">(.*?)</ul></section>', page, re.S)
    found = re.findall(r'<a href="\.\./\.\./runs/[0-9a-f]{64}/[^"]+"><span[^>]*>([^<]+)</span>', m.group(1))
    return [f.split(" · ")[0] for f in found]


PROPOSAL = "propose_payment|proposal.json"


def test_equals_is_exact_and_typed_as_json(fresh, examined):
    store, held = fresh
    page = _search(store, where=PROPOSAL, path="pay_eur", condition="equals", value='"4,000.00"')
    assert _listed(page, "match") == [MISREAD], _listed(page, "match")
    assert len(_listed(page, "no-match")) == 3 and _listed(page, "cant") == []
    assert 'The value is read as JSON: "4,000.00", a string.' in unescape(page)
    #: 40.00 typed bare is the number 40.0, which no run's string equals.
    bare = _search(store, where=PROPOSAL, path="pay_eur", condition="equals", value="40.00")
    assert _listed(bare, "match") == [] and "a number" in unescape(bare)
    examined(2, "searches")


def test_differs_from_a_run_s_value_and_present_and_absent(fresh, examined):
    store, held = fresh
    differs = _search(store, where=PROPOSAL, path="pay_eur", condition="differs", run=held[GOOD].key)
    assert _listed(differs, "match") == [MISREAD]
    present = _search(store, where="read_invoice|invoice.json", path="read_at", condition="present")
    absent = _search(store, where="read_invoice|invoice.json", path="read_at", condition="absent")
    assert len(_listed(present, "match")) == 4 and _listed(absent, "match") == []
    examined(3, "searches")


def test_a_star_index_matches_any_place_and_shows_each(fresh, examined):
    store, held = fresh
    page = _search(
        store,
        where="propose_payment|model_call.steps.json",
        path="steps.*.chosen.text",
        condition="equals",
        value='"4"',
    )
    assert _listed(page, "match") == [MISREAD]
    assert "steps.1.chosen.text" in unescape(page), "the concrete place is shown"
    examined(1, "search")


def test_a_path_that_matches_nothing_and_a_path_that_is_refused_say_so(fresh, examined):
    from onetrace_console import field_pages

    store, held = fresh
    nothing = _search(store, where=PROPOSAL, path="no_such_field", condition="present")
    assert field_pages.NOTHING in unescape(nothing) and _listed(nothing, "match") == []
    refused = _search(store, where=PROPOSAL, path="$.pay_eur", condition="present")
    assert "Not searched" in unescape(refused) and "data-field-list" not in refused
    examined(2, "searches")


def test_an_output_not_kept_and_one_whose_bytes_differ_are_can_t_tell(fresh, monkeypatch, examined):
    store, held = fresh
    _reading(monkeypatch, held[MISREAD], "artifacts/03-propose-payment/proposal.json", lambda b: b'{"pay_eur": "1"}')
    page = unescape(_search(store, where=PROPOSAL, path="pay_eur", condition="equals", value='"4,000.00"'))
    assert _listed(page, "match") == [] and _listed(page, "cant") == [MISREAD]
    assert "the kept bytes don't match the digest its receipt gives" in page and '"1"' not in page
    monkeypatch.undo()
    _reading(monkeypatch, held[MISREAD], "artifacts/03-propose-payment/proposal.json", lambda b: None)
    page = unescape(_search(store, where=PROPOSAL, path="pay_eur", condition="present"))
    assert _listed(page, "cant") == [MISREAD] and "not kept" in page
    examined(2, "searches")


def test_a_noise_path_is_searched_and_said_to_be_noise(fresh, examined):
    from onetrace_console import field_pages, noise

    store, held = fresh
    noise.add(store, _pipeline(store), "read_invoice", "read_at")
    page = unescape(_search(store, where="read_invoice|invoice.json", path="read_at", condition="present"))
    assert field_pages.NOISE_SAID in page and len(_listed(page, "match")) == 4
    examined(1, "search")


def test_the_search_is_served_on_a_local_and_a_public_console(server, p12, monkeypatch, examined):
    import shutil
    import urllib.parse
    import urllib.request
    from dataclasses import replace

    from onetrace_console.serve import Handler
    from onetrace_console.store import Store
    from tests.http_limits import limit

    base, root = server
    store, held = p12
    shutil.copytree(store.root, root / "copy")
    monkeypatch.setattr(Handler, "store", Store(root / "copy"))
    q = urllib.parse.urlencode({"where": PROPOSAL, "path": "pay_eur", "condition": "equals", "value": '"4,000.00"'})
    for public in (False, True):
        monkeypatch.setattr(Handler, "config", replace(Handler.config, public=public))
        with urllib.request.urlopen(f"{base}/pipelines/p1/fields?{q}", timeout=limit(30)) as r:
            page = r.read().decode("utf-8")
        assert _listed(page, "match") == [MISREAD], public
    examined(2, "consoles")


# ------------------------------------------------------------------------------------------------- view 3


def _same(store, run, **params) -> str:
    from onetrace_console import field_pages

    return field_pages.same_value_page(store, run, params, public=False)


PAY = {"step": "propose_payment", "output": "proposal.json", "path": "pay_eur"}


def test_the_runs_with_the_same_value_and_another_value_are_counted_and_listed(fresh, examined):
    store, held = fresh
    good = _same(store, held[GOOD], **PAY)
    assert sorted(_listed(good, "same")) == ["pzz-65-invoice-agent-permit-other-amount", FINGERPRINT]
    assert _listed(good, "other") == [MISREAD] and '"4,000.00"' in unescape(good)
    assert "The same value: 2" in unescape(good) and "Another value: 1" in unescape(good)
    misread = _same(store, held[MISREAD], **PAY)
    assert _listed(misread, "same") == [] and len(_listed(misread, "other")) == 3
    examined(2, "pages")


def test_an_output_not_kept_is_the_same_by_digest_or_can_t_tell(fresh, monkeypatch, examined):
    store, held = fresh
    _reading(monkeypatch, held[FINGERPRINT], "artifacts/03-propose-payment/proposal.json", lambda b: None)
    good = unescape(_same(store, held[GOOD], **PAY))
    assert _listed(good, "by-digest") == [FINGERPRINT] and FINGERPRINT not in _listed(good, "same")
    misread = unescape(_same(store, held[MISREAD], **PAY))
    assert FINGERPRINT in _listed(misread, "cant") and "not kept" in misread
    examined(2, "pages")


def test_this_run_s_own_output_not_read_says_so_and_never_shows_bytes_that_differ(fresh, monkeypatch, examined):
    store, held = fresh
    _reading(monkeypatch, held[GOOD], "artifacts/03-propose-payment/proposal.json", lambda b: b'{"pay_eur": "9.99"}')
    page = unescape(_same(store, held[GOOD], **PAY))
    assert "isn't read (the kept bytes don't match the digest its receipt gives)" in page and '"9.99"' not in page
    assert sorted(_listed(page, "by-digest")) == ["pzz-65-invoice-agent-permit-other-amount", FINGERPRINT]
    examined(1, "page")


def test_a_star_index_a_noise_path_and_a_path_that_matches_nothing(fresh, examined):
    from onetrace_console import field_pages, noise

    store, held = fresh
    star = _same(store, held[GOOD], step="propose_payment", output="model_call.steps.json", path="steps.*.chosen.text")
    assert _listed(star, "other") == [MISREAD] and "steps.1.chosen.text" in unescape(star)
    noise.add(store, _pipeline(store), "read_invoice", "read_at")
    noisy = unescape(_same(store, held[GOOD], step="read_invoice", output="invoice.json", path="read_at"))
    assert field_pages.NOISE_SAID in noisy and len(_listed(noisy, "other")) == 3
    nothing = unescape(_same(store, held[GOOD], step="read_invoice", output="invoice.json", path="no_such"))
    assert "names nothing" in nothing
    examined(3, "pages")


def test_a_step_page_links_each_path_of_a_kept_json_output(fresh, examined):
    from onetrace_console.export_static import without_run_tools
    from onetrace_console.pages import render_execution

    store, held = fresh
    with store.reading():
        pages = render_execution(held[GOOD], store, generated_at="2026-11-19T00:00:00Z").pages
    page = next(p for p in pages.values() if 'data-output="proposal.json"' in p)
    folds = re.findall(r'<details data-fields="same-value">.*?</details>', page, re.S)
    assert any("same-value?step=propose_payment&amp;output=proposal.json&amp;path=pay_eur" in f for f in folds)
    assert 'data-fields="same-value"' not in without_run_tools(page)
    examined(1, "step page")


def test_runs_with_the_same_value_are_served_on_a_local_and_a_public_console(server, p12, monkeypatch, examined):
    import shutil
    import urllib.parse
    import urllib.request
    from dataclasses import replace

    from onetrace_console.serve import Handler
    from onetrace_console.store import Store
    from tests.http_limits import limit

    base, root = server
    store, held = p12
    shutil.copytree(store.root, root / "copy")
    monkeypatch.setattr(Handler, "store", Store(root / "copy"))
    for public in (False, True):
        monkeypatch.setattr(Handler, "config", replace(Handler.config, public=public))
        url = f"{base}/runs/{held[GOOD].key}/same-value?{urllib.parse.urlencode(PAY)}"
        with urllib.request.urlopen(url, timeout=limit(30)) as r:
            assert _listed(r.read().decode("utf-8"), "other") == [MISREAD], public
    examined(2, "consoles")


# ------------------------------------------------------------------------------------------------- the tab, read closely


def test_an_output_on_one_side_only_is_said_and_each_output_has_its_own_table(fresh, examined):
    store, held = fresh
    tab = _tab(_page(store, held))
    pay = _text(_step(tab, "pay"))
    assert "payment.json: run B has no such output" in pay, pay
    proposal = _step(tab, "propose_payment")
    assert re.search(r'<table class="timeline" data-field-output="proposal\.json">', proposal)
    assert re.search(r"<caption><code>proposal\.json</code></caption>", proposal)
    assert "Run B has no such step" in _text(_step(tab, "remember_vendor"))
    examined(3, "steps")


def test_a_digest_value_is_drawn_short_with_its_fold(fresh, examined):
    store, held = fresh
    proposal = _step(_tab(_page(store, held)), "propose_payment")
    row = re.search(r'<tr data-field-path="model_call\.json steps\.value">.*?</tr>', proposal, re.S).group(0)
    assert "<details" in row, row[:300]
    #: Short where it is read; the whole value is in its fold, as every page keeps it.
    shown = re.sub(r"<details.*?</details>", "", row, flags=re.S)
    assert not re.search(r"[0-9a-f]{64}", re.sub(r'href="[^"]*"', "", shown))
    examined(1, "row")


def test_the_search_form_s_fields_are_laid_out_as_the_noise_page_s(examined):
    """Each field of the search form on a line of its own, its label above it: inline, the selects and the labels ran
    together."""
    from onetrace_console.frame import PAGE_CSS

    found = [line for line in PAGE_CSS.splitlines() if "data-page=field-search" in line and "label.field" in line]
    assert len(found) >= 2, found
    examined(len(found), "rules")


def test_a_path_link_on_the_fields_tab_is_a_target_of_24_px(examined):
    """WCAG 2.2's target size: a path's link stands 24 px tall, so the tab's links are not 17 px targets side by
    side."""
    from onetrace_console.compare_view import COMPARE_PAGE_CSS

    rule = re.search(r"\.cp \.field-step td a\[data-field-link\]\{([^}]*)\}", COMPARE_PAGE_CSS)
    assert rule and "min-height:24px" in rule.group(1), rule
    examined(1, "rule")


def test_the_search_and_the_same_value_page_say_how_many_runs_they_read(fresh, monkeypatch, examined):
    """Each view reads the pipeline's runs at the request and says how many it read, of how many; past its bound it
    reads the newest and says how many older ones it did not."""
    from onetrace_console import field_values

    store, held = fresh
    search = _text(_search(store, where=PROPOSAL, path="pay_eur", condition="present"))
    same = _text(_same(store, held[GOOD], **PAY))
    assert "Runs read: 4 of this pipeline's 4." in search, search
    assert "Other runs read: 3 of this pipeline's 3 others." in same, same
    monkeypatch.setattr(field_values, "MOST_RUNS", 2)
    search = _text(_search(store, where=PROPOSAL, path="pay_eur", condition="present"))
    assert "Runs read: 2 of this pipeline's 4, the newest; 2 older ones were not read." in search, search
    same = _text(_same(store, held[GOOD], **PAY))
    m = re.search(
        r"Other runs read: (\d) of this pipeline's 3 others, the newest; (\d) older ones? (?:was|were) not read\.", same
    )
    assert m and int(m.group(1)) + int(m.group(2)) == 3, same
    examined(4, "pages")
