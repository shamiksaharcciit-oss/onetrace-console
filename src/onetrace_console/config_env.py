"""Settings from the environment (section 5 of `docs/design/service.md`): every setting the configuration file holds
can also come from a variable, `ONETRACE_CONSOLE_` then the setting's path in capitals, nested keys joined by `__`
(`ONETRACE_CONSOLE_PORT`, `ONETRACE_CONSOLE_SIGN_IN__SESSION_IDLE_TIMEOUT_SECONDS`). A variable overrides the file.

- **Its value** is read as the setting's own type, its default's: `true` or `false`, a whole number, a number, a
  string as it is; a list or a mapping as JSON. A setting that is a string or null (`STRING_OR_NULL`: a path, a
  header's name, a team's name) takes its value as written, `/data/trust.json`; JSON is still read there, a quoted
  string as that string and `null` as null (so a path named `null`, or one starting with `"`, is given as a JSON
  string).
- **Refused, as the file's unknown keys are:** a variable with the prefix that names no setting.
- **Not settings:** the variables with the prefix that are each for one thing (`NOT_SETTINGS`), and any variable a
  setting names to hold a secret (a setting ending `_env`).
- **Not the console's** (`SDK_VARIABLES`): the onetrace SDK's own client variables share the prefix, and a shell that
  runs both may hold them. Each is left to the SDK: never read, never refused, and said at start as the SDK's.
- **Said at start** (`said`): each setting a variable gave, by the variable's name, never its value.
"""

from __future__ import annotations

from collections.abc import Mapping

PREFIX = "ONETRACE_CONSOLE_"
#: The settings the last `config.load_from_env` took from variables, each (its path, the variable's name).
LAST: list[tuple[str, str]] = []
#: The onetrace SDK's client variables with the console's prefix, each with what it is for the SDK. Every one the
#: installed SDK names is here (`tests/test_console_starts_beside_the_sdk.py` reads the SDK for them).
SDK_VARIABLES = {"TOKEN": "the token a run sends to a console with"}
#: The SDK's variables the last `overlay` found set, by name: said at start, never read.
LEFT_TO_THE_SDK: list[str] = []
#: The variables with the prefix that are each for one thing, never a setting.
NOT_SETTINGS = frozenset(
    {
        "CONFIG",
        "INDEX__DSN",
        "REPLICAS__DSN",
        "PUBLIC_URL",
        "INSTALL_REPORT",
        "DEMO_URL",
        "CAPTURES_URL",
    }
)


#: The settings whose default is null, each a string or null: a variable's value is taken as written, so a bare path
#: is that path (`tests/test_config_env_bare_strings.py` holds this list to the defaults).
STRING_OR_NULL = frozenset(
    {
        "trust_file",
        "recipients_file",
        "tsa_cert",
        "compare_cache",
        "compare_client_header",
        "folder_team",
        "audit.head_location",
    }
)


def _string_or_null(name: str, text: str):
    """A string-or-null setting's value: JSON where it is a quoted string or `null`, else the text as written."""
    from onetrace_console.bounded_json import load_json_bounded

    if text == "null":
        return None
    if text.startswith('"'):
        value = load_json_bounded(text, name)
        if not isinstance(value, str):
            raise ValueError(f"{name} must be a string, or null")
        return value
    return text


def _secret_names(value) -> set[str]:
    """The variables the settings in `value` name to hold a secret: every value of a key ending `_env`."""
    out: set[str] = set()
    if isinstance(value, Mapping):
        for k, v in value.items():
            if str(k).endswith("_env") and isinstance(v, str) and v:
                out.add(v)
            out |= _secret_names(v)
    elif isinstance(value, list):
        for v in value:
            out |= _secret_names(v)
    return out


def _read(name: str, text: str, default):
    """`text` as the setting's own type, its default's; ValueError where it isn't one."""
    from onetrace_console.bounded_json import load_json_bounded

    if isinstance(default, bool):
        if text not in ("true", "false"):
            raise ValueError(f"{name} must be true or false")
        return text == "true"
    if isinstance(default, int):
        try:
            return int(text)
        except ValueError:
            raise ValueError(f"{name} must be a whole number") from None
    if isinstance(default, float):
        try:
            return float(text)
        except ValueError:
            raise ValueError(f"{name} must be a number") from None
    if isinstance(default, str):
        return text
    try:
        return load_json_bounded(text, name)
    except ValueError:
        raise ValueError(
            f"{name} must be JSON: a list, a mapping, a number, true, false, null or a quoted string"
        ) from None


def overlay(
    environ: Mapping[str, str], defaults, file_data: Mapping | None = None
) -> tuple[dict, list[tuple[str, str]]]:
    """The settings the variables in `environ` give, as the file's nested mapping, and each as (its path, the
    variable's name). ValueError, naming the variable, for one that names no setting or isn't its setting's type."""
    from dataclasses import fields

    keys = {f.name: getattr(defaults, f.name) for f in fields(defaults)}
    secrets = _secret_names(file_data or {}) | _secret_names(keys)
    data: dict = {}
    used: list[tuple[str, str]] = []
    LEFT_TO_THE_SDK.clear()
    for name in sorted(environ):
        if not name.startswith(PREFIX) or name in secrets:
            continue
        rest = name[len(PREFIX) :]
        if rest in NOT_SETTINGS:
            continue
        if rest in SDK_VARIABLES:
            LEFT_TO_THE_SDK.append(name)
            continue
        parts = rest.lower().split("__")
        if any(not p for p in parts) or parts[0] not in keys:
            raise ValueError(f"{name} names no setting")
        default = keys[parts[0]]
        for p in parts[1:]:
            if not isinstance(default, Mapping) or p not in default:
                raise ValueError(f"{name} names no setting")
            default = default[p]
        path = ".".join(parts)
        if path in STRING_OR_NULL:
            value = _string_or_null(name, environ[name])
        else:
            value = _read(name, environ[name], default)
        at = data
        for p in parts[:-1]:
            at = at.setdefault(p, {})
            if not isinstance(at, dict):
                raise ValueError(f"{name} sets a key inside a setting another variable sets whole")
        at[parts[-1]] = value
        used.append((path, name))
    return data, used


def merged(file_data: Mapping, over: Mapping) -> dict:
    """The file's settings with the variables' over them: a nested mapping is merged key by key, anything else
    replaced."""
    out = dict(file_data)
    for k, v in over.items():
        if isinstance(v, Mapping) and isinstance(out.get(k), Mapping):
            out[k] = merged(out[k], v)
        else:
            out[k] = v
    return out


def said(used: list[tuple[str, str]]) -> list[str]:
    """The start's lines: each setting a variable gave, by the variable's name, never its value."""
    return [f"setting {path}: from the environment ({name})" for path, name in used] + [
        f"not read: {name} is onetrace's own ({SDK_VARIABLES[name[len(PREFIX) :]]}), not a console setting"
        for name in LEFT_TO_THE_SDK
    ]
