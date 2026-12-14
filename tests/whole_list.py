"""A runs list read whole: its first page, at the list's own address, then each further page (`render.list_pages`)."""

from __future__ import annotations

from pathlib import Path


def parts(pages: Path, href: str) -> list[Path]:
    out, n = [pages / href], 2
    while (more := pages / f"{href.removesuffix('.html')}-{n}.html").exists():
        out.append(more)
        n += 1
    return out


def whole(pages: Path, href: str) -> str:
    return "".join(p.read_text(encoding="utf-8") for p in parts(pages, href))
