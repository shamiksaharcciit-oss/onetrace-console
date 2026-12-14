"""The density pass, its stylesheet part: smaller type, set after the pinned token blocks, which stay as vendored.

Body text 15 px (was the target's 16) and page titles 24 px (was 34), as one override after the target's type scale
(`viewer.tokens.DENSITY`). The skin's block and the vendored dark tokens are unchanged, each still checked by its pin.
"""

from __future__ import annotations


def test_body_text_is_15_px_and_page_titles_24_px():
    from onetrace_console.viewer import tokens

    got = tokens.scale()
    assert got["fs-body"] == "15px", got
    assert got["fs-h1"] == "24px", got


def test_the_pinned_token_blocks_are_unchanged():
    import hashlib

    from onetrace_console.viewer import skin_tokens, tokens

    assert hashlib.sha256(skin_tokens.BLOCK.encode("utf-8")).hexdigest() == tokens.SPEC_FENCE_DIGEST
    assert hashlib.sha256(tokens.DARK_PATH.read_bytes()).hexdigest() == tokens.DARK_DIGEST


def test_the_page_carries_the_density_after_the_scale():
    from onetrace_console.viewer import tokens

    css = tokens.scale_css()
    assert "--fs-body:15px" in css and "--fs-h1:24px" in css
