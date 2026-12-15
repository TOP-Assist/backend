# SPDX-FileCopyrightText: 2026 Bergische Universität Wuppertal
# SPDX-FileCopyrightText: 2026 deepsight GmbH
#
# SPDX-License-Identifier: AGPL-3.0-or-later

"""
Operator definitions for the TOP Assist backend.

The backend imports this package on startup if it is installed. To use your own
operators, replace `data.csv` (keeping its columns) or swap this package for one
that exposes the same `load_operators` function.
"""

import csv
from collections.abc import Iterable
from importlib.resources import files
from typing import TypedDict

__all__ = ["OperatorRecord", "load_operators"]

_COLUMNS = ["operator", "definition", "evidence", "source"]


class OperatorRecord(TypedDict):
    """A single operator."""

    operator: str
    definition: str
    evidence: str
    source: str


def load_operators() -> list[OperatorRecord]:
    """
    Load and check the operators shipped with this package.

    Raises
    ------
    ValueError
        If the source file is missing a column, contains empty values or
        values with surrounding whitespace, or lists an operator twice.
    """
    resource = files(__name__) / "data.csv"
    return _parse(
        resource.read_text(encoding="utf-8").splitlines(keepends=True)
    )


def _parse(lines: Iterable[str]) -> list[OperatorRecord]:
    reader = csv.DictReader(lines, delimiter=";")

    missing = set(_COLUMNS) - set(reader.fieldnames or ())
    if missing:
        raise ValueError(f"data.csv is missing columns: {sorted(missing)}")

    records: list[OperatorRecord] = []
    seen: dict[str, int] = {}

    for row in reader:
        line = reader.line_num
        for column in _COLUMNS:
            value = row[column]
            if not value or value != value.strip():
                raise ValueError(
                    f"data.csv, line {line}: column {column!r} is empty "
                    f"or has surrounding whitespace: {value!r}"
                )

        key = row["operator"].casefold()
        if key in seen:
            raise ValueError(
                f"data.csv, line {line}: operator {row['operator']!r} "
                f"duplicates line {seen[key]}"
            )
        seen[key] = line

        records.append(
            OperatorRecord(
                operator=row["operator"],
                definition=row["definition"],
                evidence=row["evidence"],
                source=row["source"],
            )
        )

    return records
