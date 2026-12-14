"""The read-only public mode: a demo of the console that anyone may open and nobody can change.

Switched on by one configuration key, `"public": true`, or by `onetrace-console demo --public`,
which sets the same key; never a default. A public console:

- refuses every write before it reads a byte of the body: one check at the top of `do_POST`,
  ahead of the routing, so a route added later is refused too (`REFUSAL`, status 403), with one
  exception, Compare on a pipeline's own runs (`visitor_compare`), bounded on every side;
- serves the pages its store already holds and never draws one again -- they are drawn once,
  when the store is built (`onetrace-console demo --public --build <folder>`), and nothing is
  checked, compared or rendered while it serves;
- carries the banner on every page, through the frame (`frame.py`);
- sends the security headers below on every response, its one inline script allowed by hash;
- writes its access log to standard output, one line per request, and nothing to disk, so its
  store can be owned by another user and read-only;
- refuses to start beside sign-in, the onedoor extension, a trust file other than the demo's,
  or a store that holds accounts or tokens -- each said in words, with its fix.
"""

from __future__ import annotations

import base64
import hashlib
import json
import sys
import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from onetrace_console import install_from

#: The answer to every write. Plain words: what this is, and where to go instead.
REFUSAL = (
    "This is a read-only demo of onetrace-console. Nothing can be uploaded or changed "
    "here. Install it to try your own runs: " + install_from.line() + "."
)

#: The banner every page carries in public mode, in the release's own wording.
BANNER = "A read-only demo of onetrace-console. Install it:"
BANNER_COMMAND = install_from.line()
#: What the demo's runs are: said on every page, as the README says it. The count is of what the build serves, its
#: run folders (`served`), and the builder's own pipeline list only where no build is named; never a typed word.
BANNER_RUNS = (
    "Its runs come from {count} small example pipelines, recorded when this demo "
    "was built, with no network calls and no hosted model."
)
#: What the demo runs on request, and its limits: said on every page beside the runs' sentence.
BANNER_COMPARE = (
    "It runs one thing on request: Compare, on a pipeline's page, compares two of that "
    "pipeline's runs here with the SDK's verbs, with no model and no network, at most "
    "{per_minute} new comparisons a minute for everyone."
)
#: A count as the page's words say it.
COUNT_WORDS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")

#: What a public page's footer says its mode is.
FOOTER_MODE = "Read-only demo"


def count_word(n: int) -> str:
    return COUNT_WORDS[n] if n < len(COUNT_WORDS) else str(n)


#: The capture store's own sentence: what it holds, its counts read from its own builder (`demo_store.captures`).
CAPTURES_RUNS = (
    "It holds {runs} runs from {count} small example pipelines whose model calls were captured, recorded when it was "
    "built, with no network calls and no hosted model."
)
#: The store a public console's banner speaks for, by its builder's name: the demo's unless the store being built or
#: served is another's (`speaks_for`); and the build's folder, whose runs the banner counts.
_SPEAKS_FOR: dict = {"name": "demo", "folder": None}


def speaks_for(name: str, folder: Path | None = None) -> None:
    """Make the banner speak for the store whose builder is `name` ("demo" or "captures"), built in `folder`: set where
    a public store is built (`folder_load.build_public`) and where a public console starts, from its build record. With
    no folder, the banner counts the builder's own list."""
    _SPEAKS_FOR["name"], _SPEAKS_FOR["folder"] = name, (Path(folder) if folder is not None else None)


#: The last build's run folders, by its runs folder and that folder's modification time: every page draws the banner.
_SERVED: dict = {}


def served(folder: Path, specs) -> tuple[int, int] | None:
    """(runs, pipelines) a build in `folder` serves: each run folder under its `runs/` (one holding a MANIFEST.json),
    its pipeline the builders' spec names for its folder (`specs`), else its name up to the first hyphen. None where the
    folder holds no runs yet (a build still recording)."""
    runs_dir = Path(folder) / "runs"
    try:
        stamp = (str(runs_dir), runs_dir.stat().st_mtime_ns)
        if _SERVED.get("stamp") == stamp:
            names = _SERVED["names"]
        else:
            names = sorted(p.name for p in runs_dir.iterdir() if (p / "MANIFEST.json").is_file())
            _SERVED.update(stamp=stamp, names=names)
    except OSError:
        return None
    if not names:
        return None
    pipeline = {s.folder: s.pipeline for s in specs}
    return len(names), len({pipeline.get(n, n.split("-", 1)[0]) for n in names})


def recorded_builder(folder: Path) -> str:
    """The builder a public build's record names (`BUILD_RECORD.json`'s `builder`), the demo's where it names none."""
    from onetrace_console.bounded_json import TooDeep, load_json_bounded

    try:
        got = load_json_bounded((folder / "BUILD_RECORD.json").read_text(encoding="utf-8"), "the build record").get(
            "builder"
        )
    except (OSError, ValueError, AttributeError, TooDeep):
        return "demo"
    return got if isinstance(got, str) and got else "demo"


def banner_runs() -> str:
    """The banner's sentence on the runs: the demo's, its count read from the demo's builder; or, for the capture store,
    what it holds, its counts read from its own builder."""
    from onetrace_console import demo_store
    from onetrace_console.demo_store import captures

    folder = _SPEAKS_FOR["folder"]
    if _SPEAKS_FOR["name"] == "captures":
        specs = captures.runs()
        counted = served(folder, specs) if folder is not None else None
        runs, pipelines = counted or (len(specs), len(dict.fromkeys(s.pipeline for s in specs)))
        return CAPTURES_RUNS.format(runs=count_word(runs), count=count_word(pipelines))
    #: What the build serves, counted from its runs: a build from kept runs serves what they hold.
    counted = served(folder, demo_store.runs()) if folder is not None else None
    return BANNER_RUNS.format(count=count_word(counted[1] if counted else len(demo_store.pipeline_names())))


def banner_compare() -> str:
    from onetrace_console.visitor_compare import PER_MINUTE

    return BANNER_COMPARE.format(per_minute=PER_MINUTE)


def _script_hash(script: str) -> str:
    """The CSP hash of one inline script, computed from the script itself."""
    body = script.removeprefix("<script>").removesuffix("</script>")
    return "'sha256-" + base64.b64encode(hashlib.sha256(body.encode("utf-8")).digest()).decode() + "'"


def inline_scripts() -> tuple[str, ...]:
    """Every inline script a page may carry: the print helper on the viewer's pages, the
    Overview's relative times, the watched folder's notice, the theme switch's two, a comparison's tabs, the memory
    graph's hops, and the frame's keys and Copy link (`jump_to`)."""
    from onetrace_console.compare_view import TABS_SCRIPT
    from onetrace_console.frame import THEME_HEAD_SCRIPT, THEME_SCRIPT
    from onetrace_console.jump_to import SCRIPT as KEYS_SCRIPT
    from onetrace_console.memory_graph import HOPS_SCRIPT
    from onetrace_console.viewer.page import PRINT_SCRIPT
    from onetrace_console.words import RELATIVE_TIME_SCRIPT, WATCH_SCRIPT

    return (
        PRINT_SCRIPT,
        RELATIVE_TIME_SCRIPT,
        WATCH_SCRIPT,
        THEME_HEAD_SCRIPT,
        THEME_SCRIPT,
        TABS_SCRIPT,
        HOPS_SCRIPT,
        KEYS_SCRIPT,
    )


def content_security_policy(*, local: bool = False) -> str:
    """Nothing loads but the console's own stylesheet and fonts, the pages' own `<style>`, inline
    images, and the scripts whose hashes are named. A form goes to the console itself only (the
    index's search, and on a public console Compare's picker); no page can frame it. A script runs
    only by its exact hash: never `'unsafe-inline'`, never another host.

    `local`: the console on this machine, which also lets the watched folder's notice ask the
    console itself what it has taken in (`connect-src 'self'`). Nothing else differs."""
    from onetrace_console.benchmark_script import BENCHMARK_SCRIPT
    from onetrace_console.busy_script import BUSY_SCRIPT
    from onetrace_console.compare_script import COMPARE_SCRIPT
    from onetrace_console.compare_with_script import COMPARE_WITH_SCRIPT
    from onetrace_console.expectations_script import EXPECTATIONS_SCRIPT
    from onetrace_console.explain_script import EXPLAIN_SCRIPT
    from onetrace_console.notice_script import NOTICE_SCRIPT
    from onetrace_console.run_lock_script import LOAD_NOT_CLOSED_SCRIPT
    from onetrace_console.token_script import TOKEN_SCRIPT

    #: The explanation panel's, the Compare buttons', the benchmark mark's and the expectations file's
    #: and the tokenizer picker's are a local console's only: a public one has no such button, so its policy
    #: does not name them.
    hashes = " ".join(
        _script_hash(s)
        for s in inline_scripts()
        + (
            (
                EXPLAIN_SCRIPT,
                COMPARE_SCRIPT,
                COMPARE_WITH_SCRIPT,
                BENCHMARK_SCRIPT,
                EXPECTATIONS_SCRIPT,
                TOKEN_SCRIPT,
                LOAD_NOT_CLOSED_SCRIPT,
                NOTICE_SCRIPT,
                BUSY_SCRIPT,
            )
            if local
            else ()
        )
    )
    return (
        "default-src 'none'; style-src 'self' 'unsafe-inline'; font-src 'self'; "
        f"img-src 'self' data:; script-src {hashes}; "
        + ("connect-src 'self'; " if local else "")
        + "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    )


def security_headers() -> tuple[tuple[str, str], ...]:
    """Sent on every response in public mode."""
    return (
        ("X-Frame-Options", "DENY"),
        ("X-Content-Type-Options", "nosniff"),
        ("Cross-Origin-Resource-Policy", "same-origin"),
        ("Referrer-Policy", "no-referrer"),
        ("Strict-Transport-Security", "max-age=31536000"),
        ("Content-Security-Policy", content_security_policy()),
    )


@dataclass(frozen=True)
class Refusal:
    message: str
    fix: str


def demo_trust_bytes() -> bytes:
    """The packaged demo's trust file, the only one a public console may name."""
    from importlib.resources import files

    return (files("onetrace_console") / "demo_store" / "trust.json").read_bytes()


#: A public console that can't read its own store or build record: refused in one line, never a
#: traceback, so the host's log stays the access log and nothing else.
UNREADABLE = (
    "public is true and {path} cannot be read ({why}). A public console checks the demo "
    "it serves against the build record before it starts, and can't check what it can't read."
)
UNREADABLE_FIX = (
    "make the demo's folder readable, not writable, by the user the console runs as "
    "(chmod -R a+rX,a-w <folder>), or build it again with onetrace-console demo "
    "--public --build <folder>."
)


def start_refusal(config, store_root: Path) -> Refusal | None:
    """Why a public console must not start with this configuration and store, or None. A file it
    can't read while checking is a refusal like any other, never an exception."""
    try:
        return _start_refusal(config, store_root)
    except OSError as e:
        return Refusal(
            UNREADABLE.format(path=e.filename or store_root, why=e.strerror or type(e).__name__), UNREADABLE_FIX
        )


def _start_refusal(config, store_root: Path) -> Refusal | None:
    from onetrace_console.serve import ACCOUNTS_DIRNAME, PAGES_DIRNAME, TOKENS_DIRNAME

    if config.sign_in.get("method") == "oidc":
        return Refusal(
            "public is true and sign_in.method is oidc. A public console serves the demo to anyone, with "
            "no sign-in; Entra ID sign-in is for a team's own console.",
            "remove sign_in.method and sign_in.oidc from a public console's configuration, or remove public "
            "to run a team's console with Entra ID sign-in.",
        )
    if config.sign_in.get("enabled"):
        return Refusal(
            "public is true and sign_in.enabled is true. A public console has no accounts and no sign-in.",
            "set sign_in.enabled to false, or remove public.",
        )
    if config.extensions.get("onedoor"):
        return Refusal(
            "public is true and extensions.onedoor is true. A public console serves the demo's runs only.",
            "set extensions.onedoor to false, or remove public.",
        )
    trust = config.trust_file
    try:
        same = trust is not None and Path(trust).read_bytes() == demo_trust_bytes()
    except OSError:
        same = False
    if not same:
        return Refusal(
            f"public is true and trust_file is {trust!r}, which is not the packaged "
            f"demo's trust file. A public console serves the demo, signed with the "
            f"demo's key.",
            "name the trust.json that onetrace-console demo --public --build wrote beside the store.",
        )
    held = [name for name in (ACCOUNTS_DIRNAME, TOKENS_DIRNAME) if any((store_root / name).glob("*.json"))]
    if held:
        return Refusal(
            f"public is true and the store at {store_root} holds "
            f"{' and '.join(held)}. A public console never serves a store set up "
            f"for sign-in or delivery.",
            "serve a store built for the demo with onetrace-console demo --public --build <folder>.",
        )
    from onetrace_console.neighbours import FOLDER as NEIGHBOURS

    if (store_root / "store" / NEIGHBOURS).exists():
        #: A public build has no embedder: no model's files, no embedding runs, no vectors.
        return Refusal(
            f"public is true and the store at {store_root} holds an embedder's folder "
            f"(store/{NEIGHBOURS}). A public console has no embedder and embeds nothing.",
            "serve a store built for the demo with onetrace-console demo --public --build <folder>, which holds none.",
        )
    if not (store_root / PAGES_DIRNAME / "home.html").is_file():
        return Refusal(
            f"public is true and the store at {store_root} has no pages drawn. A "
            f"public console serves the pages its store was built with and draws "
            f"none itself.",
            "build the store first with onetrace-console demo --public --build "
            "<folder>, and name its store folder as store_root.",
        )
    from onetrace_console.demo_store import check_build_record

    problems = check_build_record(Path(trust).parent)
    if problems:
        return Refusal(
            f"public is true and the demo built beside {trust} is not the one its "
            f"builder recorded: {'; '.join(problems[:5])}"
            f"{' and more' if len(problems) > 5 else ''}. A public console serves "
            f"only the demo exactly as it was built.",
            "build it again with onetrace-console demo --public --build <folder>.",
        )
    return None


class StdoutAccessLog:
    """The access log of a public console: one JSON line per request on standard output, which
    the host keeps, and nothing on disk. Same `append` as `access_log.AccessLog`."""

    def __init__(self, stream=None):
        self._stream = stream
        self._lock = threading.Lock()

    def append(self, *, principal: str, method: str, path: str, status: int) -> None:
        line = json.dumps(
            {
                "at": datetime.now(UTC).isoformat(timespec="seconds"),
                "principal": principal,
                "method": method,
                "path": path,
                "status": status,
            },
            ensure_ascii=False,
        )
        stream = self._stream or sys.stdout
        with self._lock:
            stream.write(line + "\n")
            stream.flush()

    def compare(self, *, a: str, b: str, outcome: str, ms: int) -> None:
        """Compare's line: the pair, what came of it and the time taken; never the address."""
        line = json.dumps(
            {
                "at": datetime.now(UTC).isoformat(timespec="seconds"),
                "compare": {"a": a, "b": b},
                "outcome": outcome,
                "ms": ms,
            },
            ensure_ascii=False,
        )
        stream = self._stream or sys.stdout
        with self._lock:
            stream.write(line + "\n")
            stream.flush()
