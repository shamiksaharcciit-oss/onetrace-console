"""Jump to, the keys and Copy link as the console 1.1 design (22 Nov) draws them (`jump_to`); where this differs from
the design, on purpose, the change's notes say why.

1. The row is at the top right of the page, in the mockup's order: Copy link, ?, Jump to with its key hint; on a local
   console, before the settings button. Copy link shows "Copy link" and says "Copy link to this view" to a screen reader
   and on hover; Jump to has its search mark, and the link mark is Copy link's.
2. The key hint is "Ctrl K", and "Cmd K" on a Mac (the script). The command key is written "Cmd": no bundled font
   holds its mark, and the console writes no character its fonts don't hold.
3. At 860 px and below the words hide and the buttons stay, as the mockup's `.hide-sm`; at 480 px and below the key
   hint hides too, so that below 1024 px the brand, the row, the settings button and the menu button share the bar's
   one line (the console's bar holds its brand, which the design's top bar does not).
4. A copy says "Link to this view copied" in a toast.
5. Jump to: Pages first, then Runs ("Recent runs" with nothing asked), Comparisons, Pipelines; the mockup's small group
   headings; each item's hint to its right; the box's placeholder, its label for screen readers alone; "No matches".
6. The keys' sheet: its heading, a close button, the keys in a table with no header row, and only the mockup's keys
   that work: "Cmd K / Ctrl K" and "?" ("/" is not a key, and Esc is not listed: the browser closes the sheet with it).
7. The layout check, in a browser (ONETRACE_BROWSER_PYTHON; skipped elsewhere), at 390, 768, 1024 and 1280 px in both
   themes, signed in (with the settings button) and public: each of the row's buttons, the settings button and the menu
   button is pressable at its middle and none lies on another; the row is in its order; above 760 px (where the frame
   is a column) it is at the page's top right, and at 760 px and below it shares the frame's bar's first line; the words show above 860 px only; nothing covers the page's heading, and the page never scrolls
   sideways.
"""

from __future__ import annotations

import json
import os
import re
import subprocess

import pytest

BROWSER_PYTHON = os.environ.get("ONETRACE_BROWSER_PYTHON")
K = "0123456789abcdef" * 4


def _text(html: str) -> str:
    html = re.sub(r"<(style|script)\b.*?</\1>", " ", html, flags=re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


def test_the_row_is_in_the_mockup_s_order_with_its_words_and_marks(examined):
    from onetrace_console import jump_to

    row = jump_to.controls("runs")
    examined(3, "controls")
    at = [row.index(m) for m in ("data-copy-view", 'popovertarget="frame-keys"', "data-jump-to")]
    assert at == sorted(at), "Copy link, ?, Jump to"
    copy = re.search(r"<button [^>]*data-copy-view[^>]*>(.*?)</button>", row, re.S)
    assert (
        copy
        and 'aria-label="Copy link to this view"' in copy.group(0)
        and 'title="Copy link to this view"' in copy.group(0)
    )
    assert "<svg" in copy.group(1) and _text(copy.group(1)) == "Copy link"
    jump = re.search(r"<a [^>]*data-jump-to[^>]*>(.*?)</a>", row, re.S)
    assert jump and "<svg" in jump.group(1) and jump.group(1).index("<svg") < jump.group(1).index("Jump to")
    assert re.search(r"<kbd data-key-hint>Ctrl K</kbd>", jump.group(1))
    assert row.count('<span class="words">') == 2, "the two words that hide at 860 px and below"


def test_on_a_local_console_the_row_is_before_the_settings_button(examined):
    from onetrace_console import frame
    from onetrace_console.render import _document
    from onetrace_console.store import Store

    examined(1, "a signed-in page")
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as d:
        page = frame.fill(
            _document("A page", "<h1>A page</h1>").encode(),
            "home.html",
            onedoor=False,
            user="Ada",
            setup_link=True,
            store=Store(Path(d) / "store"),
            csrf="t",
        ).decode()
    top = re.search(
        r'<div class="top" data-frame="top">(.*?)</div>\s*<button type="button" class="frame-fold', page, re.S
    )
    assert top, "the row and the settings button share the top bar"
    assert top.group(1).index("data-jump-to") < top.group(1).index('data-frame="gear"')


def test_jump_to_s_groups_hints_box_and_nothing_found_are_the_mockup_s(examined):
    from onetrace_console import jump_to

    index = {
        "runs": [{"key": K, "run_id": "refund-closed-0001", "pipeline_label": "P3", "order": 1}],
        "comparisons": [],
    }
    empty = jump_to.body(index, "", onedoor=False, public=False)
    asked = jump_to.body(index, "r", onedoor=False, public=False)
    examined(3, "pages")
    kinds = re.findall(r'<section data-jump="([a-z]+)"', asked)
    assert kinds == [k for k in ("pages", "runs", "comparisons", "pipelines") if k in kinds] and kinds[0] == "pages"
    assert re.search(r'<section data-jump="runs"><h2 class="jump-group">Recent runs</h2>', empty)
    assert re.search(r'<h2 class="jump-group">Runs</h2>', asked)
    assert '<span class="hint">P3</span>' in empty
    assert 'placeholder="Jump to a page, run, pipeline or comparison…"' in empty
    assert re.search(r'<label for="jump-q" class="visually-hidden">', empty)
    assert "No matches" in _text(jump_to.body(index, "zzz-no-such", onedoor=False, public=False))


def test_the_keys_sheet_is_the_mockup_s(examined):
    from onetrace_console import jump_to

    sheet = jump_to.overlay()
    examined(1, "the sheet")
    assert jump_to.KEYS == (
        ("Cmd K / Ctrl K", "Jump to a page, run, pipeline or comparison"),
        ("?", "This sheet"),
    )
    assert "<thead" not in sheet and jump_to.KEYS_NOTE not in sheet
    assert re.search(
        r'<button [^>]*popovertarget="frame-keys" popovertargetaction="hide"[^>]*aria-label="Close"', sheet
    )
    assert jump_to.KEYS_NOTE in jump_to.shortcuts_page()


SCRIPT = r"""
import json, sys, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from playwright.sync_api import sync_playwright
pages = json.loads(open(sys.argv[1], encoding="utf-8").read())
out = {}

class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass
    def do_GET(self):
        path = self.path.split("?")[0]
        body = pages.get(path, "<p>none</p>").encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/css" if path.endswith(".css") else "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

server = ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=server.serve_forever, daemon=True).start()
ORIGIN = f"http://127.0.0.1:{server.server_address[1]}"
BOXES = '''() => { const box = s => { const e = document.querySelector(s); if (!e) return null; const r = e.getBoundingClientRect();
    if (!(r.width > 0 && r.height > 0)) return null;
    const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    return {left: r.left, right: r.right, top: r.top, bottom: r.bottom, hit_itself: !!hit && (hit === e || e.contains(hit))} };
  const shown = s => { const e = document.querySelector(s); return !!e && getComputedStyle(e).display !== "none" };
  return {copy: box("[data-copy-view]"), help: box('[data-frame=top] [popovertarget="frame-keys"]'), jump: box("[data-jump-to]"),
    gear: box("[data-frame=gear]"), menu: box('[popovertarget="frame-menu"]'), heading: box(".page h1, main h1, h1"),
    words: [shown("[data-copy-view] .words"), shown("[data-jump-to] .words")],
    width: document.documentElement.clientWidth, scroll_width: document.documentElement.scrollWidth} }'''

with sync_playwright() as p:
    b = p.chromium.launch()
    for name in ("/signed-in", "/public"):
        for theme in ("light", "dark"):
            for width in (390, 768, 1024, 1280):
                page = b.new_page(viewport={"width": width, "height": 800})
                page.goto(ORIGIN + name)
                page.evaluate(f"() => document.documentElement.setAttribute('data-theme', '{theme}')")
                out[f"{name[1:]} {theme} {width}"] = page.evaluate(BOXES)
                page.close()
    ctx = b.new_context(permissions=["clipboard-read", "clipboard-write"])
    page = ctx.new_page()
    page.goto(ORIGIN + "/public")
    out["hint"] = page.evaluate('() => document.querySelector("[data-key-hint]").textContent')
    page.keyboard.press("/")
    out["slash"] = page.url
    page.click("[data-copy-view]")
    page.wait_for_timeout(300)
    out["toast"] = page.evaluate('''() => { const s = document.querySelector("[data-copy-said]");
      return [s.textContent, getComputedStyle(s.closest("[data-copy-toast]")).position] }''')
    mac = b.new_page()
    mac.add_init_script("Object.defineProperty(navigator, 'platform', {get: () => 'MacIntel'})")
    mac.goto(ORIGIN + "/public")
    out["hint on a Mac"] = mac.evaluate('() => document.querySelector("[data-key-hint]").textContent')
    print(json.dumps(out))
    b.close()
"""


def _pages() -> dict[str, str]:
    import tempfile
    from pathlib import Path

    from onetrace_console import frame
    from onetrace_console.render import _document
    from onetrace_console.store import Store

    body = '<div class="cp"><h1>Runs at the top of the page, a heading long enough to reach right</h1><p>x</p></div>'
    with tempfile.TemporaryDirectory() as d:
        signed_in = frame.fill(
            _document("A page", body).encode(),
            "runs",
            onedoor=False,
            user="Ada Admin",
            setup_link=True,
            store=Store(Path(d) / "store"),
            csrf="t",
        ).decode()
    public = frame.fill(_document("A page", body).encode(), "runs", onedoor=False, user=None, public=True).decode()
    return {frame.STYLESHEET: frame.stylesheet().decode("utf-8"), "/signed-in": signed_in, "/public": public}


def _apart(a: dict, b: dict) -> bool:
    return a["right"] <= b["left"] or b["right"] <= a["left"] or a["bottom"] <= b["top"] or b["bottom"] <= a["top"]


@pytest.mark.browser
@pytest.mark.skipif(
    not BROWSER_PYTHON, reason="ONETRACE_BROWSER_PYTHON names no Python with Playwright's Chromium (the gate sets it)"
)
def test_in_a_browser_the_row_sits_at_the_top_right_as_drawn_at_every_width_and_theme(tmp_path, examined):
    pages = tmp_path / "pages.json"
    pages.write_text(json.dumps(_pages()), encoding="utf-8")
    script = tmp_path / "top.py"
    script.write_text(SCRIPT, encoding="utf-8")
    done = subprocess.run([BROWSER_PYTHON, str(script), str(pages)], capture_output=True, text=True, timeout=600)
    assert done.returncode == 0, done.stderr[-3000:]
    got = json.loads(done.stdout)
    examined(len(got), "browser readings")
    assert got["hint"] == "Ctrl K" and got["hint on a Mac"] == "Cmd K", got
    assert got["slash"].endswith("/public"), "/ is not a key"
    assert got["toast"] == ["Link to this view copied", "fixed"], got
    for key, r in got.items():
        if not isinstance(r, dict):
            continue
        console, _theme, width = key.split()
        width = int(width)
        row = [r["copy"], r["help"], r["jump"]]
        assert all(b is not None and b["hit_itself"] for b in row), (key, r)
        others = row + ([r["gear"]] if console == "signed-in" else []) + ([r["menu"]] if width < 1024 else [])
        assert all(b is not None and b["hit_itself"] for b in others), (key, r)
        assert all(_apart(a, b) for i, a in enumerate(others) for b in others[i + 1 :]), (key, r)
        assert r["copy"]["right"] <= r["help"]["left"] and r["help"]["right"] <= r["jump"]["left"], (key, r)
        if console == "signed-in":
            assert r["jump"]["right"] <= r["gear"]["left"], (key, r)
        if width <= 760:
            #: The frame is one bar across the top: the brand, the row, the settings button and the menu button on its
            #: first line.
            assert all(b["top"] < 60 for b in others), (key, r)
        else:
            #: Beside the frame's column (below 1024 px folded, at 1024 and above in full), the row is the page's top
            #: right, as the design's top bar draws it.
            last = r["gear"] if console == "signed-in" else r["jump"]
            assert r["width"] - last["right"] <= 20 and r["copy"]["top"] <= 20, (key, r)
        assert r["words"] == [width > 860, width > 860], (key, r)
        assert r["heading"] is not None and all(_apart(r["heading"], b) for b in row), (key, r)
        assert r["scroll_width"] <= r["width"], (key, r)
