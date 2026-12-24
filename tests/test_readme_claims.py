"""Every feature, extra and option the CHANGELOG names for a release has its place in the README.

Each entry of the release's CHANGELOG section (its bold lead) is in its table once (`CLAIMS` for this
release, `EARLIER` for the ones before it), with its kind and the words in the README that cover it.
Every feature, extra and option has words; an upgrade note, a fix or the demo's own data has words
where the README states it; an entry a later one supersedes has none. Both readmes (`README.md` and
`PYPI_DESCRIPTION.md`, generated from it) must hold every entry's words, and name each configuration
key added since 0.5.0.
Each rule has its own sabotage below.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import fields
from pathlib import Path

import pytest

from onetrace_console.config import Config

REPO = Path(__file__).resolve().parent.parent
RELEASE = "1.4.0"
#: The package's own version: the next release, whose heading says "(not released)" until the release
#: step drops it. Every other version's heading is plain.
VERSION = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
UNRELEASED = " (not released)"
#: A released heading may give its date: "## [0.6.0] - 2026-11-03".
DATED = re.compile(r" - \d{4}-\d{2}-\d{2}")
_HEADING = re.compile(r"^## \[([^\]]+)\](.*)$", re.M)
READMES = ["README.md", "PYPI_DESCRIPTION.md"]
#: Kinds whose README words are held; the others are listed and need none.
HELD = {"feature", "extra", "option"}

#: 0.6.1's, held as they were: (the entry's lead, as it starts, its kind, the README words that cover it).
CLAIMS_061 = [
    ("The confirm button shows the download", "fix", None),
    ("The extra missing, said plainly", "fix", None),
    ("The ladder marks a drop only where there is one", "fix", None),
    ("Two dropdowns to choose a pair", "feature", "- **Choosing two runs:**"),
    ("Progress while the console starts", "option", "`--quiet` keeps them silent"),
    ("The Explain panel reads as a flow", "feature", "- **The Explain panel's flow:**"),
    ("The first-send question in plain words", "wording", None),
    (
        "A key variable not set says where to look",
        "feature",
        "the variable its `key_env` names, and whether it is set, never its value",
    ),
    ("Lead: where to look first", "wording", None),
    ("Backticks as code", "fix", None),
    ("A check the page already ran reads as run", "feature", 'A check the page already ran reads "Run on this page"'),
    (
        "Include the kept text of outputs that differ",
        "feature",
        "A checkbox beside Send, off by default, includes the kept text of outputs that differ",
    ),
    ("A settings button at the top right", "feature", "- **Settings, top right:**"),
]
#: 0.6.0's, held as they were.
CLAIMS_060 = [
    (
        "One line at the first difference names what kind of thing differs there",
        "feature",
        "- **The kind of difference:**",
    ),
    ("A JSON output's members that differ, by path", "feature", "- **JSON outputs, by member:**"),
    (
        "The first run to leave the reference, by step or after a time",
        "feature",
        "- **The first run to leave the reference:**",
    ),
    ("A step's span tree, from the app's own traces", "feature", "- **A step's spans:**"),
    ("The app's spans at the first difference, ranked", "feature", "- **Spans at the first difference:**"),
    ("The demo's app traces, example data", "demo data", None),
    (
        "A run's configuration against its pipeline's reference run",
        "feature",
        "- **A run's configuration against the reference run:**",
    ),
    ("A model step's token as text, on a local console", "feature", "- **A model step's token as text:**"),
]
#: 0.5.1's, held as they were.
CLAIMS_051 = [
    ("onetrace 0.6.1 and onetrace-verify 0.6.1", "pins", "`onetrace` 0.6.1 and `onetrace-verify` 0.6.1"),
    (
        "An earlier console's comparison page says when its pair was compared again",
        "feature",
        "Since 0.5.1 the earlier page says so, and links to the newer one",
    ),
    ("The operator README says what the container image leaves out", "docs, in the operator README", None),
    ("A read interface over the console store", "feature", "## Reading a store from another program"),
    ("The run index is `onetrace-console-run-index/0.2`", "format", None),
    ("The hosted demo keeps both of the public site's links", "demo data", None),
    (
        "A run's page links each model-call record to its view",
        "feature",
        "On a run's page, each record under \"What came out\" links to its section on the step's page",
    ),
    ("Shipped comments and docstrings are reworded", "wording", None),
]
#: 0.5.0's, held as they were but for the pins 0.5.1 moves.
CLAIMS_050 = [
    ("Upgrading from 0.4.0", "upgrade note", "## Upgrading from 0.4"),
    ("onetrace 0.6.0 and onetrace-verify 0.6.0", "pins, superseded by 0.5.1's", None),
    ("Model-call records in `model-call-record/1.0`", "feature", "## Model-call records"),
    ("The demo's two example model-call records", "demo data", None),
    ("A record's fields under the format's own groups", "feature", "under the format's own groups"),
    ("The token timeline", "feature", "drawn as a token timeline"),
    ("Model-call records compared by onetrace's comparator", "feature", "onetrace's comparator's report"),
    ("Runs that share a model's files", "feature", "(`model.files_digest`) lists the other runs"),
    ('"Action authorized, effect confirmed" reads', "feature", "- **Gated steps:**"),
    ("An exact index of the runs", "feature", "## Searching the runs"),
    ("Benchmarks.", "feature", "- **Benchmarks.**"),
    ('"What changed?" takes a benchmark', "feature", '- **"What changed?"** takes a benchmark first'),
    ("A benchmark's variation profile", "feature", "- **A benchmark's variation profile.**"),
    ("A run's verdict against its pipeline's reference", "feature", "- **The reference.**"),
    ("Every verdict names its reference", "feature", 'beside "against the reference" and the seal'),
    ("The mark says what it does", "feature", "the page says so beside the mark and its undo"),
    #: 1.2.0's heading names on by default ("## Neighbours by input: with the console, on by default on this machine").
    ("Neighbours by input", "extra", "## Neighbours by input"),
    ("The Overview opens with its four count cards", "feature", "the Overview opens with its four count cards"),
    ("A run's span context", "feature", "- **Span context:**"),
    (
        "A run whose model-call records are in a draft format",
        "feature",
        "A run whose records are in the draft format says so in one line",
    ),
    ("The hosted demo records P10", "demo data", None),
    ("`demo --public --build --site-links FILE`", "option", "- `--site-links FILE`"),
    ("Verdicts as runs arrive", "feature", "- **Verdicts as runs arrive.**"),
    ("Compare on the public demo", "feature", "## Compare on the public demo"),
    ("The console's listen queue", "fix", None),
    ("A graph run that recorded no plan", "fix", None),
    (
        "A plain `pip install` names the onetrace build alike",
        "fix",
        "So a pinned install and a plain one name the same comparison differently.",
    ),
    ("A run's incident takes", "fix", "An incident's page has a new address; the old address no longer answers."),
]
#: The earlier releases' tables, by release.
#: 1.0.0's, under `## [Unreleased]` until its version was set. The README's "What 1.0 adds" holds each
#: feature, extra and option; the demo's pipelines are its data; "Where it was tested" says where each backend ran.
CLAIMS_100: list = [
    ("What 1.0 adds", "wording", None),
    ("Upgrading: sealed pages", "upgrade note", None),
    ("Format 0.6.", "format", None),
    ("The service mode", "feature", "- **The service mode:**"),
    (
        "The `[azure]` extra is supported on Linux only in 1.0",
        "extra",
        "the `[azure]` extra is supported on Linux only in 1.1",
    ),
    ("Signing in to PostgreSQL with a Microsoft Entra ID token", "option", "`index.auth` and `replicas.auth`"),
    ("A console behind a TLS-terminating load balancer", "option", "`tls_proxy.trusted`"),
    ("Format 0.6, what onetrace 0.10 writes", "format", None),
    ("Settings, the page", "page", None),
    ("A pipeline's tabs", "page", None),
    ("The trail on every page of a run", "feature", "- **The trail on every page of a run:**"),
    ("The finding card", "feature", "- **The finding card:**"),
    ("onetrace's own lines on a withheld comparison's Proof wrap", "fix", None),
    (
        "Explain's packet carries the runs' memory",
        "feature",
        "Explain's packet carries the runs' memory as `memory.json`",
    ),
    (
        "Incidents say which later runs may be affected",
        "feature",
        "an incident lists the later runs that may be affected",
    ),
    ("A run's memory across runs, hop by hop", "feature", "- **Memory across runs:**"),
    (
        "A withheld comparison's Proof shows onetrace's own state lines",
        "feature",
        "- **A withheld comparison's state lines:**",
    ),
    ("A pipeline's Memory tab", "page", None),
    ("P15, a LangGraph agent, in the demo", "demo data", None),
    ("P16, a Hermes Agent turn, in the demo", "demo data", None),
    ("The demo's Hermes Agent run can be recorded again", "demo data", None),
    ("The demo's LangGraph agent can be recorded again", "demo data", None),
    ("Every field that differs, on a comparison", "feature", "- **Every field that differs:**"),
    ("Search a pipeline's runs by a field", "feature", "- **Search a pipeline's runs by a field:**"),
    ("Runs with the same value here", "feature", "- **Runs with the same value here:**"),
    ("A store kept through one storage interface, in S3 or Azure Blob", "extra", "an S3 bucket with the `[s3]` extra"),
    ("A Postgres index of the store, rebuilt and checked", "extra", "- **A PostgreSQL index:**"),
    (
        "Several consoles serving one store, as replicas",
        "feature",
        "- **Several consoles serving one store, as replicas:**",
    ),
    ("Every setting from the environment, too", "option", "- **Every setting from the environment:**"),
    ("P13 and P14, one request across two services, in the demo", "demo data", None),
    ("A request drawn across services", "feature", "- **A request drawn across services:**"),
    ("The container's probes", "feature", "- **The container's probes:**"),
    ("A graph comparison names its whole frontier", "page", None),
    ("Narrow screens from 1024 px down", "page", None),
    ("Sealed pages are written once and never changed", "feature", "- **Sealed pages, written once:**"),
    ("Runs lists are not sealed", "page", None),
    ("Upgrading from 0.9.x: fingerprints", "upgrade note", None),
    ("The run index is `onetrace-console-run-index/0.4`", "format", None),
    ("onetrace 0.10.0 and onetrace-verify 0.10.0", "pins", None),
    ("Runs recorded with onetrace 0.10 (format 0.6)", "format", None),
    ("A comparison page's sections are in its tabs", "page", None),
    ("The runs list, the Runs page and the pipelines list fit their frame", "fix", None),
    ("On Windows, the folder store's lock raises an error it can't wait out", "fix", None),
    ("A create and a replace expecting a name absent can't both succeed", "fix", None),
    ("One index rebuild at a time", "fix", None),
    ("A comparison made is listed from the index at once", "fix", None),
    ("An arrival is indexed from its own record", "fix", None),
    ("A page waits a bounded time to reach the index", "fix", None),
    ("The replicas' lock on the audit log is a transaction's", "fix", None),
    ("No secret a browser holds is kept in the coordination database", "fix", None),
    ("The folder store on Windows, where another process holds the same name", "fix", None),
    ("The noise fields' words", "fix", None),
    ("A static export of runs linked across services", "fix", None),
    ("The search box shows the whole query on a narrow screen", "fix", None),
    ("An expectations file is read from one folder alone", "fix", None),
    ("Before sign-in, every route reads alike", "fix", None),
    ("Two captures' settings not compared have a table of their own", "fix", None),
    ("The hosted demo's post-deploy check finds the settings gear", "fix", None),
    ("The folder store:", "where tested", None),
    ("S3:", "where tested", None),
    ("Azure Blob Storage:", "where tested", None),
    ("The index (PostgreSQL):", "where tested", None),
    ("Replicas:", "where tested", None),
]
#: 0.9.1's, held as they were. A model call's pages, the fingerprint's line and the Memory tab are pages, as 0.9.0's
#: configuration comparison was; near outputs are the neighbours extra's.
CLAIMS_091: list = [
    ("A model call's own pages", "page", None),
    ("P12, an invoice agent, in the demo", "demo data", None),
    ("The model fingerprint across runs", "page", None),
    ("A run's memory", "page", None),
    (
        "A link back to the console in each forwarded trace",
        "option",
        "the run's page there, so a tracing tool links back to the record",
    ),
    (
        "Runs with near outputs, beside runs with near inputs",
        "extra",
        "beside those, the runs whose kept output at the first difference is nearest to run A's",
    ),
    ("Fields marked as noise", "feature", "- **Noise fields:**"),
    ("A public build's banner counts what it serves", "demo data", None),
    ("A first start shows which runs wrote what a step read", "fix", None),
    ("A step's box on a run's graph says all of its check", "fix", None),
    ("A store read or write shows its digests short", "fix", None),
    ("A near run's quote wraps on a narrow screen", "fix", None),
    ("Two captures' settings are identical only where both state them", "fix", None),
]
#: 0.9.0's, held as they were.
CLAIMS_090: list = [
    ("Trace forwarding, set up from the Settings gear", "feature", "- **Trace forwarding:**"),
    ("Runs, one page of runs across pipelines, with filters", "feature", "- **The Runs page:**"),
    ("Investigate: a comparison's pages, titled with the pair, as tabs", "feature", "- **Investigate:**"),
    ("Re-runs and checks' runs, shown as what they are", "feature", "- **Re-runs and checks' runs:**"),
    ("Each step's effect label", "feature", "- **A step's effect:**"),
    ("What a stored check came back with", "feature", "- **What a stored check came back with:**"),
    ("The configuration comparison shows kept values", "page", None),
    ("How a model call ended, and a self-hosted call's engine", "page", None),
    ("The frame folds on a narrow screen", "page", None),
    ("Each run against the first, on the Runs page", "feature", "- **Each run against the first:**"),
    ("Search engines index a public console's Overview only", "fix", None),
    ("Teams: every run in one team", "feature", "(`teams`, `folder_team`)"),
    ("SCIM provisioning from Microsoft Entra ID", "feature", "groups from Entra ID by SCIM (`scim`)"),
    ("The audit log", "feature", "an append-only audit log of who did what"),
    (
        "Admin pages for people, teams and the audit log",
        "feature",
        "An admin's `/admin/people`, `/admin/teams` and `/admin/audit`",
    ),
    ("Teams' start-up rules", "page", None),
    ("The run index is `onetrace-console-run-index/0.3`", "format", None),
    ("The hosted demo no longer records the P10 pair a second time", "demo data", None),
    ("onetrace 0.9.0 and onetrace-verify 0.9.0", "pins", "`onetrace` 0.9.0 and `onetrace-verify` 0.9.0"),
    ("A request whose handling fails is answered, never dropped", "fix", None),
    ('"Sign in with Microsoft" works in Chrome, Edge and other Chromium-based browsers', "fix", None),
    ("Forwarding reads only the variables made for it", "fix", None),
]
#: 0.8.0's, held as they were.
CLAIMS_080: list = [
    ("A signed-in write from another origin is refused", "fix", None),
    ("Sessions per account", "fix", None),
    ("The sign-in limit behind a proxy", "fix", None),
    ("The settings row names the model again", "fix", None),
    ("Explain uses only its own environment's onetrace-explain", "fix", None),
    ("A tokenizer zip with two files of one name is refused, naming both", "fix", None),
    ("An unrecorded gap says what would include the run", "fix", None),
    ("The skin's tokens are a module of their own", "fix", None),
    ("A run's Authorization page lists its gated steps", "feature", "**A run's Authorization page:**"),
    ("A stranger's guesses can't keep an account's owner out", "fix", None),
    ("A run folder's `.lock` is read for what it names", "page", None),
    ("OPERATOR_README's configuration example holds every key", "fix", None),
    (
        "L3 at the first difference, and model-call records in 1.1",
        "feature",
        "- **Logits rows at the first difference:**",
    ),
    ("L2 at the first difference", "feature", "- **Candidates at the first difference:**"),
    ("Close calls on a model step", "feature", "- **Close calls:**"),
    ("The capture store", "demo data", None),
    ("Upgrading no longer shows the previous release's demo", "fix", None),
    ("One button style", "fix", None),
    ("One key field on Set up Explain", "fix", None),
    ("Remove asks first", "fix", None),
    ("Fields follow the theme", "fix", None),
    ("A press counts once", "fix", None),
    ("Buttons show that they're working", "fix", None),
    ("The Tokenizers page leads somewhere", "fix", None),
    ("A model at an IPv6 address", "fix", None),
    ("Explain in one press where you have already agreed", "fix", None),
    ("Mark as benchmark answers sooner", "fix", None),
    ("Small actions answer in place", "fix", None),
    ("The demo and the capture store link to each other", "demo data", None),
    ("The hosted demo's runs keep their inputs", "demo data", None),
    ("Sign-in through Microsoft Entra ID: its settings", "feature", "**Sign-in through Microsoft Entra ID:**"),
    ("PyJWT 2.15.1", "pins", None),
    (
        "Sign-in through Microsoft Entra ID: what the console asks Entra for",
        "feature",
        "**Sign-in through Microsoft Entra ID:**",
    ),
    ("Sign-in through Microsoft Entra ID: the ID token's checks", "feature", "**Sign-in through Microsoft Entra ID:**"),
    ("Sign-in through Microsoft Entra ID: who, and which role", "feature", "**Sign-in through Microsoft Entra ID:**"),
    ("Sign-in through Microsoft Entra ID: what each role may do", "feature", "**Sign-in through Microsoft Entra ID:**"),
    ("Sign in through Microsoft Entra ID", "feature", "**Sign-in through Microsoft Entra ID:**"),
    (
        "OPERATOR_README says how to set up sign-in through Microsoft Entra ID",
        "feature",
        "**Sign-in through Microsoft Entra ID:**",
    ),
    ("Sign out, in the settings menu", "fix", None),
    ("The sign-in page follows the theme", "fix", None),
    ("Runs recorded by onetrace 0.8 open", "feature", "- Runs recorded by onetrace 0.8, in its format 0.5"),
    (
        "What a format 0.5 run's records do not show, as the check says it",
        "feature",
        "the lines its check writes on what a format 0.5 run's records do not show",
    ),
    ("onetrace 0.8.0 and onetrace-verify 0.8.0", "pins", "`onetrace` 0.8.0 and `onetrace-verify` 0.8.0"),
    ("A step's model-call record in 1.1 opens on its page", "fix", None),
    ("A declared tokenizer digest is read", "fix", None),
    (
        "The hosted views wait for onetrace",
        "fix",
        "- **The hosted form:** the candidates' text at the first difference",
    ),
    ("A public console starts sooner", "fix", None),
    ("A decision whose delivery could not be read is drawn as that", "fix", None),
    ("A decision with no request id gets no link, and its row says so", "fix", None),
    ("The test setup's wheel-cache fetch fills the cache", "fix", None),
    ("The watched folder's state was answered to anyone, on a folder console with a configuration file", "fix", None),
    ("A request that failed was answered with the error's own words", "fix", None),
    (
        "The README says where onedoor's decisions are shown, and PyPI's page links home",
        "feature",
        "**onedoor's decisions, beside the steps.**",
    ),
    ("Three errors about a report of the wrong shape say what to do", "wording", None),
    ("A sign-in just after ending an account's sessions stays signed in", "fix", None),
]
#: 0.7.0's, held as they were.
CLAIMS_070: list = [
    ("The same release files on Windows as on Linux", "fix", None),
    ("The PowerShell install line quotes by PowerShell's rules", "fix", None),
    ("Runs recorded by onetrace 0.7 open", "feature", "- Runs recorded by onetrace 0.7, in its format 0.4"),
    ("onetrace 0.7.1 and onetrace-verify 0.7.1", "pins", "`onetrace` 0.7.1 and `onetrace-verify` 0.7.1"),
    (
        "Runs recorded without configuration open",
        "feature",
        "- Runs recorded without configuration, by onetrace-auto, open",
    ),
    ("Whether a run closed, and how it ended", "feature", "- Whether a run closed, and how it ended,"),
    ("Step expectations", "feature", "- Step expectations: a run's page lists each step's declared expectations"),
    ("Expectations declared after the run", "feature", "- Expectations declared after the run: on a local console"),
    ("A tokenizer from this machine", "feature", "- A tokenizer from this machine: where a model step's token"),
    ("The rendered checks name a page view they stalled on", "fix", None),
    ("A sub-agent's run is not read as the step's input", "fix", None),
    ("The first-run-to-leave page says its answer first", "page", None),
    ("The first-run-to-leave page says how to read it in plain words", "wording", None),
    ("The reference line is one line", "fix", None),
    ("Each gap on the first-run-to-leave page gives its reason", "page", None),
    ('One "Find the first run to leave after" control', "page", None),
    ("Start-up progress on Windows PowerShell 5.1's console", "fix", None),
    ("The Compare picker keeps each label with its select", "fix", None),
    ("The app's spans at a differing step, attribute by attribute", "page", None),
    ("Set up Explain in the console", "feature", "- Set up Explain here: on a local console"),
    ("Whether a key is stored, with Replace and Remove", "page", None),
    ("No keychain, said plainly", "page", None),
    ("The settings menu reads the keychain", "page", None),
    ("Who can read the key, said on the page", "wording", None),
    ("onetrace-explain 0.3 with its keyring extra, beside the console", "wording", None),
    ("A key no request can carry is refused", "fix", None),
    (
        "Every demo pipeline keeps its inputs",
        "feature",
        "Every pipeline but the reference demo's keeps the inputs its steps read",
    ),
    ("A static export's first-run-to-leave control is shown disabled", "fix", None),
    (
        "onetrace-explain 0.3.0 beside the console, as released",
        "pins",
        #: Since 1.2 installed with the console: the same sentence's place.
        "onetrace-explain, with its `keyring` extra, is installed with the console",
    ),
    ("The sign-in limit counts a rolling window", "fix", None),
    ("A locked keychain refuses a Save with no key", "fix", None),
    ("The settings menu reads `key_source` before `key_env`", "fix", None),
    ("A static export has no live Compare", "fix", None),
    ("CSRF values are compared in constant time", "fix", None),
]
#: 1.0.1's, held as they were: how the console's pages look and read, page by page. No entry is a feature, extra or option
#: the README must hold: each is a page as it is drawn, the release's wording, a fix, or its one known issue.
CLAIMS_101: list = [
    ("What it changes.", "wording", None),
    ("A run's page", "page", None),
    ("A record that fails", "page", None),
    ("The local demo", "page", None),
    ("A later 0.x format.", "format", None),
    ("Moved to 1.1:", "wording", None),
    ("Known issue:", "known issue", None),
    ("Runs in a later 0.x format.", "format", None),
    ("Jump to, the keyboard shortcuts and Copy link", "page", None),
    ("A panel for each step", "page", None),
    ("Proof's four questions", "page", None),
    ("A memory read's source", "page", None),
    ("Memory lineage", "page", None),
    ("A run's unsealed page", "page", None),
    ("A run's sealed pages", "page", None),
    ("A record that does not hold up", "page", None),
    ("A run with nothing to compare", "page", None),
    ("A pipeline's pages", "page", None),
    ("The Memory tab", "page", None),
    ("Incidents", "page", None),
    ("Authorization", "page", None),
    ("The sidebar", "page", None),
    ("Pills, chips and secondary buttons", "page", None),
    ("On a phone", "page", None),
    ("A run's graph shown as a table", "fix", None),
    ("The hosted demo", "fix", None),
]
#: This release's (1.1.0). The README's "What 1.1 adds" holds each feature and option, and "What 1.0 adds" the extra's
#: limit; how a page is drawn, the demo's data, the fixes and the known
#: issues need no words there.
CLAIMS_110: list = [
    ("What 1.1 adds.", "wording", None),
    ("Upgrading: the device key.", "upgrade note", "A store that already holds a key starts as before."),
    ("onetrace 0.11.", "pins", "`onetrace` 0.11.0 and `onetrace-verify` 0.11.0"),
    ("Windows: three known issues fixed.", "fix", None),
    (
        "The `[azure]` extra is supported on Linux only in 1.1.",
        "extra",
        "the `[azure]` extra is supported on Linux only in 1.1",
    ),
    ("Known issue in 1.1: fixed in console 1.2.", "known issue", None),
    ("Known issue in 1.1: the static export and the trust file.", "known issue", None),
    ("Known issue in 1.1: the demo's folder on Windows.", "known issue", None),
    ("Known issue in 1.1: deciding with local accounts.", "known issue", None),
    ("Known issue in 1.1: changes made during an index rebuild.", "known issue", None),
    ("Known issue in 1.1: the static export refuses some stores.", "known issue", None),
    ("Known issue in 1.1: the Authorization page of a run not yet checked.", "known issue", None),
    ("Nothing sealed changes.", "wording", None),
    ("Step 4 · Decide", "feature", "- **Decide, the trail's fourth step:**"),
    ("The Settings page's Signing key card.", "page", None),
    ("Signed: the panel a decided run's page opens with.", "feature", "- **The Signed panel:**"),
    ("Flag for follow-up", "feature", "- **Flag for follow-up:**"),
    ("Follow-ups: the sidebar item", "feature", "- **Follow-ups:**"),
    (
        "`onetrace-console init-store <store>` writes the store's device key",
        "option",
        "- **The device key, written once:** `onetrace-console init-store <store>`",
    ),
    ("The deployment templates move to 1.2.", "wording", None),
    ("The chip glossary.", "feature", "- **The chip glossary:**"),
    ("A run's receipt chain", "feature", "- **A run's receipt chain:**"),
    ("A run's tracing and timing page.", "feature", "- **Tracing and timing:**"),
    ("A request drawn as a call tree on its origin page.", "feature", "- **A request's call tree:**"),
    ("A long comparison's map, and the side-by-side text diff.", "feature", "- **A long comparison's map:**"),
    ("The baseline chooser.", "feature", "- **The baseline chooser:**"),
    ("The AI reading on a run's page.", "feature", "- **The AI reading on a run's page:**"),
    ("A step's page opens with its parts as tabs", "page", None),
    ("The demo's invoice agent has example app spans", "demo data", None),
    ("Each pipeline's memory is linked from its card on the Overview", "page", None),
    ("A run's receipt page names any file name Windows cannot hold", "page", None),
    (
        "The console no longer writes the device key at start",
        "upgrade note",
        "With sign-in on, the console no longer makes one at start, and refuses a store without one.",
    ),
    (
        "The console depends on onetrace and onetrace-verify 0.11.",
        "pins",
        "Consoles 1.1 and 1.2 pinned `onetrace` 0.11.0 and `onetrace-verify` 0.11.0",
    ),
    ("Every chip is drawn from the glossary's table.", "page", None),
    ("The trail gives each step its short line:", "page", None),
    ("The finding card leads with the two recorded values,", "page", None),
    ("A record that does not hold up is trimmed to its red card:", "page", None),
    ("A comparison's main page leads as the Compare runs screen does:", "page", None),
    ("Noise set aside on a pipeline's pages.", "page", None),
    ("First to leave counts from the run the reference was made from;", "page", None),
    ("Memory hops follow the lineage's edges,", "page", None),
    ("The Overview says what each count counts", "page", None),
    ("A page names a run's comparison from the record,", "page", None),
    ("The public demo's guide blocks come after the Overview's own sections.", "demo data", None),
    ("The demo's Hermes Agent line says which Hermes Agent it was recorded on,", "demo data", None),
    ("The settings page's tone table is removed,", "page", None),
    ("A run that only read a value first written by a run that didn't hold up", "fix", None),
    ("A console started in a shell that also ran onetrace starts.", "fix", None),
    ("A pipeline's Noise fields page shows its Memory tab,", "fix", None),
    ("The public demo ends on SIGTERM at any point", "fix", None),
    ("PostgreSQL index: a run joining a pipeline", "fix", None),
    ("Memory: runs with one recorded time are no longer linked by it.", "fix", None),
    ("A static export's banner is true of any runs.", "fix", None),
    ("Windows: a record is no longer shown as unreadable", "fix", None),
    ("Windows: a write to a file that is being read heavily gets through.", "fix", None),
    ("Windows: the repository's tests that failed on Windows at 1.0.0", "fix", None),
    ("`requirements.lock` holds cffi's hashes for Python 3.14.", "fix", None),
    ("The PostgreSQL tests sign in to a PostgreSQL that asks for a password.", "fix", None),
    ("The Azure Blob check runs Azurite 3.38.0.", "fix", None),
    ("The sdist carries the modules its tests import.", "fix", None),
    ("The browser tests have a check workflow of their own,", "fix", None),
    ("Each check job gives itself 360 minutes,", "fix", None),
    ('1.0\'s "Where it was tested" says how', "wording", None),
]
#: This release's (1.3.0): what 1.3 adds, each feature and option with its README words; the rest need none.
CLAIMS_130: list = [
    ("What 1.3 adds.", "wording", None),
    ("onetrace 0.12.", "pins", None),
    (
        "The console depends on onetrace and onetrace-verify 0.12.",
        "pins",
        "it takes any 0.12 release of each, and its lock holds 0.12.0",
    ),
    ("Upgrading: growth API 0.2.", "upgrade note", None),
    ("The Deploy to Azure button.", "feature", "**The Deploy to Azure button:**"),
    ("Screen B: a growth request answered on a page.", "feature", "**Screen B:**"),
    ("A run's memory flags as a file.", "feature", "**Memory flags as a file:**"),
    ("Agents' runs.", "feature", "**Agents' runs:**"),
    ("`neighbours.by_default`.", "option", "**`neighbours.by_default`:**"),
    ("The deploy files are in the public repository.", "deploy", None),
    (
        "Neighbours by input's embedder is in the `[neighbours]` extra again.",
        "extra",
        "Installed with the `[neighbours]` extra",
    ),
    ("The 1.2.0 known issues.", "fix", None),
    ("Known issue in 1.3.0:", "known issue", None),
]
#: 1.2.0's: what 1.2 adds, each feature, extra and option with its README words; the rest need none.
CLAIMS_120: list = [
    ("What 1.2 adds.", "wording", None),
    ("Upgrading: the index.", "upgrade note", None),
    (
        "Upgrading: the approvals extra and its wheel.",
        "extra",
        "the approvals extra, oneloop-verify, which isn't on PyPI; its wheel ships among the release's assets",
    ),
    ("onetrace 0.11.", "pins", None),
    ("The deploy templates, and what has been tested.", "deploy", None),
    (
        "The `[azure]` extra is supported on Linux only.",
        "extra",
        "the `[azure]` extra is still supported on Linux only",
    ),
    ("Known limit: a client that writes more than 1 MiB", "known limit", None),
    ("The release files' bytes.", "wording", None),
    ("The 1.1 known issues.", "fix", None),
    ("Nothing sealed changes.", "wording", None),
    ("The Azure database's size and its admin group's name are inputs:", "option", "`postgres_sku`"),
    ("Explain installed with the console.", "feature", "**Explain installed with the console:**"),
    (
        "Neighbours by input, on by default on this machine.",
        "feature",
        "**Neighbours by input, on by default on this machine:**",
    ),
    ("Check again.", "feature", "**Check again:**"),
    ("Each stored check names the verifier that made it", "feature", "**The verifier on each check:**"),
    ('"Not observed"', "feature", '**"Not observed":**'),
    ("What changed?", "feature", "**What changed?** names one run"),
    ("One console per store folder.", "feature", "**One console per store folder:**"),
    ("Growth approvals: the governed workflow's copy.", "feature", "**Growth approvals:**"),
    ("The access log's check reads it line by line", "fix", None),
    ("Microsoft Agent Framework:", "demo", None),
    ('A run with a receipt labelled format 0.8 reads "Partly checked"', "feature", '**"Partly checked":**'),
    ("Presentation only.", "wording", None),
    ("What changes.", "page", None),
    ("Sealed pages stay as they were.", "wording", None),
    ("Signing in with the console's own accounts in Edge and other Chromium browsers", "fix", None),
    ("The look of every page", "page", None),
]

#: This release's (1.4.0): its entries are plain bullets, with no bold lead, so none needs README words.
CLAIMS: list = []

EARLIER = {
    "1.3.0": CLAIMS_130,
    "1.2.0": CLAIMS_120,
    "1.1.0": CLAIMS_110,
    "1.0.1": CLAIMS_101,
    "1.0.0": CLAIMS_100,
    "0.9.1": CLAIMS_091,
    "0.9.0": CLAIMS_090,
    "0.8.0": CLAIMS_080,
    "0.7.0": CLAIMS_070,
    "0.6.1": CLAIMS_061,
    "0.6.0": CLAIMS_060,
    "0.5.1": CLAIMS_051,
    "0.5.0": CLAIMS_050,
}
#: The configuration keys added since 0.5.0, each named in the README.
NEW_KEYS = [
    "compare_cache",
    "compare_client_header",
    "compare_per_minute",
    "compare_running",
    "compare_queue",
    "compare_wait_seconds",
    "compare_verb_seconds",
    "tracing",
    "forwarding",
    "tokenizers",
    "close_call_margin",
    "teams",
    "folder_team",
    "scim",
    "audit",
    "storage",
    "index",
    "index_connect_timeout_seconds",
    "replicas",
    "tls_proxy",
    "expectations_folder",
]


def leads(changelog: str, release: str = RELEASE) -> list[str]:
    """The bold leads of a release's CHANGELOG entries, in order."""
    assert f"## [{release}]" in changelog, f"the CHANGELOG has no ## [{release}] heading"
    start = changelog.index(f"## [{release}]")
    end = changelog.find("\n## [", start + 1)
    section = changelog[start : end if end != -1 else None]
    return re.findall(r"^- \*\*(.+?)\*\*", section, re.MULTILINE)


def tables() -> dict[str, list]:
    """Every release's table, this one's first."""
    return {RELEASE: CLAIMS, **EARLIER}


def claim_problems(changelog: str, readmes: dict[str, str]) -> list[str]:
    """Where an entry has no place in its release's table, or a held one's words are missing from a readme."""
    out = []
    for release, claims in tables().items():
        out += [
            f"CLAIMS gives the {kind} {lead!r} no README words"
            for lead, kind, words in claims
            if kind in HELD and words is None
        ]
        found = leads(changelog, release)
        for lead in found:
            matched = [c for c in claims if lead.startswith(c[0])]
            if len(matched) != 1:
                out.append(f"the entry {lead!r} is in CLAIMS {len(matched)} times")
        out += [
            f"CLAIMS names {c[0]!r}, which no entry starts with"
            for c in claims
            if not any(lead.startswith(c[0]) for lead in found)
        ]
    for name, text in readmes.items():
        out += [
            f"{name} does not hold {words!r} ({lead})"
            for claims in tables().values()
            for lead, kind, words in claims
            if words is not None and words not in text
        ]
        out += [
            f"{name} does not name the key {key!r}"
            for key in NEW_KEYS
            if f"`{key}`" not in text and f'"{key}"' not in text
        ]
    return out


def _read() -> tuple[str, dict[str, str]]:
    return (
        (REPO / "CHANGELOG.md").read_text(encoding="utf-8"),
        {n: (REPO / n).read_text(encoding="utf-8") for n in READMES},
    )


def test_every_entry_of_the_release_has_its_place_in_both_readmes(examined):
    changelog, readmes = _read()
    examined(sum(len(leads(changelog, r)) for r in tables()), "CHANGELOG entries")
    assert all(len(leads(changelog, r)) == len(c) for r, c in tables().items())
    assert claim_problems(changelog, readmes) == []


def test_each_new_key_is_a_configuration_key(examined):
    examined(len(NEW_KEYS), "configuration keys")
    assert set(NEW_KEYS) <= {f.name for f in fields(Config)}


def test_sabotage_an_entry_with_no_place_is_named(examined):
    changelog, readmes = _read()
    heading = next(m.group(0) for m in _HEADING.finditer(changelog) if m.group(1) == RELEASE)
    planted = changelog.replace(f"{heading}\n\n", f"{heading}\n\n- **A new option.** It does a thing.\n", 1)
    assert planted != changelog
    examined(1, "planted CHANGELOG")
    assert "the entry 'A new option.' is in CLAIMS 0 times" in claim_problems(planted, readmes)


@pytest.mark.parametrize(
    "lead",
    [
        "Compare on the public demo",
        "A run's span context",
        "`demo --public --build --site-links FILE`",
        "Upgrading from 0.4.0",
        "A run's incident takes",
        "onetrace 0.6.1 and onetrace-verify 0.6.1",
    ],
)
def test_sabotage_a_readme_missing_a_section_is_named(lead, examined):
    changelog, readmes = _read()
    words = next(w for claims in tables().values() for c, _, w in claims if c == lead)
    for name in READMES:
        planted = {**readmes, name: readmes[name].replace(words, "")}
        examined(1, f"planted {name}")
        assert f"{name} does not hold {words!r} ({lead})" in claim_problems(changelog, planted)


def test_sabotage_a_readme_missing_a_key_is_named(examined):
    changelog, readmes = _read()
    planted = {**readmes, "README.md": readmes["README.md"].replace("`compare_verb_seconds`", "")}
    examined(1, "planted README.md")
    assert "README.md does not name the key 'compare_verb_seconds'" in claim_problems(changelog, planted)


def heading_problems(changelog: str, version: str) -> list[str]:
    """A released version's heading saying "(not released)", or a heading with another suffix: the
    package's own version can say it, until the release step drops it; every other heading is plain or
    gives its date, " - YYYY-MM-DD"."""
    out = []
    for m in _HEADING.finditer(changelog):
        said, suffix = m.group(1), m.group(2)
        if suffix not in ("", UNRELEASED) and not DATED.fullmatch(suffix):
            out.append(f"## [{said}] has the suffix {suffix!r}")
        elif suffix == UNRELEASED and said != version:
            out.append(f"## [{said}] is released and still says (not released)")
    return out


def test_only_the_next_release_says_not_released(examined):
    changelog = (REPO / "CHANGELOG.md").read_text(encoding="utf-8")
    headings = _HEADING.findall(changelog)
    examined(len(headings), "CHANGELOG headings")
    assert VERSION == RELEASE
    assert heading_problems(changelog, VERSION) == []


@pytest.mark.parametrize("planted", ["0.5.0", "0.4.0"])
def test_sabotage_a_released_heading_still_unreleased_is_named(planted, examined):
    changelog = (REPO / "CHANGELOG.md").read_text(encoding="utf-8")
    examined(1, "planted heading")
    assert f"\n## [{planted}]\n" in changelog
    bad = changelog.replace(f"\n## [{planted}]\n", f"\n## [{planted}]{UNRELEASED}\n", 1)
    assert heading_problems(bad, VERSION) == [f"## [{planted}] is released and still says (not released)"]


def test_the_next_release_can_say_it_or_be_plain_after_the_release_step(examined):
    changelog = (REPO / "CHANGELOG.md").read_text(encoding="utf-8")
    examined(2, "the next release's heading, either way")
    plain = changelog.replace(f"## [{VERSION}]{UNRELEASED}", f"## [{VERSION}]", 1)
    assert heading_problems(changelog, VERSION) == heading_problems(plain, VERSION) == []


@pytest.mark.parametrize("suffix", [" - 3 Nov 2026", " 2026-11-03", " - 2026-11-03 (not released)"])
def test_sabotage_a_heading_with_a_date_in_another_form_is_named(suffix, examined):
    changelog = (REPO / "CHANGELOG.md").read_text(encoding="utf-8")
    heading = next(m.group(0) for m in _HEADING.finditer(changelog) if m.group(1) == RELEASE)
    examined(1, "planted heading")
    bad = changelog.replace(heading, f"## [{RELEASE}]{suffix}", 1)
    assert heading_problems(bad, VERSION) == [f"## [{RELEASE}] has the suffix {suffix!r}"]
