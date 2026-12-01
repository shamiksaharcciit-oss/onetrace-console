"""A run's page at phone width, as the mockups' phone screen draws it (the stylesheet's phone rules).

1. The trail is two columns of steps, not one long list.
2. The run's steps are one list down the page: each step's mark on the left, on a line joining them, its number, name
   and state beside it.
3. The menu's button carries its icon before its word.
"""

from __future__ import annotations

import re


def _sheet() -> str:
    from onetrace_console.frame import stylesheet

    return stylesheet().decode("utf-8")


def test_the_trail_is_two_columns_on_a_phone(examined):
    sheet = _sheet()
    examined(1, "stylesheet")
    assert "@media (max-width:600px){nav.trail ol{grid-template-columns:repeat(2,minmax(0,1fr))}}" in sheet
    assert "@media (max-width:600px){nav.trail ol{grid-template-columns:1fr}}" not in sheet


def test_the_steps_are_one_list_down_the_page_on_a_phone(examined):
    from onetrace_console.run_strip import CSS

    examined(1, "rules")
    phone = re.search(r"@media \(max-width:600px\)\{(.*?)\n\}", CSS, re.S)
    assert phone, "no phone rules"
    rules = phone.group(1)
    assert ".cp ol.run-steps{grid-auto-flow:row;grid-template-columns:minmax(0,1fr);gap:0}" in rules
    assert re.search(
        r"\.cp ol\.run-steps>li>a,\.cp ol\.run-steps>li:not\(:has\(>a\)\)\{display:grid;"
        r"grid-template-columns:30px minmax\(0,1fr\)",
        rules,
    )
    #: The line joining the marks runs down from under each mark (its colour is the row's: `run_strip.CSS`).
    assert ".cp ol.run-steps>li:not(:last-child)::after{top:32px;left:14px;bottom:2px;width:2px;height:auto}" in rules


def test_the_menu_button_carries_its_icon(examined):
    from onetrace_console.serve import STATIC_FILES

    sheet = _sheet()
    examined(1, "stylesheet")
    assert re.search(
        r"nav\.frame \.frame-fold\[popovertarget=frame-menu\]::before\{[^}]*mask:url\(/static/icons/menu\.svg\)", sheet
    )
    assert STATIC_FILES["/static/icons/menu.svg"].is_file()
