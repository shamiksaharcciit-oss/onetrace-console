"""A run checked again at start-up keeps the check it held, as Check again keeps it.

A changed trust file, time-stamp authority or recipients file has the console check each stored run again when it
starts. The check each run held is kept and listed among its earlier checks (`check_again.FOLDER`), never replaced
unseen.
"""

from __future__ import annotations

import shutil

from tests.test_recipients_file import VECTORS, _stored


def test_a_run_checked_again_at_start_keeps_its_earlier_check(tmp_path, examined):
    from onetrace_console import check_again
    from onetrace_console.config import Config
    from onetrace_console.serve import _render_startup_pages_read

    folder = VECTORS / "A102-real-effected"
    recipients = tmp_path / "trusted-recipients.json"
    shutil.copyfile(folder / "recipients.json", recipients)
    run, store = _stored(folder, tmp_path, None)
    before = (run.check_verdict, run.check_exit, check_again.verifier_of(run, store))
    root = tmp_path / "site"
    root.mkdir()
    _render_startup_pages_read(store, root, Config(recipients_file=str(recipients)))
    kept = check_again.earlier(store, run.key)
    examined(1, "a run checked again at start")
    assert [(k["verdict"], k["exit"], k["verifier"]) for k in kept] == [before]
    assert kept[0]["report"] == run.check_report
