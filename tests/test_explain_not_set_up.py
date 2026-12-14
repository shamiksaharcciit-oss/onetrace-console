"""Explain reads "not set up" while its configuration file is missing, whatever its key variable holds.

On Azure the key arrives as `ONETRACE_EXPLAIN_KEY` from Key Vault and the model in `explain.toml` on the data share; the
key alone sets nothing up. (The templates' and the guide's part is tests/test_azure_explain_neighbours.py, which reads
them.)
"""

from __future__ import annotations


def test_explain_reads_not_set_up_with_the_key_variable_set_and_explain_toml_missing(tmp_path, monkeypatch):
    from onetrace_console import explain, settings_menu

    monkeypatch.setattr(explain, "command", lambda: "/usr/bin/onetrace-explain")
    monkeypatch.setenv("ONETRACE_EXPLAIN_KEY", "a value the console never reads")
    monkeypatch.setenv("ONETRACE_EXPLAIN_CONFIG", str(tmp_path / "explain" / "explain.toml"))
    row = settings_menu._explain_row()
    assert row.words == "Explain: not set up" and row.state == "off", row
