"""A workflow's lock not had in time: the API's documented error, with its reason, naming the workflow's lock.

Without replicas a workflow's copy is in the store folder, each call under the workflow's file lock
(`growth_copy.LOCK_WAIT_SECONDS`). Where another writer holds it longer, the call is refused as the API documents a
copy that can't be written now: 503 `store_unavailable`, nothing kept, with the reason naming the workflow's lock (never
the audit log's). The CLI says the same reason.
"""

from __future__ import annotations


def test_a_lock_not_had_in_time_is_store_unavailable_naming_the_workflow_s_lock(tmp_path, monkeypatch, examined):
    from onetrace_console import growth_copy
    from onetrace_console.audit import _file_lock

    monkeypatch.setattr(growth_copy, "LOCK_WAIT_SECONDS", 0.2)
    wf = growth_copy.Workflow(tmp_path, "claims", None)
    with _file_lock(wf.root.parent / ".claims.lock", 1.0):
        try:
            wf.request_status("req-1", actor="api")
            got: BaseException | None = None
        except Exception as e:  # noqa: BLE001 - the test reads what was raised
            got = e
    examined(1, "a status asked for while another writer holds the workflow's lock")
    assert isinstance(got, growth_copy.GrowthError), repr(got)
    assert (got.status, got.body()) == (
        503,
        {
            "error": "store_unavailable",
            "reason": "another writer held workflow 'claims''s lock for over 0.2 seconds; nothing was kept",
        },
    )
