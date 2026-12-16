"""Whether neighbours are on for a store, with which embedder, and who confirmed it: one file in the
store's neighbours/ folder, `setting.json`. No file, or one this version does not read: off.

Turning on is one confirmed act (`turn_on`): the confirmation names the embedder (the model and its
revision, or the endpoint and its model) and says that kept inputs will be embedded, and the file keeps
those words as they were confirmed. For the local model its files are fetched then, each checked by its
sha256 (`embedder.fetch`), and the setting is written only once they all match. Turning off (`turn_off`)
writes an "off" choice in the same file, so the console does not turn it on again by default; the embedder's files
and the recorded embedding runs stay, and say nothing until it is on again.
"""

from __future__ import annotations

import json
import threading
from datetime import UTC, datetime
from pathlib import Path

FORMAT = "onetrace-console-neighbours-setting/0.1"
FILE = "setting.json"
#: On by default (1.2): a store where no one has chosen is turned on with the local default model when the console
#: starts (`serve`), confirmed in these words, `confirmation(DEFAULT_CHOICE)`, by the console itself.
DEFAULT_CHOICE = {"kind": "local", "model": "all-MiniLM-L6-v2"}
DEFAULT_WHO = "the console, on by default"
#: Why the default's fetch turned nothing on: an Off was written while it ran (`turn_on(..., unless_chosen=True)`).
OFF_DURING_FETCH = "turned off while the default model was fetched; it stays off"
#: Held while the file is read and written, so that an Off and the end of the default's fetch never cross.
_WRITE = threading.Lock()


def _path(store) -> Path:
    from onetrace_console.neighbours import FOLDER

    return Path(store.root) / FOLDER / FILE


def confirmation(chosen: dict) -> str:
    """The words a person confirms, naming what will see the kept inputs and where it runs."""
    if chosen.get("kind") == "endpoint":
        return (
            f"Kept inputs and kept outputs will be sent to the endpoint {chosen['base_url']} "
            f"(model {chosen['model']}), which you named, to be embedded there. Its files are not "
            f"fetched or checked by this console."
        )
    from onetrace_console.neighbours.embedder import MODELS

    m = MODELS[chosen["model"]]
    return (
        f"The model {m.repo} at revision {m.revision} will be fetched once to this machine, each file "
        f"checked by its sha256, and kept inputs and kept outputs will be embedded on this machine."
    )


def read(store) -> dict | None:
    """The setting, where neighbours are on; None where they are off."""
    try:
        from onetrace_console.bounded_json import load_json_bounded

        got = load_json_bounded(_path(store).read_text(encoding="utf-8"), FILE)
    except (OSError, ValueError, UnicodeDecodeError, RecursionError):
        return None
    if not isinstance(got, dict) or got.get("format") != FORMAT or not isinstance(got.get("embedder"), dict):
        return None
    return got


def chosen(store) -> bool:
    """Someone has chosen for this store, on or off: the setting's file is there. Where no one has, the console turns
    neighbours on by default."""
    return _path(store).is_file()


def choose(form: dict) -> dict:
    """The embedder a setup form names: the local default, the local alternate, or an endpoint."""
    from onetrace_console.neighbours.embedder import DEFAULT, MODELS, Refused, endpoint_problem

    kind = form.get("embedder", DEFAULT)
    if kind in MODELS:
        return {"kind": "local", "model": kind}
    if kind == "endpoint":
        base_url, model = form.get("base_url", "").strip(), form.get("model", "").strip()
        problem = endpoint_problem(base_url, model)
        if problem:
            raise Refused(problem)
        return {"kind": "endpoint", "base_url": base_url.rstrip("/"), "model": model}
    raise Refused(f"no embedder is named {kind!r}")


def turn_on(store, chosen: dict, *, who: str, confirmed: str, get=None, unless_chosen: bool = False) -> dict:
    """Turn neighbours on with `chosen`, after `confirmed` -- the exact words `confirmation` gives for
    it -- fetching and checking the local model's files first. Refused, with nothing written, otherwise.
    `unless_chosen`: the default's own turning on, refused (`OFF_DURING_FETCH`) where someone chose since it
    started, as the file is written: an Off during the default's fetch wins."""
    from onetrace_console.neighbours import embedder
    from onetrace_console.store import _atomic_write

    said = confirmation(chosen)
    if confirmed != said:
        raise embedder.Refused("the confirmation does not name this embedder; nothing was turned on")
    if chosen["kind"] == "local":
        model = embedder.MODELS[chosen["model"]]
        embedder.fetch(embedder.models_root(store), model, **({"get": get} if get else {}))
    entry = {
        "format": FORMAT,
        "embedder": chosen,
        "who": who,
        "confirmed": said,
        "when": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    path = _path(store)
    path.parent.mkdir(parents=True, exist_ok=True)
    with _WRITE:
        if unless_chosen and path.is_file():  # `chosen(store)`, which the argument's name hides here
            raise embedder.Refused(OFF_DURING_FETCH)
        _atomic_write(path, (json.dumps(entry, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8"))
    return entry


def turn_off(store) -> bool:
    """Off, and kept off: the file says so, so the console does not turn it on again by default. Whether it was on."""
    from onetrace_console.store import _atomic_write

    path = _path(store)
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = {"format": FORMAT, "off": True, "when": datetime.now(UTC).isoformat(timespec="seconds")}
    with _WRITE:
        was = read(store) is not None
        _atomic_write(path, (json.dumps(entry, indent=1, sort_keys=True) + "\n").encode("utf-8"))
    return was
