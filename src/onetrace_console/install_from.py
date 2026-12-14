"""How a page tells someone to install this console, or one of its extras, again: from where this console came.

pip writes where it installed a distribution from (`direct_url.json`, PEP 610). Where that is a wheel file, a private
wheel handed over by hand, an install line names that file, so it never fetches another build of the console from
PyPI over it. Installed from an index, or from source, the line names the console as PyPI does, as it always has.
"""

from __future__ import annotations

NAME = "onetrace-console"


def wheel_url() -> str | None:
    """The `file:` address of the wheel this console was installed from; None where it came from an index, from
    source, or where pip recorded nothing."""
    from importlib import metadata

    try:
        said = metadata.distribution(NAME).read_text("direct_url.json")
    except metadata.PackageNotFoundError:
        return None
    from onetrace_console.bounded_json import load_json_bounded

    try:
        doc = load_json_bounded(said, "direct_url.json") if said else None
    except (ValueError, RecursionError):
        return None
    if not isinstance(doc, dict) or "archive_info" not in doc:
        return None
    url = doc.get("url")
    return url if isinstance(url, str) and url.startswith("file:") and url.endswith(".whl") else None


def requirement(extra: str = "") -> str:
    """What `pip install` is given for the console, with `extra` where one is named, quoted for a shell."""
    named = f"{NAME}[{extra}]" if extra else NAME
    url = wheel_url()
    return f'"{named} @ {url}"' if url else (f'"{named}"' if extra else named)


def line(extra: str = "") -> str:
    """The install line: `pip install` and `requirement`."""
    return f"pip install {requirement(extra)}"
