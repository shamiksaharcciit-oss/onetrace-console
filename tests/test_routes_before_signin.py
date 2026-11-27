"""A request before sign-in learns nothing about which routes exist: with sign-in on and no credential at all, a path
the console's route table names and a path it has never heard of get the same answer, a GET the sign-in page's
redirect and anything else 401, across the table. A signed-in person still meets "no such route" for a made-up one."""

from __future__ import annotations

import pytest

from onetrace_console import roles
from tests.test_roles_enforcement import _sign_in, roles_enabled  # noqa: F401 - the fixture
from tests.test_signin_flow import _get, _post

#: Page shapes the table names, and paths it has never heard of, each checked against the table itself below.
GET_CANDIDATES = (
    "/home.html",
    "/counts.html",
    "/incidents.html",
    "/runs/abc123/case.html",
    "/diff/def456.html",
    "/policy.html",
    "/admin.html",
    "/no-such-page.html",
    "/runs/abc123/no-such-page.html",
    "/wp-login.php",
    "/.git/config",
)
MADE_UP_POSTS = ("/v1/no-such-route", "/admin/delete-everything", "/compare/no-such")


def _known(method: str, path: str) -> bool:
    try:
        roles.required_role(method, path, rel_for_get=path.lstrip("/"))
        return True
    except roles.NoRouteTableEntry:
        return False


def _answer(status, body, headers) -> tuple:
    return status, body, headers.get("Location")


def test_before_sign_in_a_real_path_and_a_made_up_one_get_the_same_answer(roles_enabled, examined):  # noqa: F811
    base, _token = roles_enabled
    gets = {p: _known("GET", p) for p in GET_CANDIDATES}
    assert any(gets.values()) and not all(gets.values()), gets
    posts = {p: True for p in sorted(roles._POST_ROLES)} | {p: False for p in MADE_UP_POSTS}
    assert all(_known("POST", p) for p, k in posts.items() if k) and not any(_known("POST", p) for p in MADE_UP_POSTS)
    examined(len(gets) + len(posts), "routes asked before sign-in")
    got_get = {p: _answer(*_get(base, p)[:3]) for p in gets}
    assert set(got_get.values()) == {(303, b"", "/signin")}, got_get
    got_post = {p: _answer(*_post(base, p, b"")[:3]) for p in posts}
    assert len(set(got_post.values())) == 1, got_post
    assert next(iter(got_post.values()))[0] == 401


def test_a_signed_in_person_still_meets_no_such_route_for_a_made_up_one(roles_enabled, examined):  # noqa: F811
    base, _token = roles_enabled
    session, _csrf = _sign_in(base)
    examined(1, "a made-up path, signed in")
    status, body, _headers, _ = _get(base, "/no-such-page.html", headers={"Cookie": f"onetrace_session={session}"})
    assert status == 404 and b"no such route" in body


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_the_table_still_refuses_what_it_has_never_heard_of(method):
    with pytest.raises(roles.NoRouteTableEntry):
        roles.required_role(method, "/no-such-page.html", rel_for_get="no-such-page.html")
