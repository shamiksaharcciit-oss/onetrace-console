"""A run's receipt chain (`chain_page`, `runs/<key>/chain.html`): each receipt in order with its digest, the link to
the one before it, and the verifier's rows for it.

1. In the order the record lists them (MANIFEST.json's `chain`), each with its stage, its file and its digest as the
   manifest records it: the console computes none.
2. Its `prev`: the first receipt names none, and says so; a receipt naming an earlier one's digest links to it; one
   naming a digest no receipt here has says that, never a link.
3. The verifier's rows for that receipt alone, as onetrace-verify wrote them, whatever their result (NOT-RUN too); a
   receipt it wrote none for says so; a check report that can't be read says that.
4. On the demo's runs: every receipt after the first links the one before it.
5. A page of the run's own, unsealed (not one of the sealed run pages), linked from the run's receipt page, and in the
   route table for a signed-in viewer, scoped by run.
"""

from __future__ import annotations

import html
import re

D = {n: f"sha256:{n:064x}" for n in range(1, 6)}


def _chain(*entries):
    return [{"index": str(i), "stage": s, "file": f"receipts/0{i}-{s}.json", "digest": D[i]} for i, s in entries]


def _text(page: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", page)).split())


def test_each_receipt_in_order_with_its_digest_as_recorded_and_its_prev(examined):
    from onetrace_console.chain_page import chain_body

    chain = _chain((1, "load"), (2, "split"), (3, "answer"))
    receipts = {
        chain[0]["file"]: {"prev": None},
        chain[1]["file"]: {"prev": D[1]},
        chain[2]["file"]: {"prev": D[5]},
    }
    page = chain_body(chain, receipts, rows=[], rows_read=True)
    items = re.findall(r'<li id="receipt-([0-9]+)" data-receipt>(.*?)</li>\s*(?=<li id="receipt-|</ol>)', page, re.S)
    examined(len(items), "receipts")
    assert [i for i, _ in items] == ["1", "2", "3"]
    for (i, item), entry in zip(items, chain):
        assert entry["stage"] in item and entry["file"] in item and entry["digest"].split(":")[1][:12] in item, i
    assert "names none: the first receipt" in _text(items[0][1])
    assert '<a href="#receipt-1">' in items[1][1]
    assert "<a " not in items[2][1].split("data-prev", 1)[1].split("</p>", 1)[0]
    assert "a receipt this record does not hold" in _text(items[2][1])


def test_the_verifier_s_rows_for_each_receipt_alone_as_written(examined):
    from onetrace_console.chain_page import chain_body

    chain = _chain((1, "load"), (2, "split"))
    rows = [
        {"name": f"{chain[0]['file']}: digest", "result": "PASS", "detail": "matches"},
        {"name": f"{chain[1]['file']}: prev", "result": "FAIL", "detail": "does not match"},
        {"name": f"{chain[1]['file']}: signature", "result": "NOT-RUN", "detail": "no key"},
        {"name": "chain-head", "result": "PASS", "detail": ""},
    ]
    page = chain_body(chain, {c["file"]: {"prev": None} for c in chain}, rows=rows, rows_read=True)
    first, second = re.split(r'<li id="receipt-2"', page)
    examined(len(rows), "rows")

    def quoted(part: str) -> list[str]:
        block = re.search(r'<pre class="term" data-section="verifier-output">(.*?)</pre>', part, re.S)
        return html.unescape(block.group(1)).splitlines() if block else []

    assert len(quoted(first)) == 1 and "digest" in quoted(first)[0] and "matches" in quoted(first)[0]
    assert len(quoted(second)) == 2 and "FAIL" in quoted(second)[0] and "NOT-RUN" in quoted(second)[1]
    assert "chain-head" not in page
    none = chain_body(chain, {c["file"]: {"prev": None} for c in chain}, rows=[], rows_read=True)
    assert _text(none).count("The verifier wrote no row for this receipt.") == 2
    unread = chain_body(chain, {c["file"]: {"prev": None} for c in chain}, rows=[], rows_read=False)
    assert "The check report could not be read" in _text(unread)


def test_on_the_demo_s_runs_every_receipt_after_the_first_links_the_one_before(shared_demo, examined):
    from onetrace_console.chain_page import render_chain
    from onetrace_console.store import Store

    store = Store(shared_demo["folder"] / "store" / "store")
    runs = [r for r in store.runs() if r.check_verdict == "holds"]
    seen = 0
    for run in runs:
        page = render_chain(run, store, generated_at="2026-11-26T00:00:00+00:00")
        items = re.findall(r'<li id="receipt-([0-9]+)" data-receipt>(.*?)(?=<li id="receipt-|</ol>)', page, re.S)
        assert items, run.run_id
        seen += len(items) > 1
        assert "names none: the first receipt" in _text(items[0][1]), run.run_id
        for (before, _), (_i, item) in zip(items, items[1:]):
            assert f'<a href="#receipt-{before}">' in item, (run.run_id, _i)
    examined(seen, "demo runs of more than one step whose records hold")
    assert seen


def test_a_page_of_the_run_s_own_unsealed_linked_from_its_receipt_page_and_routed(examined):
    from onetrace_console import chain_page, receipt_page, roles, sealed

    k = "0123456789abcdef" * 4
    rel = f"runs/{k}/{chain_page.PAGE}"
    examined(1, "page")
    assert chain_page.PAGE == "chain.html" and chain_page.PAGE not in sealed.RUN_PAGES
    assert roles.required_role("GET", "/" + rel, rel_for_get=rel) == roles.VIEWER
    assert roles.team_rule("GET", "/" + rel, rel_for_get=rel) == roles.SCOPED_BY_RUN
    assert f'href="{chain_page.PAGE}"' in receipt_page.CHAIN_LINK


def test_the_run_s_pages_include_the_chain(shared_demo, examined):
    folder = shared_demo["folder"] / "store"
    pages = sorted(folder.rglob("runs/*/chain.html"))
    receipts = sorted(folder.rglob("runs/*/receipt.html"))
    examined(len(pages), "chain pages drawn")
    assert pages and len(pages) == len(receipts)
    for r in receipts:
        assert 'href="chain.html"' in r.read_text(encoding="utf-8"), r


BROWSER_PYTHON = __import__("os").environ.get("ONETRACE_BROWSER_PYTHON")
LAYOUT = r"""
import json, sys
from playwright.sync_api import sync_playwright
html = open(sys.argv[1], encoding="utf-8").read()
out = {}
with sync_playwright() as p:
    b = p.chromium.launch()
    for theme in ("light", "dark"):
        for width in (390, 768, 1024, 1280):
            page = b.new_page(viewport={"width": width, "height": 800})
            page.set_content(html.replace('<html lang="en">', f'<html lang="en" data-theme="{theme}">', 1))
            out[f"{theme} {width}"] = page.evaluate('''() => ({width: document.documentElement.clientWidth,
              scroll_width: document.documentElement.scrollWidth,
              rows_scroll: [...document.querySelectorAll("[data-section=verifier-output]")].some(e => {
                const s = e.closest(".scroll-x") || e; return s.scrollWidth > s.clientWidth })})''')
            page.close()
    b.close()
print(json.dumps(out))
"""


@__import__("pytest").mark.browser
@__import__("pytest").mark.skipif(
    not BROWSER_PYTHON, reason="ONETRACE_BROWSER_PYTHON names no Python with Playwright's Chromium (the gate sets it)"
)
def test_in_a_browser_a_long_row_scrolls_in_its_block_and_the_page_fits(tmp_path, examined):
    """A verifier's row longer than the window scrolls inside its own block; the page is never wider than the window."""
    import json
    import subprocess

    from onetrace_console import frame
    from onetrace_console.chain_page import chain_body
    from onetrace_console.render import _document

    chain = _chain((1, "load"), (2, "split"))
    long_row = {"name": f"{chain[1]['file']}: prev", "result": "FAIL", "detail": "x" * 400}
    body = chain_body(chain, {c["file"]: {"prev": None} for c in chain}, rows=[long_row], rows_read=True)
    page = frame.fill(
        _document("Chain", f'<div class="cp" data-view="chain">{body}</div>').encode(), "x", onedoor=False, user=None
    ).decode()
    page = page.replace(
        '<link rel="stylesheet" href="/static/console.css">', f"<style>{frame.stylesheet().decode()}</style>"
    )
    f = tmp_path / "chain.html"
    f.write_text(page, encoding="utf-8")
    script = tmp_path / "layout.py"
    script.write_text(LAYOUT, encoding="utf-8")
    done = subprocess.run([BROWSER_PYTHON, str(script), str(f)], capture_output=True, text=True, timeout=600)
    assert done.returncode == 0, done.stderr[-3000:]
    got = json.loads(done.stdout)
    examined(len(got), "widths and themes")
    for key, r in got.items():
        assert r["scroll_width"] <= r["width"] and r["rows_scroll"], (key, r)
