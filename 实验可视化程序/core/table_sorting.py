from __future__ import annotations

import math
from typing import Any, Iterable


def _as_number(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def sort_rows(rows: Iterable[dict], field: str, *, descending: bool = False, numeric: bool = False) -> list[dict]:
    """Sort dictionaries by a raw field while keeping missing values at the bottom."""
    available: list[tuple[Any, dict]] = []
    missing: list[dict] = []
    for row in rows:
        value = row.get(field)
        if numeric:
            key = _as_number(value)
        else:
            key = str(value).strip().casefold() if value not in (None, "") else None
        if key is None:
            missing.append(row)
        else:
            available.append((key, row))
    available.sort(key=lambda item: item[0], reverse=descending)
    return [row for _, row in available] + missing
