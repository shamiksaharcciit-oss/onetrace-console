"""A sealed page's foot on the demo's own build, as the run screens draw it (`frame.sealed_footer`): "Local mode ·
example data", as the served pages' foot says it (`frame.footer`), and only there.

1. A run's page sealed on a local console from the demo's own build: its foot says the mode and that the data is the
   demo's examples.
2. Sealed from any other store, or with no store given: the mode alone, as before.
3. On a public console: the public foot, as before.
"""

from __future__ import annotations

FRAME = '<!doctype html><html><body><div class="shell"><nav class="frame" data-frame><!--frame-nav--></nav></div></body></html>'


def _foot(page: str) -> str:
    return page[page.index("<footer") : page.index("</footer>")]


def test_the_demo_s_own_build_says_example_data(shared_demo, tmp_path, examined):
    from onetrace_console import frame
    from onetrace_console.store import Store

    demo = Store(shared_demo["folder"] / "store" / "store")
    other = Store(tmp_path / "store" / "store")
    examined(3, "sealed feet")
    with frame.rendering(onedoor=False, sign_in=False, public=False):
        on_demo = _foot(frame.fill_sealed(FRAME, "runs/x/case.html", store=demo))
        plain = _foot(frame.fill_sealed(FRAME, "runs/x/case.html", store=other))
        bare = _foot(frame.fill_sealed(FRAME, "runs/x/case.html"))
    assert f"<div>{frame.LOCAL_MODE} · {frame.EXAMPLE_DATA}</div>" in on_demo, on_demo
    assert f"<div>{frame.LOCAL_MODE}</div>" in plain and frame.EXAMPLE_DATA not in plain
    assert f"<div>{frame.LOCAL_MODE}</div>" in bare and frame.EXAMPLE_DATA not in bare


def test_a_public_console_keeps_its_own_foot(shared_demo, examined):
    from onetrace_console import frame
    from onetrace_console.public import FOOTER_MODE
    from onetrace_console.store import Store

    demo = Store(shared_demo["folder"] / "store" / "store")
    examined(1, "public sealed foot")
    with frame.rendering(onedoor=False, sign_in=False, public=True):
        foot = _foot(frame.fill_sealed(FRAME, "runs/x/case.html", store=demo))
    assert FOOTER_MODE in foot and frame.EXAMPLE_DATA not in foot
