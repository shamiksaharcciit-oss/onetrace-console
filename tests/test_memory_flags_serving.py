"""Serving a run's memory-flags file, the Memory tab's download, on a console with teams.

One role row, `^memory-flags/[0-9a-f]{64}\\.json$`, a viewer's, scoped by run as the Memory tab's own:

1. A viewer of one team asking for another team's run's file gets what a run they can't see gets, byte for byte: the
   answer for a key no store holds.
2. Any other name under `memory-flags/` is refused as any route the table doesn't name: a wrong length, uppercase hex,
   another extension, `..`, a nested path.
3. The file is served as JSON (`application/json`, `nosniff`), its bytes exactly as drawn: never filled as a page.
4. A team set's files are drawn from that team's store alone: each names, in `covers` and `flags`, only that team's runs.

The console is tests/test_team_serving.py's: a copy of the public demo with its runs split between two teams.
"""

from __future__ import annotations

import json
import urllib.error

from tests.test_team_pages import A, B
from tests.test_team_serving import UNKNOWN, console, same_as_unknown, session  # noqa: F401  (a fixture)


def _ask(base: str, path: str, headers: dict) -> tuple[int, bytes, str | None, str | None]:
    """(status, body, Content-Type, X-Content-Type-Options), through the suite's own request helper."""
    from tests.test_signin_flow import _get

    try:
        status, body, h, _ = _get(base, path, headers=headers)
    except urllib.error.HTTPError as e:
        status, body, h = e.code, e.read(), dict(e.headers)
    return status, body, h.get("Content-Type"), h.get("X-Content-Type-Options")


def _files(store_root, team: str):
    """{run key: path} of the memory-flags files drawn in `team`'s set."""
    from onetrace_console import memory_flags
    from onetrace_console.serve import _pages, team_set

    folder = _pages(team_set(store_root, team)) / memory_flags.FOLDER
    return {p.stem: p for p in sorted(folder.glob("*.json"))}


def test_another_team_s_run_file_answers_as_a_run_no_store_holds(console, examined):  # noqa: F811
    from onetrace_console.serve import Handler

    base, _store, views, _config = console
    alpha = _files(Handler.store_root, A)
    assert alpha, "team A's set holds a memory-flags file"
    key = sorted(alpha)[0]
    path = f"/memory-flags/{key}.json"
    beta = session("viewer", (B,))
    outside = _ask(base, path, beta)
    unknown = _ask(base, f"/memory-flags/{UNKNOWN}.json", beta)
    examined(2, "a run file of another team's, and one of a run no store holds")
    assert outside[0] == 404 and outside[1] == f"not rendered: memory-flags/{key}.json\n".encode()
    assert same_as_unknown(outside[:3], unknown[:3], key, UNKNOWN)
    assert _ask(base, path, session("viewer", (A,)))[0] == 200


#: Names under memory-flags/ that are not a run's file: each refused as a route the table doesn't name.
NOT_A_FILE = {
    "a key one short": "memory-flags/" + "a" * 63 + ".json",
    "a key one long": "memory-flags/" + "a" * 65 + ".json",
    "uppercase hex": "memory-flags/" + "A" * 64 + ".json",
    "another extension": "memory-flags/" + "a" * 64 + ".html",
    "a nested path": "memory-flags/x/" + "a" * 64 + ".json",
}


def test_any_other_name_under_the_folder_is_refused_as_a_route_the_table_doesn_t_name(console, examined):  # noqa: F811
    base, _store, _views, _config = console
    viewer = session("viewer", (A,))
    plain = _ask(base, "/no-such-route", viewer)
    got = {what: _ask(base, "/" + name, viewer) for what, name in NOT_A_FILE.items()}
    examined(len(got), "names under memory-flags/ that are not a run's file")
    assert plain[0] in (403, 404) and plain[2] != "application/json"
    refused = {what: (g[0], g[2]) for what, g in got.items()}
    assert refused == {what: (plain[0], plain[2]) for what in NOT_A_FILE}, refused


def test_a_way_up_from_the_folder_is_refused_as_any_way_up_is(console, examined):  # noqa: F811
    base, _store, _views, _config = console
    viewer = session("viewer", (A,))
    up = _ask(base, "/memory-flags/../home.html", viewer)
    elsewhere = _ask(base, "/runs/../home.html", viewer)
    examined(1, "memory-flags/../home.html")
    assert up[0] in (400, 404) and up[:3] == elsewhere[:3]


def test_the_file_is_json_with_nosniff_and_exactly_the_bytes_drawn(console, examined):  # noqa: F811
    from onetrace_console.serve import Handler

    base, _store, _views, _config = console
    alpha = _files(Handler.store_root, A)
    key = sorted(alpha)[0]
    status, body, kind, sniff = _ask(base, f"/memory-flags/{key}.json", session("viewer", (A,)))
    examined(1, "a run's memory-flags file, served")
    assert (status, kind, sniff) == (200, "application/json", "nosniff")
    assert body == alpha[key].read_bytes()
    assert b"<html" not in body.lower() and json.loads(body)["format"] == "onetrace-console-memory-flags/1"


def test_a_team_set_s_files_name_only_that_team_s_runs(console, examined):  # noqa: F811
    from onetrace_console.serve import Handler

    _base, _store, views, _config = console
    counted = 0
    for team in (A, B):
        ids = {r.run_id for r in views[team].runs()}
        keys = {r.key for r in views[team].runs()}
        for key, path in _files(Handler.store_root, team).items():
            doc = json.loads(path.read_bytes())
            named = {c["run"] for c in doc["covers"]} | {f["run"] for f in doc["flags"]}
            assert key in keys and named <= ids, (team, key, sorted(named - ids))
            counted += 1
    examined(counted, "memory-flags files over both teams' sets")
    assert counted
