"""Where a run's link leads: its Investigate page (`compared.html`) where it is the candidate of a stored comparison, its
record page (`case.html`) otherwise. A run that is only a baseline has no finding of its own to open on.

For pages drawn anew whenever a run or a comparison is stored: lists, the Overview, a pipeline's pages, what is drawn as
asked. A sealed page and a comparison's page keep the record page's address, as their bytes don't follow what is stored
after them. Both addresses always answer.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from onetrace_console.store import Store

RECORD, INVESTIGATE = "case.html", "compared.html"


def _candidates(store: Store) -> set[str]:
    """The runs that are a stored comparison's candidate, read once per reading of the store (`Store.reading`)."""
    read = store._read()
    if read is None:
        return {c.run_b for c in store.comparisons()}
    if "candidates" not in read:
        read["candidates"] = {c.run_b for c in store.comparisons()}
    return read["candidates"]


def page(store: Store, key: str) -> str:
    """The file name a link to the run `key` opens."""
    return INVESTIGATE if key in _candidates(store) else RECORD


def indexed(index: dict | None) -> dict[str, str]:
    """{run key: the file name its link opens} for each candidate the run index names; any other run's is `RECORD`."""
    return {str(c["b"]): INVESTIGATE for c in (index or {}).get("comparisons") or [] if c.get("b")}
