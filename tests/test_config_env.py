"""Settings from the environment (`config_env`, read by `config.load_from_env`): each setting by its variable, read as
its own type and over the file's value; a variable with the prefix that names no setting refused; the variables that
are each for one thing, and those a setting names for a secret, never read as settings; and the start says which
settings a variable gave, never their values."""

from __future__ import annotations

import json

import pytest

from onetrace_console import config_env
from onetrace_console.config import Config, ConfigError, load_from_env


@pytest.fixture
def clean(monkeypatch):
    import os

    for name in list(os.environ):
        if name.startswith(config_env.PREFIX):
            monkeypatch.delenv(name)
    return monkeypatch


def test_a_setting_comes_from_its_variable_as_its_own_type(clean, examined):
    clean.setenv("ONETRACE_CONSOLE_PORT", "9090")
    clean.setenv("ONETRACE_CONSOLE_HOST", "0.0.0.0")
    clean.setenv("ONETRACE_CONSOLE_SIGN_IN__SESSION_IDLE_TIMEOUT_SECONDS", "600")
    clean.setenv("ONETRACE_CONSOLE_PUBLIC", "true")
    config = load_from_env()
    examined(4, "settings from variables")
    assert (config.port, config.host, config.public) == (9090, "0.0.0.0", True)
    assert config.sign_in["session_idle_timeout_seconds"] == 600
    assert config.sign_in["session_absolute_timeout_seconds"] == Config().sign_in["session_absolute_timeout_seconds"]


def test_a_variable_overrides_the_file_and_the_file_keeps_the_rest(clean, tmp_path):
    f = tmp_path / "console.json"
    f.write_text(json.dumps({"port": 8181, "store_root": "/srv/store"}), encoding="utf-8")
    clean.setenv("ONETRACE_CONSOLE_CONFIG", str(f))
    clean.setenv("ONETRACE_CONSOLE_PORT", "9191")
    config = load_from_env()
    assert (config.port, config.store_root) == (9191, "/srv/store")


@pytest.mark.parametrize(
    "name, value, said",
    [
        ("ONETRACE_CONSOLE_PROT", "9090", "ONETRACE_CONSOLE_PROT names no setting"),
        ("ONETRACE_CONSOLE_SIGN_IN__NOT_A_KEY", "1", "names no setting"),
        ("ONETRACE_CONSOLE_PORT", "eighty", "ONETRACE_CONSOLE_PORT must be a whole number"),
        ("ONETRACE_CONSOLE_PUBLIC", "yes", "ONETRACE_CONSOLE_PUBLIC must be true or false"),
    ],
)
def test_a_variable_that_names_no_setting_or_is_not_its_type_is_refused(clean, name, value, said):
    clean.setenv(name, value)
    with pytest.raises(ConfigError, match=said):
        load_from_env()


def test_the_variables_each_for_one_thing_and_a_named_secret_are_never_settings(clean, tmp_path, examined):
    for rest in config_env.NOT_SETTINGS - {"CONFIG"}:
        clean.setenv(config_env.PREFIX + rest, "anything")
    examined(len(config_env.NOT_SETTINGS) - 1, "variables each for one thing")
    assert load_from_env() == Config()
    f = tmp_path / "console.json"
    f.write_text(
        json.dumps({"sign_in": {"oidc": {"client_secret_env": "ONETRACE_CONSOLE_ENTRA_SECRET"}}}), encoding="utf-8"
    )
    over, used = config_env.overlay({"ONETRACE_CONSOLE_ENTRA_SECRET": "s3cr3t"}, Config(), json.loads(f.read_text()))
    assert (over, used) == ({}, [])


def test_the_start_says_which_settings_a_variable_gave_and_never_their_values(clean):
    over, used = config_env.overlay({"ONETRACE_CONSOLE_PORT": "9090", "OTHER": "x"}, Config())
    assert over == {"port": 9090}
    assert config_env.said(used) == ["setting port: from the environment (ONETRACE_CONSOLE_PORT)"]
    assert "9090" not in "".join(config_env.said(used))


def test_the_last_load_keeps_which_settings_a_variable_gave(clean):
    clean.setenv("ONETRACE_CONSOLE_PORT", "9090")
    load_from_env()
    assert config_env.LAST == [("port", "ONETRACE_CONSOLE_PORT")]
    clean.delenv("ONETRACE_CONSOLE_PORT")
    load_from_env()
    assert config_env.LAST == []
