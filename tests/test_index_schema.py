"""The index's schema files (`index_schema/<version>.sql`) declare each table `index_rows` derives with exactly its
columns, in order, its key as the primary key, and the bookkeeping tables beside them. Read as text: no database."""

from __future__ import annotations

import re
from importlib import resources

from onetrace_console import index_rows

_TABLE = re.compile(r"CREATE TABLE (\w+) \((.*?)\n\);", re.S)


def _schema(version: int) -> dict[str, list[str]]:
    text = resources.files("onetrace_console").joinpath(f"index_schema/{version:04d}.sql").read_text(encoding="utf-8")
    return {name: [ln.strip().rstrip(",") for ln in body.strip().splitlines()] for name, body in _TABLE.findall(text)}


def test_the_schema_declares_each_derived_table_with_its_columns_and_key(examined):
    tables = _schema(index_rows.SCHEMA_VERSION)
    examined(len(index_rows.TABLES), "derived tables")
    for name, (keys, cols) in index_rows.TABLES.items():
        lines = tables[name]
        declared = [ln.split()[0] for ln in lines if not ln.startswith("PRIMARY KEY")]
        assert declared == [*keys, *cols], name
        assert f"PRIMARY KEY ({', '.join(keys)})" in lines, name
    assert set(tables) == {*index_rows.TABLES, "index_meta", "arrivals"}


def test_the_version_the_rows_are_for_has_its_schema_file():
    assert resources.files("onetrace_console").joinpath(f"index_schema/{index_rows.SCHEMA_VERSION:04d}.sql").is_file()
