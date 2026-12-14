"""The chip glossary: one word, icon and colour per verdict, the one table a chip's look comes from.

Thirteen chips, each with its word, its icon (or none), one of six colours and what it means; the glossary page
(`glossary_page`) draws them in this order. The six colours are tokens, a ground and an ink each, light and dark,
in `chips.css`: the one place they are written. Buttons and links are dark ink, never one of these colours.

`tones.py`'s kinds each take one of the six (`KIND_COLOUR`), so a page drawn by its kind has a colour here.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from onetrace_console import tones
from onetrace_console.words import escape


class Chip(NamedTuple):
    slug: str
    word: str
    #: The icon's name in `ICONS`, or None where the chip has none (Differs, and Same's "=").
    icon: str | None
    colour: str
    meaning: str


#: The six colours, in the legend's order, and the legend's words for each.
COLOURS = {
    "held": "Same, or the check held",
    "differs": "Differs",
    "bad": "Doesn't hold up",
    "policy": "Stopped by policy",
    "untrusted": "After untrusted input",
    "none": "Not recorded, not run, not checked",
}

#: The chips whose colour alone would say another thing, and the legend's words for each, beside its icon and word.
OWN_LEGEND = {"rule-broken": "The run broke a rule; its record is intact"}

CHIPS = (
    Chip("records-agree", "Records agree", "check", "held",
         "The verifier's check held: every receipt matches its digest."),
    Chip("contradicts", "Contradicts its record", "alert", "bad",
         "The verifier found a file or row that differs from what the record says."),
    Chip("rule-broken", "Rule broken", "flag", "differs",
         "The record is intact, and the run broke a rule it declared."),
    Chip("not-checked", "Not checked", "dashed", "none", "The check did not run on this run."),
    Chip("partly-checked", "Partly checked", "half", "none",
         "The check held for what this console reads; parts of the record it can't check were not checked."),
    Chip("couldnt-check", "Couldn't check", "question", "none",
         "The check ran but had nothing it could check, for a stated reason."),
    Chip("same", "Same", None, "held", "Same as the baseline."),
    Chip("differs", "Differs", None, "differs", "Differs from the baseline."),
    Chip("stopped-by-policy", "Stopped by policy", "ban", "policy", "A gated step was refused by a decision."),
    Chip("not-recorded", "Not recorded", "eye-off", "none", "The record holds no value for this."),
    Chip("not-observed", "Not observed", "eye-closed", "none",
         "The record says the recorder could not see this, and the reason stands beside it."),
    Chip("did-not-run", "Did not run", "dashed", "none", "The step was declared but did not run."),
    Chip("not-time-anchored", "Not time-anchored", "clock", "none",
         "No outside service recorded when the record was made."),
    Chip("demo-key", "Demo key", "key", "none",
         "Signed with the public demo key: unchanged since signing, signer unknown."),
    Chip("didnt-hold-up", "Didn't hold up", "flag", "bad",
         "Memory flag: the writing run contradicts its record, failed a check, was refused, or is an incident."),
    Chip("after-untrusted-input", "After untrusted input", "flag", "untrusted",
         "Memory flag: the run read external input before writing."),
)  # fmt: skip

#: Same's mark, drawn as a glyph rather than an icon.
SAME_MARK = "="

#: Each icon's lines, in a 16-unit box, drawn in the chip's own ink.
ICONS = {
    "check": '<circle cx="8" cy="8" r="6"/><path d="M5.5 8.2l1.7 1.7 3.3-3.6"/>',
    "alert": '<path d="M8 1.8l5.2 2v4c0 3-2.3 5.3-5.2 6.4C5.1 13.1 2.8 10.8 2.8 7.8v-4z"/><path d="M8 5v3.2M8 10.6v.1"/>',
    "dashed": '<circle cx="8" cy="8" r="6" stroke-dasharray="2.2 2"/>',
    "half": '<circle cx="8" cy="8" r="6"/><path d="M8 2v12"/>',
    "question": '<circle cx="8" cy="8" r="6"/><path d="M6.4 6.3a1.7 1.7 0 1 1 2.4 1.6c-.5.3-.8.6-.8 1.2M8 11v.1"/>',
    "ban": '<circle cx="8" cy="8" r="6"/><path d="M3.8 3.8l8.4 8.4"/>',
    "eye-off": '<path d="M2 8s2.2-4 6-4 6 4 6 4-2.2 4-6 4-6-4-6-4z"/><circle cx="8" cy="8" r="1.8"/><path d="M2.5 2.5l11 11"/>',
    "eye-closed": '<path d="M2 6.5c1.4 2.4 3.5 3.7 6 3.7s4.6-1.3 6-3.7"/><path d="M8 10.2v2.6M4.4 9.2l-1.3 2.1M11.6 9.2l1.3 2.1"/>',
    "clock": '<circle cx="8" cy="8" r="6"/><path d="M8 4.8V8l2.2 1.4"/>',
    "key": '<circle cx="5.2" cy="10.8" r="2.6"/><path d="M7.1 8.9L13 3M11 5l1.6 1.6"/>',
    "flag": '<path d="M3.5 14V2.5M3.5 3h8l-1.6 3 1.6 3h-8"/>',
}

#: `tones.py`'s kinds, each on one of the six colours.
KIND_COLOUR = {
    tones.HELD: "held",
    tones.FAILED: "bad",
    tones.BROKE_RULE: "differs",
    tones.NOT_DONE: "none",
    tones.NOT_MADE: "none",
    tones.DECLINED: "policy",
    tones.FIRST_DIFFERENCE: "differs",
    tones.CHANGED_AFTER: "differs",
}

_CSS_FILE = Path(__file__).with_name("chips.css")


@lru_cache(maxsize=1)
def css() -> str:
    """The six colours' tokens, light and dark, as `chips.css` writes them, with the chip's own rule."""
    return (
        _CSS_FILE.read_text(encoding="utf-8")
        + "".join(
            f".cp :is(.chip,.swatch)[data-colour={c}]{{background:var(--chip-{c}-bg);color:var(--chip-{c}-ink)}}\n"
            for c in COLOURS
        )
        + (
            ".cp :is(.chip,.swatch){display:inline-flex;align-items:center;gap:5px;padding:2px 9px;border-radius:var(--r-pill);"
            "font-size:var(--fs-small);font-weight:600;white-space:nowrap}\n"
            ".cp .chip>svg{width:13px;height:13px;flex:none;fill:none;stroke:currentColor;stroke-width:1.5;"
            "stroke-linecap:round;stroke-linejoin:round}\n"
            ".cp .chip>b{font-weight:700}\n"
        )
    )


@lru_cache(maxsize=2)
def palette(theme: str = "light") -> dict[str, str]:
    """{token: #rrggbb} for the six colours in a theme, as `chips.css` sets them."""
    blocks = re.findall(r"^(:root[^{]*)\{(--chip[^}]*)\}", _CSS_FILE.read_text(encoding="utf-8"), re.M)
    want = ":root" if theme == "light" else ":root:not([data-theme=light])"
    body = next(b for sel, b in blocks if sel == want)
    return dict(re.findall(r"--([\w-]+):(#[0-9a-fA-F]{6})", body))


def contrast(a: str, b: str) -> float:
    """WCAG's contrast ratio of two #rrggbb colours."""

    def lum(h: str) -> float:
        def ch(v: int) -> float:
            c = v / 255
            return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

        r, g, b_ = (int(h[i : i + 2], 16) for i in (1, 3, 5))
        return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b_)

    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def chip(c: Chip) -> str:
    """A chip as every page draws it: its icon or mark, then its word, in its colour."""
    #: Same's "=" is drawn by the stylesheet (`pill_css`), as on every chip, so a chip's text is its word alone.
    mark = f'<svg viewBox="0 0 16 16" aria-hidden="true">{ICONS[c.icon]}</svg>' if c.icon else ""
    icon = f' data-icon="{c.icon}"' if c.icon else ""
    return f'<span class="chip" data-chip="{c.slug}" data-colour="{c.colour}"{icon}>{mark}{escape(c.word)}</span>'


#: A comparison's marks on a step, the stage named beside the chip, never in it: Same and Differs as above, and these.
MARKS = (
    Chip("first-difference", "First difference", None, "differs",
         "The first step where the two runs' records differ."),
    Chip("noise-only", "Noise only", "dashed", "none",
         "The two records differ only in fields that differ between any two runs."),
)  # fmt: skip
#: The order the glossary page lists the marks in.
MARK_ORDER = ("same", "differs", "first-difference", "noise-only")

#: Answers on the evidence ladder, and the run's answers drawn beside it: each keeps its own words, with its kind's
#: colour and icon. A "Yes" answers its own rung's question; it is never "Records agree" off that rung.
LADDER = (
    Chip("yes", "Yes", "check", "held", "The question is answered yes by the record."),
    Chip("no", "No", "alert", "bad", "The question is answered no: a check ran and failed."),
    Chip("verified", "Verified", "check", "held", "The run's record verifies: the verifier's checks held."),
    Chip("contradicts-itself", "Contradicts itself", "alert", "bad",
         "The run's records disagree with each other."),
    Chip("not-anchored", "Not anchored", "clock", "none", "The record carries no outside time anchor."),
    Chip("unsigned", "Unsigned", "dashed", "none", "The record carries no signature."),
    Chip("key-not-trusted", "Signed, key not trusted", "flag", "untrusted",
         "Signed, with a key not on this console's trust list."),
    Chip("not-declared", "Not declared", "dashed", "none", "The run declared no approved plan."),
    Chip("not-a-graph-run", "Not a graph run", "dashed", "none", "A straight-line run: the question is about graphs."),
    Chip("no-records", "No records", "dashed", "none", "No records for this question."),
    Chip("not-reached", "Not reached", "ban", "policy", "The run stopped at a step's own rule before this."),
    Chip("not-compared", "Not compared", "dashed", "none", "No comparison was made."),
    Chip("written-after-input-of-unknown-trust", "After input of unknown trust", "flag", "untrusted",
         "Memory flag: the run read input whose trust isn't recorded before writing."),
    Chip("read-from-a-run-that-didnt-hold-up", "Read from a run that didn't hold up", "flag", "bad",
         "Memory flag: the value was read from a run that didn't hold up."),
    Chip("inherited-flag", "Inherited flag", "flag", "untrusted",
         "Memory flag: the value carries a flag from the run that wrote it."),
    Chip("read-an-inherited-flag", "Read a value with an inherited flag", "flag", "untrusted",
         "Memory flag: the value read carries a flag from an earlier run."),
    Chip("header-disagrees", "Header disagrees", "alert", "bad",
         "Incident: the run's header disagrees with its receipts."),
    Chip("run-id-reused", "Run id reused", "dashed", "none", "Incident: a run id is used by two stored runs."),
    Chip("missing-stage", "A declared stage missing", "alert", "bad",
         "The check found a declared stage with no receipt."),
    Chip("last-attempt-failed", "Last attempt failed", "dashed", "none",
         "A stage's last attempt raised an error, which the record keeps; no check failed."),
    Chip("stopped-at-a-step", "Stopped at a step", "ban", "policy",
         "A step's own rule declined the run's last attempt, and the run stopped there."),
)  # fmt: skip

#: The verifier's own row words, in sentence case, as the verifier means them: never translated into a verdict.
VERIFIER = (
    Chip("pass", "Pass", "check", "held", "The verifier's row passed."),
    Chip("fail", "Fail", "alert", "bad", "The verifier's row failed."),
    Chip("not-run", "Not run", "dashed", "none", "The verifier did not run this row."),
    Chip("couldnt-check", "Couldn't check", "question", "none",
         "The verifier couldn't check this row; its counts beside it."),
)  # fmt: skip

#: Every word a chip may carry, by its word: verdicts, marks, ladder answers and the verifier's words. A word in two
#: groups is one chip (Couldn't check), with one colour.
TABLE: dict[str, Chip] = {}
for _c in (*CHIPS, *MARKS, *LADDER, *VERIFIER):
    _was = TABLE.setdefault(_c.word, _c)
    assert _was.colour == _c.colour and _was.icon == _c.icon, _c
BY_SLUG = {c.slug: c for c in TABLE.values()}


def pill(
    word: str,
    *,
    tone: str = "",
    attrs: str = "",
    tag: str = "span",
    href: str = "",
    base: str = "pill",
) -> str:
    """A chip on any page: `word` must be one of the table's (KeyError otherwise: no page draws a chip of its own),
    and is the chip's whole text: what qualifies it stands beside it (`beside`). The row's slug, colour and icon ride
    as attributes after the page's own (`attrs`); the stylesheet draws the colour and the icon (`pill_css`), so a
    chip's words are its text and nothing else. `tone` keeps a page's own class beside "pill" for its layout."""
    c = TABLE[word]
    cls = f"{base} {tone}" if tone else base
    link = f' href="{escape(href, quote=True)}"' if href else ""
    icon = f' data-icon="{c.icon}"' if c.icon else ""
    return (
        f'<{tag} class="{cls}"{link}{attrs} data-chip="{c.slug}" data-colour="{c.colour}"{icon}>'
        f"{escape(c.word)}</{tag}>"
    )


def beside(text: str, *, attrs: str = "") -> str:
    """What qualifies a chip (a stage, a baseline, a reason, a count), as plain text in ink after it: never in it."""
    return f' <span class="beside"{attrs}>{escape(text)}</span>' if text else ""


#: The record's own words for a value its recorder could not see, alone or with a reason after a colon.
NOT_OBSERVED = "not observed"


def not_observed(said: str) -> str | None:
    """`said`, a record's words, as the chip with the record's reason beside it, where they say "not observed"; None for
    any other words. The one way a page says it, so it is said only where a record does: a value the record does not
    hold was not recorded, and a row the verifier did not run was not run."""
    head, colon, reason = said.partition(":")
    if head != NOT_OBSERVED:
        return None
    return pill("Not observed") + beside(reason.strip(), attrs=' data-words="record"')


def icon_svg(icon: str) -> str:
    """The icon's file, as the console ships it under `static/icons/chip-<icon>.svg` (a test holds the two the same)."""
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" '
        f'stroke-linecap="round" stroke-linejoin="round">{ICONS[icon]}</svg>\n'
    )


#: A ladder row's answer, by its state (`tones.RUNG`), as the table words it.
RUNG_WORD = {
    "yes": "Yes",
    "no": "No",
    "rule-broken": "Rule broken",
    "couldnt-check": "Couldn't check",
    "not-checked": "Not checked",
    "partly-checked": "Partly checked",
    "signed-untrusted": "Signed, key not trusted",
    "unsigned": "Unsigned",
    "not-anchored": "Not anchored",
    "not-declared": "Not declared",
    "not-a-graph-run": "Not a graph run",
    "no-records": "No records",
    "not-reached": "Not reached",
    #: The check has not reached the run: the record holds no verdict, which says nothing of whether a check ran.
    "no-verdict": "Not recorded",
}


def rung_colour(state: str) -> str:
    """A ladder row's colour: its answer's in the table, or, for a state the table words no answer for, its kind's."""
    from onetrace_console import tones

    word = RUNG_WORD.get(state)
    return TABLE[word].colour if word else KIND_COLOUR[tones.RUNG.get(state, tones.NOT_MADE)]


#: The table's colour on every chip drawn by `pill`, wherever a page's own rules place it, and on the ladder's
#: answers by their kind: written last, so it is the colour a chip shows.
def pill_css() -> str:
    from onetrace_console import tones

    rules = "".join(
        f"html body :is(.pill,.chip)[data-chip][data-colour={c}]{{background:var(--chip-{c}-bg);color:var(--chip-{c}-ink)}}\n"
        for c in COLOURS
    )
    rules += (
        'html body :is(.pill,.chip)[data-chip][data-icon]:not(:has(>svg))::before{content:"";display:inline-block;width:12px;height:12px;margin-right:4px;'
        "vertical-align:-1px;background:currentColor;-webkit-mask:var(--chip-icon) center/contain no-repeat;"
        "mask:var(--chip-icon) center/contain no-repeat}\n"
        'html body :is(.pill,.chip)[data-chip=same]:not(:has(>b))::before{content:"= ";font-weight:700}\n'
    )
    #: Each icon is a file the console ships beside the sidebar's (`static/icons/`), so no stylesheet names a data: URL.
    rules += "".join(
        f"html body :is(.pill,.chip)[data-icon={i}]{{--chip-icon:url(/static/icons/chip-{i}.svg)}}\n" for i in ICONS
    )
    for state in tones.RUNG:
        colour = rung_colour(state)
        rules += (
            f"html body :is(tr[data-rung],tr[data-badge])[data-state={state}]>td:last-child>span:first-child"
            f"{{background:var(--chip-{colour}-bg);color:var(--chip-{colour}-ink)}}\n"
        )
    return rules + LABEL_CSS


#: The verifier's row results, as it writes them, and the table's words for them: the same claim, in sentence case.
VERIFIER_WORD = {"PASS": "Pass", "FAIL": "Fail", "NOT-RUN": "Not run", "Couldn't check": "Couldn't check"}


def verifier(result: str, *, tone: str = "", attrs: str = "") -> str:
    """A verifier row's result as its chip. A result the verifier writes that the table doesn't word is said whole,
    beside "Couldn't check", never read as another result."""
    word = VERIFIER_WORD.get(result)
    if word is None:
        return pill("Couldn't check", tone=tone, attrs=attrs) + beside(result or "no result")
    return pill(word, tone=tone, attrs=attrs)


def label(text: str, *, attrs: str = "", tag: str = "span", href: str = "") -> str:
    """A word that is not a verdict (a setting's state, a count, "benchmark", "This step"): plain, in ink, never a
    chip's ground or colour."""
    link = f' href="{escape(href, quote=True)}"' if href else ""
    return f'<{tag} class="plain-label"{link}{attrs}>{escape(text)}</{tag}>'


#: A plain label's look: the text's own size and ink, a little weight; a link keeps the links' colour.
LABEL_CSS = (
    "html body .plain-label{font-size:var(--fs-small);font-weight:600;color:var(--ink);background:none;padding:0}\n"
    "html body a.plain-label{color:var(--accent)}\n"
)


#: The SDK's reference verdict words (`onetrace.reference.RUN_WORDS`) as the table's marks, and what stands beside the
#: chip: "refused" is the check declining to judge, so it is "Couldn't check", with "refused" beside it.
REFERENCE_WORD = {"identical": ("Same", ""), "diverged": ("Differs", ""), "could not check": ("Couldn't check", ""),
                  "refused": ("Couldn't check", "refused")}  # fmt: skip


def reference(word: str, at: str = "", *, attrs: str = "", tone: str = "") -> str:
    """A run's reference verdict as its mark; beside the chip, never in it, what the verdict adds ("refused", or a
    word the table doesn't hold, said whole) and the step it parts at ("at X")."""
    mark, more = REFERENCE_WORD.get(word, ("Couldn't check", word))
    at_step = f' <span class="at" data-verdict-at>{escape(at)}</span>' if at else ""
    return pill(mark, attrs=attrs, tone=tone) + beside(more) + at_step


#: Words a drawer says that the table words otherwise: the same claim, one chip, and what qualifies it, which stands
#: beside the chip in ink ("vs baseline", "history", "in both"), never in it.
SAID_AS = {"First differences": ("First difference", ""), "No verdict recorded": ("Not recorded", ""),
           "Changed after it": ("Differs", ""), "Same again": ("Same", ""),
           "Changed vs baseline": ("Differs", "vs baseline"), "Diverged": ("Differs", ""),
           "Different history": ("Differs", "history"), "Same in both": ("Same", "in both"),
           "Not recorded:": ("Not recorded", "")}  # fmt: skip


def said(words: str, *, tone: str = "", attrs: str = "", tag: str = "span", href: str = "", base: str = "pill") -> str:
    """A drawer's words as a chip and what follows it: the table's word leads ("Records agree (its reason)",
    "First difference · stage 3 · read_invoice"), and the rest stands beside the chip, never in it. KeyError where the
    words lead with no word of the table."""
    cuts = [i for i in (words.find(" · "), words.find(" ("), words.find(", "), words.find(". ")) if i > 0]
    if words in TABLE or words in SAID_AS or not cuts:
        head, rest = words, ""
    else:
        head, rest = words[: min(cuts)], words[min(cuts) :].removeprefix(",").removeprefix(".").strip()
    head, more = SAID_AS.get(head, (head, ""))
    rest = f"{more} {rest}".strip()
    return pill(head, tone=tone, attrs=attrs, tag=tag, href=href, base=base) + beside(rest)


def said_or_label(words: str, **kw) -> str:
    """`said` where the words lead with a word of the table; otherwise the words are no verdict (a step's number, a
    heading), and stand as a plain label."""
    try:
        return said(words, **kw)
    except KeyError:
        return label(words, attrs=kw.get("attrs", ""), tag=kw.get("tag", "span"), href=kw.get("href", ""))
