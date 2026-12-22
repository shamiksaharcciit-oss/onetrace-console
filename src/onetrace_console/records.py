"""Rung 1, "Records agree": the one reading of it, for every page, table, count and the start-up list.

A run's rung 1 is decided once, as its own page decides it (`viewer.model.records_agree_reading`),
when the run is checked, and kept on its record (`StoredRun.agree`). Every page that says or counts
it reads `state` here and nothing else, so a run reads one way everywhere:

    yes            Records agree           the check held, with the run's output files required
    no             Contradicts its record  the check, or its run with the output files required, failed
    rule-broken    Rule broken             the record holds; the run broke a rule it declared
    couldnt-check  Couldn't check          the check could not settle it
    not-checked    Not checked             the check did not look at what rung 1 needs; where it held
                                           without the run's output files required, that is said
    no-verdict     No verdict recorded     the check has not reached the run (it has no page)

The verifier's own verdict ("Verified" and the rest) is the verifier's output: it is shown only where
a page presents that output, never as a count of runs.
"""

from __future__ import annotations

from onetrace_console import chips
from onetrace_console import held as holding
from onetrace_console.store import Store, StoredRun

YES, NO, COULDNT, NOT_CHECKED, NO_VERDICT = "yes", "no", "couldnt-check", "not-checked", "no-verdict"
#: The check held for every part this console's verifier checks, and the record holds parts it doesn't: written by a
#: newer onetrace, or decision rows with non-ASCII text.
PARTLY_CHECKED = "partly-checked"
RULE_BROKEN = "rule-broken"
#: Each state's chip in the glossary's table (`chips.CHIPS`), in the order every summary counts them. A list that means
#: every state is read from here, and a state's word from the table. A run the check has not reached is "Not recorded"
#: there: the record holds no verdict, which says nothing of whether a check ran.
CHIP = {
    YES: "records-agree",
    NO: "contradicts",
    RULE_BROKEN: "rule-broken",
    COULDNT: "couldnt-check",
    NOT_CHECKED: "not-checked",
    PARTLY_CHECKED: "partly-checked",
    NO_VERDICT: "not-recorded",
}
#: Held in this build (`held.RULE_BROKEN`): no state of it, so nothing counts or draws one.
STATES = tuple(state for state in CHIP if state != RULE_BROKEN or holding.RULE_BROKEN)
#: Each state as its chip says it.
CHIP_WORD = {state: chips.BY_SLUG[slug].word for state, slug in CHIP.items()}
#: What a summary counts each state under, and what a one-line list says of one run.
LABEL = {**CHIP_WORD, NO_VERDICT: "No verdict recorded"}
#: Each state as a count says it in a sentence: "28 of 31 records agree".
COUNTED = {
    YES: "records agree",
    NO: "contradict their record",
    RULE_BROKEN: "broke a rule",
    COULDNT: "couldn't check",
    NOT_CHECKED: "not checked",
    PARTLY_CHECKED: "partly checked",
    NO_VERDICT: "no verdict recorded",
}
#: Held in this build (`held.RULE_BROKEN`): no state of it is counted, labelled or drawn.
if not holding.RULE_BROKEN:
    for _table in (CHIP, CHIP_WORD, LABEL, COUNTED):
        _table.pop(RULE_BROKEN, None)
#: The one reason a count says: a check that held, without the run's output files required.
HELD_WITHOUT = "held without its output files required"


def counted(wanted: str, runs, store: Store) -> str:
    """`COUNTED[wanted]` for a count of `runs`, all in that state, with the reason where there is
    one: "not checked (held without its output files required)" where it is every run's, or how
    many of them it is where it is some."""
    words = COUNTED[wanted]
    if wanted != NOT_CHECKED:
        return words
    reasons = [why(r, store) for r in runs]
    kinds = tuple(dict.fromkeys(w for w in reasons if w))
    if not kinds:
        return words
    said = [w if reasons.count(w) == len(runs) else f"{reasons.count(w)} {w}" for w in kinds]
    return f"{words} ({'; '.join(said)})"


def state(run: StoredRun, store: Store) -> str:
    """The run's rung 1 state: its own page's, as recorded when it was checked.

    A run with no reading of its own check kept -- the viewer refused its record, or it was
    recorded before this was kept -- is read from what the store holds of that check, by the same
    rule: a check that held is a yes only with the run's output files required, a no where that
    run failed, otherwise not checked."""
    if not run.check_verdict:
        return NO_VERDICT
    if run.agree in (YES, NO, COULDNT, NOT_CHECKED, PARTLY_CHECKED) or (
        run.agree == RULE_BROKEN and holding.RULE_BROKEN
    ):
        return run.agree
    from onetrace_console import checks
    from onetrace_console.checks import CONTRADICTS, HOLDS

    if run.check_verdict == CONTRADICTS:
        return NO
    if run.check_verdict == checks.RULE_BROKEN:
        from onetrace_console import held

        #: Held: a check stored as such by another build reads as it did in 1.1, a failed check.
        return RULE_BROKEN if held.RULE_BROKEN else NO
    if run.check_verdict != HOLDS:
        return COULDNT
    from onetrace_console.home import artifacts_required, outputs_required_exit

    if artifacts_required(run, store):
        #: As the run's own page reads it (`viewer.model`): a label newer than the check reads first, never a yes.
        return PARTLY_CHECKED if _newer_labelled(run, store) else YES
    return NO if outputs_required_exit(run, store) not in (None, "0") else NOT_CHECKED


def _newer_labelled(run: StoredRun, store: Store) -> bool:
    """Whether the run's manifest or a receipt is labelled newer than this console's verifier checks
    (`viewer.record.newer_than_checked`), read from the stored files: the fallback's reading where no reading of the
    run's own check is kept."""
    from onetrace_console.bounded_json import load_json_bounded
    from onetrace_console.store import StoreError
    from onetrace_console.viewer.record import newer_than_checked

    for path, key in run.listing:
        if not (path == "MANIFEST.json" or (path.startswith("receipts/") and path.endswith(".json"))):
            continue
        try:
            doc = load_json_bounded(store.get(key).decode("utf-8"), path)
        except (StoreError, ValueError, UnicodeDecodeError, RecursionError):
            continue
        if isinstance(doc, dict) and newer_than_checked(doc.get("format")):
            return True
    return False


#: The verifier's row for an effect label it has no documented bases for (onetrace-verify 0.12: Agent Framework's).
EFFECT_LABEL_ROW = "effect_label as the producer documents it"


def _effect_label_reasons(run: StoredRun, store: Store) -> str:
    """Where every row the check could not run is an effect label's (besides originality and the unlisted-input row,
    which read as information), those rows' reasons, each once: why such a run reads "couldn't check"."""
    if not run.check_report:
        return ""
    from onetrace_console.bounded_json import load_json_bounded
    from onetrace_console.viewer.model import _unlisted_input
    from onetrace_console.viewer.report import ReportUnreadable, parse

    try:
        report = parse(load_json_bounded(store.get(run.check_report).decode("utf-8"), "the check report"))
    except (ReportUnreadable, ValueError):
        return ""
    not_run = [
        f for f in report.findings if f.outcome == "not_run" and f.property != "originality" and not _unlisted_input(f)
    ]
    if not not_run or any(f.property != EFFECT_LABEL_ROW for f in not_run):
        return ""
    return "; ".join(dict.fromkeys(f.detail for f in not_run if f.detail))


def why(run: StoredRun, store: Store) -> str:
    """Why the run is not checked, where a count says it: `HELD_WITHOUT` where its check held without its output
    files required; for a run that couldn't be checked only because of effect labels the verifier has no documented
    bases for, those reasons, each once; otherwise empty."""
    current = state(run, store)
    if current == COULDNT:
        return _effect_label_reasons(run, store)
    if current != NOT_CHECKED:
        return ""
    if run.agree:
        return {"no-outputs": HELD_WITHOUT}.get(run.agree_why, "")
    from onetrace_console.checks import HOLDS

    return HELD_WITHOUT if run.check_verdict == HOLDS else ""


def broken_rules(run: StoredRun, store: Store) -> tuple[str, ...]:
    """The rules the run broke, each once, as its stored check names them; none where its state is another."""
    if state(run, store) != RULE_BROKEN or not run.check_report:
        return ()
    from onetrace_console.bounded_json import load_json_bounded
    from onetrace_console.viewer.report import parse, rule_name

    report = parse(load_json_bounded(store.get(run.check_report).decode("utf-8"), "the check report"))
    return tuple(dict.fromkeys(rule_name(f) for f in report.broken_rules()))


#: A run that broke a rule, its output files required or not.
INTACT = "The record is intact."
INTACT_WITHOUT = "The record is intact, checked without its output files."


def broken_said(names: tuple[str, ...], *, outputs: bool = True) -> str:
    """What a run's page says of it: 'The record is intact. The run broke 2 rules: "a" and "b".'"""
    quoted = [f'"{n}"' for n in names]
    listed = quoted[0] if len(quoted) == 1 else f"{', '.join(quoted[:-1])} and {quoted[-1]}"
    count = "1 rule" if len(names) == 1 else f"{len(names)} rules"
    return f"{INTACT if outputs else INTACT_WITHOUT} The run broke {count}: {listed}."


def said(run: StoredRun, store: Store) -> str:
    """One run's rung 1 in a one-line list: its label, and the reason where there is one."""
    s, reason = state(run, store), why(run, store)
    return f"{LABEL[s]} ({reason})" if reason else LABEL[s]


def runs_in(runs, store: Store, wanted: str) -> tuple[StoredRun, ...]:
    """The runs of `runs` whose rung 1 is `wanted`, in their order."""
    return tuple(r for r in runs if state(r, store) == wanted)


#: A comparison with a side whose rung 1 reads "Couldn't check": what the SDK's `diff` says of
#: the pair is never shown as a finding. {name}: that run, {role}: baseline or candidate.
UNCHECKED_SIDE = (
    "Couldn't check {name}, the {role}: its own check could not be done, so this comparison shows no verdict."
)
#: The run page's reason, in its "Couldn't be checked from here" frame.
UNCHECKED_MARKS = "{name}, the {role}, couldn't be checked, so this comparison shows no verdict"
#: The start-up list's line for such a comparison. {names}: the folders, " and "-joined.
UNCHECKED_SAID = "Couldn't check {names}, so no verdict is shown"


def unchecked_sides(comparison, store: Store) -> tuple[tuple[str, StoredRun], ...]:
    """(role, run) for each side of `comparison` whose "Records agree" reads "Couldn't check",
    baseline first. The SDK's `diff` reads only the receipts it is given and calls a run the
    verifier refuses identical to its baseline, so a pair with such a side shows no verdict from
    `diff`: every page that reads a comparison asks this first."""
    out = []
    for role, key in (
        ("baseline", getattr(comparison, "run_a", None)),
        ("candidate", getattr(comparison, "run_b", None)),
    ):
        if not key:
            continue
        try:
            run = store.get_run(key)
        except Exception:  # noqa: BLE001 - a record that can't be read is said where it is read
            run = None
        if run is not None and state(run, store) == COULDNT:
            out.append((role, run))
    return tuple(out)
