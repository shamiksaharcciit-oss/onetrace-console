"""A setting that is a string or null takes a variable's value as written: a bare path, a header's name or a team's
name, as an operator writes it in a shell, a compose file or a Helm value. JSON is still read: a quoted string is
that string, and `null` is null.

Before, a setting whose default is null was read as JSON alone, so `ONETRACE_CONSOLE_TRUST_FILE=/data/trust.json`
was refused ("must be JSON") and only `"/data/trust.json"`, quotes included, was taken.
"""

from __future__ import annotations

from dataclasses import fields

import pytest

from onetrace_console import config_env
from onetrace_console.config import Config, ConfigError, load_from_env
from tests.test_config_env import clean  # noqa: F401 - a fixture


def _null_defaults() -> set[str]:
    out: set[str] = set()

    def walk(path: str, value) -> None:
        if isinstance(value, dict):
            for k, v in value.items():
                walk(f"{path}.{k}", v)
        elif value is None:
            out.add(path)

    config = Config()
    for f in fields(config):
        walk(f.name, getattr(config, f.name))
    return out


def _overlay(environ: dict) -> tuple[dict, list] | str:
    """The variables' settings, or the refusal's words."""
    try:
        return config_env.overlay(environ, Config())
    except ValueError as e:
        return str(e)


BARE = {
    "trust_file": "/data/keys/trust.json",
    "recipients_file": "C:\\onetrace\\recipients.json",
    "tsa_cert": "./tsa/cert.pem",
    "compare_cache": "/var/cache/onetrace compared",
    "compare_client_header": "Fly-Client-IP",
    "folder_team": "claims-team",
    "audit.head_location": "/audit-heads",
}


def test_every_setting_whose_default_is_null_is_a_string_setting_listed(examined):
    found = _null_defaults()
    examined(len(found), "settings whose default is null")
    assert found == set(BARE)
    assert getattr(config_env, "STRING_OR_NULL", None) == frozenset(BARE)


@pytest.mark.parametrize("path", sorted(BARE))
def test_a_bare_value_is_taken_as_written(path, examined):
    name = config_env.PREFIX + path.upper().replace(".", "__")
    got = _overlay({name: BARE[path]})
    examined(1, f"a bare value for {path}")
    want: dict = {}
    at = want
    for p in path.split(".")[:-1]:
        at = at.setdefault(p, {})
    at[path.split(".")[-1]] = BARE[path]
    assert got == (want, [(path, name)])


@pytest.mark.parametrize("text, value", [('"/data/keys/trust.json"', "/data/keys/trust.json"), ("null", None)])
def test_json_is_still_read(text, value, examined):
    got = _overlay({"ONETRACE_CONSOLE_TRUST_FILE": text})
    examined(1, "a JSON value for a string-or-null setting")
    assert got == ({"trust_file": value}, [("trust_file", "ONETRACE_CONSOLE_TRUST_FILE")])


def test_a_bare_value_reaches_the_configuration(clean, examined):  # noqa: F811
    #: Only a public console's Compare reads a client-address header.
    clean.setenv("ONETRACE_CONSOLE_PUBLIC", "true")
    clean.setenv("ONETRACE_CONSOLE_COMPARE_CLIENT_HEADER", "Fly-Client-IP")
    try:
        config = load_from_env()
        got: str | None = config.compare_client_header
    except ConfigError as e:
        got = str(e)
    examined(1, "a bare value read through the configuration")
    assert got == "Fly-Client-IP"
