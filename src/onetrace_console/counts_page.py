"""All counts, as cards: every count the console draws on, grouped by the question it answers, its number in a column of its
own. Each row is the count's own sentence (`home.Tally.sentence`), whole, and one link to exactly the runs it counted; what
every row of the page or of its card repeats ("runs of 66", "signed by a known recorder") is said once above it, and kept in
the row for a reader who hears it. A count of 0 stays listed, in grey."""

from __future__ import annotations

from onetrace_console.words import escape

#: (the card's question, the counts under it by slug or by the start of it), in the page's order; a count no card names goes
#: under the last.
GROUPS = (
    (
        "Do the records agree?",
        (
            "records-agree",
            "contradicts",
            "rule-broken",
            "could-not-check",
            "not-checked",
            "partly-checked",
            "no-verdict",
            "run-id-reused",
        ),
    ),
    ("What needs a look", ("needs-attention", "changed-vs-baseline", "stopped-by-a-step", "most-recent", "all")),
    (
        "Is every declared stage recorded?",
        ("nothing-missing", "missing-a-declared-stage", "stopped-at-a-step", "missing-not-established"),
    ),
    ("Signed by a known recorder?", ("signed-",)),
    ("Committed by a known time?", ("anchored-",)),
    ("By incident rule", ("i-",)),
    ("By pipeline", ("pipeline-",)),
)
OTHER = "Other counts"
#: The words a card's question already says, which each of its rows begins with.
SAID_ABOVE = ("signed by a known recorder: ", "committed by a known time: ")


def _under(slug: str, named: tuple[str, ...]) -> bool:
    return any(slug == n or (n.endswith("-") and slug.startswith(n)) for n in named)


def _row(t) -> str:
    """One count: its sentence in parts, the number, what is said above it, the count's words and what they rest on."""
    number, rest = t.sentence.split(" ", 1)
    unit, label = rest.split(" — ", 1)
    above = f" {unit} — "
    for said in SAID_ABOVE:
        if label.startswith(said):
            above, label = above + said, label[len(said) :]
    cut = min((i for i in (label.find(": "), label.find(", ")) if i > 0), default=len(label))
    reasons = "".join(f"<li>{escape(r)}</li>" for r in t.reasons)
    return (
        f'<li data-tally="{escape(t.slug, quote=True)}">'
        f'<a href="{escape(t.href, quote=True)}"{"" if t.count else ' class="zero"'}><span class="n">{escape(number)}</span>'
        f'<span class="above">{escape(above)}</span><span class="what">{escape(label[:cut])}</span>'
        #: The mark between the two lines is kept for a reader who hears the sentence.
        + (
            f'<span class="above">{escape(label[cut : cut + 2])}</span><span class="rests">{escape(label[cut + 2 :])}</span>'
            if label[cut:]
            else ""
        )
        + "</a>"
        + (f'<ul class="plain" data-section="reasons">{reasons}</ul>' if reasons else "")
        + "</li>"
    )


def cards(counted) -> str:
    left, out = list(counted), []
    for head, named in GROUPS:
        mine = sorted(
            (t for t in left if _under(t.slug, named)),
            key=lambda t: named.index(t.slug) if t.slug in named else len(named),
        )
        left = [t for t in left if t not in mine]
        if mine:
            out.append((head, mine))
    if left:
        out.append((OTHER, left))
    return (
        '<div class="count-cards" data-section="counts">'
        + "".join(
            f'<section class="count-card"><h2>{escape(head)}</h2><ul class="plain">{"".join(_row(t) for t in mine)}</ul></section>'
            for head, mine in out
        )
        + "</div>"
    )


CSS = """
.cp .count-cards{columns:2;column-gap:14px}
.cp section.count-card{break-inside:avoid;margin:0 0 14px;padding:0;background:var(--surface);border:1px solid var(--line);
  border-radius:var(--r-card);overflow:hidden}
.cp section.count-card>h2{padding:14px 18px 12px;border-bottom:1px solid var(--line)}
.cp section.count-card li[data-tally]{margin:0;padding:8px 18px;border-bottom:1px solid var(--line-soft)}
.cp section.count-card li[data-tally]:last-child{border-bottom:0}
.cp section.count-card a{position:relative;display:block;padding-left:56px;text-decoration:none}
.cp section.count-card a:is(:hover,:focus-visible) .what{text-decoration:underline}
.cp section.count-card .n{position:absolute;left:0;width:40px;text-align:right;font-family:var(--font-mono);color:var(--ink)}
.cp section.count-card .above{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
.cp section.count-card .what{display:inline-block}
.cp section.count-card .what::first-letter{text-transform:uppercase}
.cp section.count-card .rests{display:block;font-size:var(--fs-small);color:var(--ink-muted)}
.cp section.count-card [data-section=reasons]{margin:0 0 0 56px;font-size:var(--fs-small);color:var(--ink-muted)}
.cp section.count-card .zero :is(.n,.what,.rests){color:var(--ink-faint)}
@media (max-width:900px){.cp .count-cards{columns:1}}
"""
