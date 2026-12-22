"""SCIM's records, as a running console reads them on each request (`scim.Directory`), are read again after every
change, also one made inside the same clock tick as the last read. A remove right after an add, within one tick of the
filesystem's clock (Windows: about 15.6 ms), left the folder's mtime as it was, and the removed member kept the team
(windows-noutf8 on dd90a17d, tests/test_scim_teams.py:184). Each test sets the mtimes back as one tick leaves them."""

from __future__ import annotations

import os

X, Y, GID = "a" * 32, "c" * 32, "b" * 32
TEAMS = {"alpha": {"scim_group": "grp-a"}}


def _back(path, st) -> None:
    """`path`'s times as `st` had them: what a change inside one clock tick leaves."""
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns))


def test_a_member_removed_within_the_tick_of_the_last_read_loses_the_team(tmp_path, examined):
    from onetrace_console import scim

    scim.Users(tmp_path).put({"id": X, "externalId": "oid-1", "active": True, "userName": "x@example.test"})
    groups = scim.Groups(tmp_path)
    groups.put({"id": GID, "externalId": "grp-a", "displayName": "A", "members": [X]})
    directory = scim.Directory(tmp_path)
    before = directory.teams_of("tid/oid-1", TEAMS)
    folder = tmp_path / scim.DIRNAME / "groups"
    st = os.stat(folder)
    groups.put({"id": GID, "externalId": "grp-a", "displayName": "A", "members": []})
    _back(folder, st)
    after = directory.teams_of("tid/oid-1", TEAMS)
    examined(2, "the team before the remove, and after it within the same tick")
    assert (before, after) == (("alpha",), ())


def test_a_user_deactivated_within_the_tick_of_the_last_read_is_refused(tmp_path, examined):
    from onetrace_console import scim

    users = scim.Users(tmp_path)
    users.put({"id": X, "externalId": "oid-1", "active": True, "userName": "x@example.test"})
    directory = scim.Directory(tmp_path)
    before = directory.refusal("tid/oid-1", tenant="", required=True)
    folder = tmp_path / scim.DIRNAME / "users"
    st = os.stat(folder)
    users.put({"id": X, "externalId": "oid-1", "active": False, "userName": "x@example.test"})
    _back(folder, st)
    after = directory.refusal("tid/oid-1", tenant="", required=True)
    examined(2, "the sign-in before the deactivation, and after it within the same tick")
    assert (before, after) == (None, "inactive")


def test_a_change_leaving_the_same_name_inode_mtime_and_size_is_seen(tmp_path, examined):
    """ABA: member X replaced by Y (an id of the same length) within one tick, the group's file ending with the name,
    file id (inode), mtime and size the last read saw: an inode freed by one rename-over is taken by the next. Made
    deterministic here: the original inode is kept by a hard link, given the new bytes and renamed back over the file."""
    from onetrace_console import scim

    users = scim.Users(tmp_path)
    users.put({"id": X, "externalId": "oid-x", "active": True, "userName": "x@example.test"})
    users.put({"id": Y, "externalId": "oid-y", "active": True, "userName": "y@example.test"})
    groups = scim.Groups(tmp_path)
    groups.put({"id": GID, "externalId": "grp-a", "displayName": "A", "members": [X]})
    directory = scim.Directory(tmp_path)
    before = directory.teams_of("tid/oid-x", TEAMS)
    folder = tmp_path / scim.DIRNAME / "groups"
    file = folder / f"{GID}.json"
    sf, sd = os.stat(file), os.stat(folder)
    keep = folder / ".kept-original-inode"
    os.link(file, keep)
    groups.put({"id": GID, "externalId": "grp-a", "displayName": "A", "members": [Y]})
    new = file.read_bytes()
    with open(keep, "r+b") as fh:
        fh.write(new)
        fh.truncate()
    os.replace(keep, file)
    _back(file, sf)
    _back(folder, sd)
    now = os.stat(file)
    same = (now.st_ino, now.st_mtime_ns, now.st_size) == (sf.st_ino, sf.st_mtime_ns, sf.st_size)
    after = directory.teams_of("tid/oid-x", TEAMS)
    examined(2, "X's team before the swap, and after a swap leaving the file's name, inode, mtime and size as read")
    assert (before, same, after) == (("alpha",), True, ())
