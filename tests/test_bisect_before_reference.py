"""First to leave counts the runs recorded from the run the reference was made from on, in every part (screen 24).

On the demo's P12 the reference was made from pzz-66, and pzz-65 was recorded just before it. onetrace reads every
run against the reference, so pzz-65 "diverged at read_invoice"; the page used to count it in its by-step table
("Before the first run to read as the reference, 1 already left it here") while its headline counted from pzz-66 on,
and the noise reading named it as not compared. Now a run recorded before the reference's run is counted by none of
them: the headline, the by-step table and the runs table each list it apart, under one heading, and the three lists
are the same set.
"""

from __future__ import annotations

import html
import re

BEFORE = "pzz-65-invoice-agent-permit-other-amount"


def _text(part: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", part)).split())


def _page(shared_demo) -> str:
    return (shared_demo["folder"] / "store" / "pages" / "bisect-p12.html").read_text(encoding="utf-8")


def _apart(page: str) -> dict[str, set[str]]:
    """Each part's list of the runs recorded before the reference, by the part: the runs it names there."""
    out = {}
    for part in ("bisect-answer-before", "bisect-steps-before", "bisect-runs-before"):
        m = re.search(rf'<(p|tr)\b[^>]*data-section="{part}"[^>]*>(.*?)</\1>', page, re.S)
        out[part] = set(re.findall(r"pzz-\d+[\w-]*", _text(m.group(2)))) if m else set()
    return out


def test_p12_lists_the_run_recorded_before_the_reference_apart_in_all_three_parts(shared_demo, examined):
    from onetrace_console import bisect_page

    page = _page(shared_demo)
    apart = _apart(page)
    examined(len(apart), "parts of the page, each listing the runs recorded before the reference")
    assert apart == dict.fromkeys(apart, {BEFORE}), apart
    for part in apart:
        m = re.search(rf'data-section="{part}"[^>]*>(.*?)</(?:p|tr)>', page, re.S)
        assert bisect_page.BEFORE_REFERENCE.split("{")[0].strip() in _text(m.group(1)), part


def test_no_counted_part_names_the_run_recorded_before_the_reference(shared_demo, examined):
    from onetrace_console import bisect_page

    page = _page(shared_demo)
    counted = {
        "answer": re.search(r'<p data-section="bisect-answer".*?</p>', page, re.S).group(0),
        "noise": re.search(r'<div data-section="bisect-noise".*?</div>', page, re.S).group(0),
        "steps": re.sub(
            r'<tr\b[^>]*data-section="bisect-steps-before".*?</tr>',
            "",
            re.search(r'<table data-section="bisect-steps">.*?</table>', page, re.S).group(0),
            flags=re.S,
        ),
    }
    examined(len(counted), "counted parts")
    for name, part in counted.items():
        assert BEFORE not in _text(part), (name, _text(part))
    assert bisect_page.ALREADY.split("{")[0].strip() not in _text(page)
