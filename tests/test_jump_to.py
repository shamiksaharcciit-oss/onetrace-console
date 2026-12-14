"""Jump to, the keyboard shortcuts, and a link to the view in hand (`jump_to`).

1. Jump to (`/jump?q=`) finds runs, pipelines, comparisons and the console's pages by name or id, from the run index
   the page is served with (the team's, where the console has teams) and nothing else: a run another team holds is
   never named. With nothing asked it lists the pages, the pipelines and the newest runs.
2. Each served page's frame has Jump to (a link that works without script), the keys' list (a popover that opens
   without script) and "Copy link to this view" (shown by the script only). A sealed page's frame is as it was: none
   of the three, and the frame `fill_sealed` draws is unchanged.
3. A view link holds the page and its own query parameters alone: the Runs page's filters, Jump to's and Search's
   query; a page that reads none holds none. No fragment, nothing from the session.
4. The keys are listed on the shortcuts page (`/shortcuts`) and in the frame's list, the same keys with the same words.
5. The script runs by its hash, in both consoles' policies.
6. In a browser (ONETRACE_BROWSER_PYTHON; skipped elsewhere): Ctrl K and Cmd K go to Jump to, "?" opens the keys'
   list, none of them while typing in a field, and Copy link copies the view's link without its fragment or any
   parameter the page doesn't read.
"""

from __future__ import annotations

import http.client
import json
import os
import re
import subprocess
from urllib.parse import urlparse

import pytest

BROWSER_PYTHON = os.environ.get("ONETRACE_BROWSER_PYTHON")

A = "a" * 64
B = "b" * 64
#: A key with the mix of characters a real one has, so a part of it from its middle is not its start.
C = "0123456789abcdef" * 4
D = "d" * 64


def _index() -> dict:
    return {
        "runs": [
            {"key": A, "run_id": "refund-closed-0001", "pipeline_label": "P3", "order": 1},
            {"key": B, "run_id": "refund-closed-0002", "pipeline_label": "P3", "order": 2},
            {"key": C, "run_id": "invoice-agent-misread", "pipeline_label": "P12", "order": 3},
        ],
        "comparisons": [{"key": D, "a": A, "b": B, "first_diff": {}}],
    }


def _text(html: str) -> str:
    html = re.sub(r"<(style|script)\b.*?</\1>", " ", html, flags=re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


def _hrefs(html: str, group: str) -> list[str]:
    m = re.search(rf'<section data-jump="{group}">(.*?)</section>', html, re.S)
    return re.findall(r'href="([^"]+)"', m.group(1)) if m else []


def test_jump_finds_runs_pipelines_comparisons_and_pages_by_name_or_id(examined):
    from onetrace_console import jump_to

    asked = {
        #: B is the candidate of the stored comparison: its link opens Investigate (`run_href`).
        "refund": {"runs": [f"runs/{B}/compared.html", f"runs/{A}/case.html"], "comparisons": [f"diff/{D}.html"]},
        "INVOICE-agent": {"runs": [f"runs/{C}/case.html"]},
        C[:8]: {"runs": [f"runs/{C}/case.html"]},
        "p12": {"pipelines": ["pipeline-p12.html"]},
        "0002": {"runs": [f"runs/{B}/compared.html"], "comparisons": [f"diff/{D}.html"]},
        D[:8]: {"comparisons": [f"diff/{D}.html"]},
        "settings": {"pages": ["/settings.html"]},
        "keyboard": {"pages": ["/shortcuts"]},
    }
    examined(len(asked), "queries")
    for q, want in asked.items():
        page = jump_to.body(_index(), q, onedoor=False, public=False)
        for group in ("runs", "pipelines", "comparisons", "pages"):
            assert _hrefs(page, group) == want.get(group, []), (q, group)


def test_a_key_is_found_by_its_start_only_and_a_short_one_not_at_all(examined):
    from onetrace_console import jump_to

    examined(2, "queries")
    assert _hrefs(jump_to.body(_index(), C[:4], onedoor=False, public=False), "runs") == []
    assert _hrefs(jump_to.body(_index(), C[10:20], onedoor=False, public=False), "runs") == []


def test_with_nothing_asked_it_lists_the_pages_the_pipelines_and_the_newest_runs(examined):
    from onetrace_console import jump_to
    from onetrace_console.frame import items

    page = jump_to.body(_index(), "", onedoor=False, public=False)
    examined(4, "groups")
    assert _hrefs(page, "pages")[: len(items(False))] == [href for _, href, _ in items(False)]
    assert _hrefs(page, "pipelines") == ["pipeline-p3.html", "pipeline-p12.html"]
    assert _hrefs(page, "runs") == [f"runs/{C}/case.html", f"runs/{B}/compared.html", f"runs/{A}/case.html"]
    assert _hrefs(page, "comparisons") == []


def test_it_names_only_what_the_index_it_is_given_holds(examined):
    """A team's console serves Jump to with the team's index (`index_source.read`, as Runs and Search): what that index
    doesn't hold, Jump to can't name."""
    from onetrace_console import jump_to

    theirs = _index()
    ours = {"runs": [r for r in theirs["runs"] if r["key"] == C], "comparisons": []}
    page = jump_to.body(ours, "refund", onedoor=False, public=False)
    examined(1, "a team's index")
    assert "refund-closed" not in page and A not in page and B not in page and D not in page
    assert "No matches" in _text(page)


def test_a_long_list_says_how_many_more_there_are(examined):
    from onetrace_console import jump_to

    index = {
        "runs": [
            {"key": f"{i:064x}", "run_id": f"nightly-{i:04d}", "pipeline_label": "P1", "order": i} for i in range(45)
        ],
        "comparisons": [],
    }
    page = jump_to.body(index, "nightly", onedoor=False, public=False)
    examined(1, "a long list")
    assert len(_hrefs(page, "runs")) == jump_to.MOST
    assert f"{45 - jump_to.MOST} more runs match" in _text(page)


def test_no_index_is_said(examined):
    from onetrace_console import jump_to

    examined(1, "no index")
    page = jump_to.body(None, "settings", onedoor=False, public=False)
    assert "holds no index of its runs yet" in _text(page)
    assert _hrefs(page, "pages") == ["/settings.html"]


def _get(base: str, path: str) -> tuple[int, dict, str]:
    u = urlparse(base)
    conn = http.client.HTTPConnection(u.hostname, u.port, timeout=20)
    conn.request("GET", path)
    r = conn.getresponse()
    return r.status, dict(r.getheaders()), r.read().decode("utf-8")


def test_a_served_page_has_jump_to_the_keys_and_copy_link(server, examined):
    from onetrace_console import jump_to

    base, _ = server
    paths = ("/", "/runs", "/jump?q=refund", "/shortcuts")
    examined(len(paths), "served pages")
    for path in paths:
        status, _headers, page = _get(base, path)
        assert status == 200, path
        assert page.count('href="/jump" data-jump') == 1, path
        assert page.count('popovertarget="frame-keys" aria-label="Keyboard shortcuts"') == 1, path
        assert page.count('id="frame-keys" popover') == 1, path
        assert page.count("data-copy-view data-view-params") == 1, path
        assert re.search(r"<button [^>]*data-copy-view[^>]*\bhidden\b", page), "shown by the script only"
        assert page.count(jump_to.SCRIPT) == 1, path


def test_jump_to_answers_its_query_and_keeps_it_in_its_box(server, examined):
    base, _ = server
    status, _h, page = _get(base, "/jump?q=settings")
    examined(1, "a query")
    assert status == 200
    assert '<input type="search" name="q" value="settings"' in page
    assert _hrefs(page, "pages") == ["/settings.html"]


def test_a_sealed_page_s_frame_is_unchanged(examined):
    from onetrace_console import frame
    from onetrace_console.viewer.page import FRAME_NAV

    page = f"<html><body><nav>{FRAME_NAV}</nav><p>A run.</p></body></html>"
    with frame.rendering(onedoor=False, sign_in=False):
        sealed = frame.fill_sealed(page, "runs/x/case.html", sealed=False)
    examined(1, "a sealed page")
    assert "data-jump" not in sealed and "frame-keys" not in sealed and "data-copy-view" not in sealed
    assert sealed == page.replace(
        FRAME_NAV,
        frame.nav("runs/x/case.html", onedoor=False, foot=frame.sealed_footer(False)),
    )


def test_a_page_already_framed_is_served_as_it_is(examined):
    from onetrace_console import frame

    page = b"<html><body><nav>sealed frame</nav></body></html>"
    examined(1, "a sealed page served")
    assert frame.fill(page, "runs/x/case.html", onedoor=False, user=None) == page


def test_a_view_link_holds_the_page_s_own_parameters_alone(examined):
    from onetrace_console import jump_to, runs_page, search_page

    examined(5, "pages")

    def params(rel: str) -> list[str]:
        m = re.search(r'data-view-params="([^"]*)"', jump_to.controls(rel))
        assert m, rel
        return m.group(1).split()

    assert params("runs") == ["q", "page", *(p for p, _f, _l in runs_page.FILTERS), *runs_page.PAIR_PARAMS]
    assert params("search") == ["q", "run"] and search_page.PATH == "search"
    assert params("jump") == ["q"]
    assert params("home.html") == [] and params("runs/x/case.html") == []


def test_the_shortcuts_page_and_the_frame_s_list_say_the_same_keys(examined):
    from onetrace_console import jump_to

    page = _text(jump_to.shortcuts_page())
    overlay = _text(jump_to.overlay())
    examined(len(jump_to.KEYS), "keys")
    for keys, words in jump_to.KEYS:
        assert keys in page and words in page, keys
        assert keys in overlay and words in overlay, keys
    assert 'href="/shortcuts" data-keys-page' in jump_to.overlay()


def test_a_signed_in_viewer_may_open_both_pages_and_jump_to_is_scoped_by_run(examined):
    """Jump to reads the index, so each team's is its own; the shortcuts page reads no run."""
    from onetrace_console import roles

    examined(2, "routes")
    assert roles.required_role("GET", "/jump", rel_for_get="jump") == roles.VIEWER
    assert roles.required_role("GET", "/shortcuts", rel_for_get="shortcuts") == roles.VIEWER
    assert roles.team_rule("GET", "/jump", rel_for_get="jump") == roles.SCOPED_BY_RUN
    assert roles.team_rule("GET", "/shortcuts", rel_for_get="shortcuts") == roles.DRAWS_NOTHING


#: A page sealed from the same input, in each frame a sealed page can have, as the console drew it before Jump to came
#: (commit 0e6dc33e, the version pinned): its sha256. Jump to changes no byte of a sealed page; a change to the sealed
#: frame that does is made on purpose, with these.
#: 1.0.1, on purpose: the sidebar's label (`frame.WORKSPACE`) heads the links in a page sealed from now on; taken out,
#: each page below is byte for byte the one pinned before (`test_frame_sidebar`). A page sealed before is never redrawn.
#: 1.0.1, on purpose: the frame's line "Sealed …; menu and footer as they were then" sits in the foot, under the mode's
#: box (`frame.fill_sealed`); moved back before the foot, each page is byte for byte the one pinned in
#: SEALED_BEFORE_FOOT.
#: 1.1, on purpose: the sidebar's Chip glossary item (`glossary_page`) follows Settings in a page sealed from now on;
#: taken out, each page is byte for byte the one pinned in SEALED_BEFORE_GLOSSARY.
#: 1.1, on purpose: the sidebar's Follow-ups item (`followups_page`) sits between Incidents and Authorization in a page
#: sealed from now on, with no count (a sealed page reads no store); taken out, each page is byte for byte the one
#: pinned in SEALED_BEFORE_FOLLOWUPS.
SEALED_BEFORE = {
    "local": "2afa8d3c64e1bd9fb097abe543247c91e779f2d5d2817d01a2e2a438dd656810",
    "signed-in": "5295f9d9e7a949c055f36b8d45201c561c2925e6b4e26cad876edbf15805a639",
    "public": "02871bd304d4eedc1b26285ba7b1cdc3993fea61c0aebe2ad125d41d4bc71743",
    "team": "5d4e2ba9071f90b92e7972288cfaf9c3d685edfa7a813ba4264c587b624a217f",
}
WORKSPACE_LABEL = '<p class="nav-label" data-frame="label">Workspace</p>'
FOLLOWUPS_ITEM = '<a href="/followups.html">Follow-ups</a>'
#: Before the Follow-ups item.
SEALED_BEFORE_FOLLOWUPS = {
    "local": "afead8af831ddff264609f1c8cc463f1a9a00a41b91936b9785efc594318ecb9",
    "signed-in": "f67abc308066522aff799eff56e0470c0f3b01e5e076c8a81bf203eaac882516",
    "public": "497d9151d0cb913405ad95534e10ce1f1910cb0906784656371d12c8713f336b",
    "team": "8c82862fd4cba3051aceac094b401ba14796f8bc35126ed829a585bf45ab23d3",
}
GLOSSARY_ITEM = '<a href="/glossary.html">Chip glossary</a>'
#: Before the Chip glossary item.
SEALED_BEFORE_GLOSSARY = {
    "local": "cf4b49dbf3c0b884a5da00de4a6dea9a375467e2842d1af0d80e1017a3e3567a",
    "signed-in": "b3dbbddeebe52417a05783f9eead6caa4cd36dc9f78cb0e41da3c7a9c12156ab",
    "public": "16107ea88fddbed64acd23abf170243b57bf21b208c14d659d9e94d1b4d5bbb8",
    "team": "d9a27be402fa08378cb9d31586e730e1d4f41fba1ea3aaf4164f8d3bb7613872",
}
#: Before the line moved into the foot.
SEALED_BEFORE_FOOT = {
    "local": "f658b1eab9b529fcfb6abc3136a14a50cddaabdeb2a595a6b995b1e268536123",
    "signed-in": "6632488269acfb67cf70d328641397bc413e65051445ac30190013af961e0eba",
    "public": "fca13bb11dba1321a1ea8ee670a03bf1276b7e017bfd3bb76f009ff422080b09",
    "team": "69cdd578b0a9eca8bcbd80eed21713f61b3742e76d2c6fa6e3e4bc652a39bf73",
}
#: Before the label, as Jump to left them: each page with the line moved back and the label taken out hashes to its
#: value here.
SEALED_BEFORE_LABEL = {
    "local": "9d4309da144400d2755d14e7068996f671b440a24447196215f1a43c21be831f",
    "signed-in": "875145fe3dacbf49aa8f8354bb48e141b71a7c393e94af27b593b70d566c78bd",
    "public": "66303d68bba31b92ee6feef541668f7b4d0f7575ad74d9ec043e0f7f362e5638",
    "team": "8dc12ecf83214e517df1278da878668a287c1c120da8a7136c8fe4f86ca57b78",
}
SEALED_IN = {
    "local": {"onedoor": False, "sign_in": False},
    "signed-in": {"onedoor": True, "sign_in": True},
    "public": {"onedoor": False, "sign_in": False, "public": True},
    "team": {"onedoor": False, "sign_in": True, "team": "blue"},
}


@pytest.mark.parametrize("which", sorted(SEALED_BEFORE))
def test_a_page_sealed_from_the_same_input_is_byte_for_byte_as_before_jump_to(which, monkeypatch, examined):
    import hashlib

    from onetrace_console import frame
    from onetrace_console.render import _document

    monkeypatch.setattr(frame, "__version__", "0.0.0")
    page = _document("A sealed run page", '<div class="cp"><h1>A run</h1><p>What it recorded.</p></div>')
    with frame.rendering(**SEALED_IN[which]):
        sealed = frame.fill_sealed(page, f"runs/{C}/case.html", sealed_at="2026-11-01T00:00:00+00:00")
    examined(1, f"a page sealed, {which}")
    assert "data-jump-to" not in sealed and "frame-keys" not in sealed and "data-copy-view" not in sealed
    #: 1.1.1's three group labels set back to the one label there was: the page is then the one sealed before.
    for n, word in enumerate(frame.GROUPS.values()):
        label = f'<p class="nav-label" data-frame="label">{word}</p>'
        assert sealed.count(label) == 1, word
        sealed = sealed.replace(label, "" if n else WORKSPACE_LABEL)
    assert hashlib.sha256(sealed.encode("utf-8")).hexdigest() == SEALED_BEFORE[which]
    assert sealed.count(FOLLOWUPS_ITEM) == 1
    sealed = sealed.replace(FOLLOWUPS_ITEM, "", 1)
    assert hashlib.sha256(sealed.encode("utf-8")).hexdigest() == SEALED_BEFORE_FOLLOWUPS[which]
    assert sealed.count(GLOSSARY_ITEM) == 1
    sealed = sealed.replace(GLOSSARY_ITEM, "", 1)
    assert hashlib.sha256(sealed.encode("utf-8")).hexdigest() == SEALED_BEFORE_GLOSSARY[which]
    line = re.search(r'<p data-sealed-frame="">.*?</p>', sealed, re.S)
    assert line and sealed.index("<footer>") < line.start()
    back = sealed.replace(line.group(0), "", 1).replace("<footer>", line.group(0) + "<footer>", 1)
    assert hashlib.sha256(back.encode("utf-8")).hexdigest() == SEALED_BEFORE_FOOT[which]
    assert back.count(WORKSPACE_LABEL) == 1
    assert hashlib.sha256(back.replace(WORKSPACE_LABEL, "").encode("utf-8")).hexdigest() == SEALED_BEFORE_LABEL[which]


@pytest.mark.parametrize("local", [True, False])
def test_every_inline_script_on_a_served_page_is_in_the_policy_by_its_own_hash(local, examined):
    """The keys' script is allowed as every other is, by its own hash; the policy is no wider for it."""
    import base64
    import hashlib

    from onetrace_console import frame
    from onetrace_console.public import content_security_policy
    from onetrace_console.render import _document
    from tests.test_csp import policy_problems

    policy = content_security_policy(local=local)
    served = frame.fill(_document("A page", "<p>x</p>").encode(), "runs", onedoor=False, user=None, public=not local)
    scripts = re.findall(r"<script>(.*?)</script>", served.decode("utf-8"), re.S)
    hashes = ["'sha256-" + base64.b64encode(hashlib.sha256(s.encode()).digest()).decode() + "'" for s in scripts]
    from onetrace_console import jump_to

    examined(len(hashes), "inline scripts on a served page")
    assert jump_to.SCRIPT.removeprefix("<script>").removesuffix("</script>") in scripts
    assert [h for h in hashes if h not in policy] == []
    assert policy_problems(policy, local=local) == []
    script_src = policy.split("script-src", 1)[1].split(";")[0].split()
    assert all(s.startswith("'sha256-") for s in script_src), script_src


@pytest.mark.parametrize("local", [True, False])
def test_the_script_runs_by_its_hash_in_both_policies(local, examined):
    from onetrace_console import jump_to
    from onetrace_console.public import _script_hash, content_security_policy

    examined(1, "policy")
    assert _script_hash(jump_to.SCRIPT) in content_security_policy(local=local)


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

with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(permissions=["clipboard-read", "clipboard-write"])
    page = ctx.new_page()
    for name, key in (("Control+K", "Control+k"), ("Meta+K", "Meta+k")):
        page.goto(ORIGIN + "/runs?q=refund#top")
        page.keyboard.press(key)
        page.wait_for_url(ORIGIN + "/jump", timeout=5000)
        out[name] = page.url
    page.goto(ORIGIN + "/runs")
    page.keyboard.press("?")
    out["? opens the list"] = page.evaluate('() => document.getElementById("frame-keys").matches(":popover-open")')
    page.keyboard.press("Escape")
    out["Escape closes it"] = page.evaluate('() => document.getElementById("frame-keys").matches(":popover-open")')
    page.goto(ORIGIN + "/runs")
    page.focus("input[name=q]")
    page.keyboard.press("/")
    page.keyboard.press("?")
    out["typing stays"] = [page.url, page.input_value("input[name=q]")]
    page.goto(ORIGIN + "/runs?q=refund&verdict=FAIL&utm=x&session=y#row-3")
    out["copy shown"] = page.evaluate('() => !document.querySelector("[data-copy-view]").hidden')
    page.click("[data-copy-view]")
    page.wait_for_timeout(300)
    out["copied"] = page.evaluate("() => navigator.clipboard.readText()")
    out["said"] = page.evaluate('() => document.querySelector("[data-copy-said]").textContent')
    page.goto(ORIGIN + "/home.html?q=x#y")
    page.click("[data-copy-view]")
    page.wait_for_timeout(300)
    out["copied, a page with no parameters"] = page.evaluate("() => navigator.clipboard.readText()")
    print(json.dumps(out))
    b.close()
"""


def _browser_pages() -> dict[str, str]:
    from onetrace_console import frame
    from onetrace_console.render import _document

    def framed(rel: str, body: str) -> str:
        return frame.fill(_document("A page", body).encode(), rel, onedoor=False, user=None).decode()

    return {
        frame.STYLESHEET: frame.stylesheet().decode("utf-8"),
        "/runs": framed("runs", '<form><input type="search" name="q" value=""></form><p>Runs.</p>'),
        "/jump": framed("jump", "<p>Jump to.</p>"),
        "/home.html": framed("home.html", "<p>Overview.</p>"),
    }


@pytest.mark.browser
@pytest.mark.skipif(
    not BROWSER_PYTHON, reason="ONETRACE_BROWSER_PYTHON names no Python with Playwright's Chromium (the gate sets it)"
)
def test_in_a_browser_the_keys_go_where_they_say_and_copy_link_copies_the_view(tmp_path, examined):
    pages = tmp_path / "pages.json"
    pages.write_text(json.dumps(_browser_pages()), encoding="utf-8")
    script = tmp_path / "keys.py"
    script.write_text(SCRIPT, encoding="utf-8")
    done = subprocess.run([BROWSER_PYTHON, str(script), str(pages)], capture_output=True, text=True, timeout=600)
    assert done.returncode == 0, done.stderr[-3000:]
    got = json.loads(done.stdout)
    examined(len(got), "browser readings")
    origin = got["Control+K"].rsplit("/jump", 1)[0]
    assert got["Control+K"] == got["Meta+K"] == origin + "/jump", got
    assert got["? opens the list"] is True and got["Escape closes it"] is False, got
    assert got["typing stays"] == [origin + "/runs", "/?"], got
    assert got["copy shown"] is True, got
    assert got["copied"] == origin + "/runs?q=refund&verdict=FAIL", got
    assert got["said"] == "Link to this view copied", got
    assert got["copied, a page with no parameters"] == origin + "/home.html", got
