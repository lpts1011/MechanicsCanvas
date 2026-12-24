"""What the parts of a question are called on the page and in the window."""

from __future__ import annotations

import re
from collections.abc import Sequence

#: The label that comes before the second one, when the first part has none of its own.
_BEFORE = {"b": "a", "ii": "i", "2": "1", "B": "A", "II": "I"}


def part_names(first: str, others: Sequence[str]) -> list[str]:
    """``("a", ["b", "after landing"])`` -> ``["Part (a)", "Part (b)", "After landing"]``."""
    if not first and others:
        first = _BEFORE.get(others[0], "")
    names = [_name(first) if first else "First part"]
    for label in others:
        name = _name(label)
        again = sum(1 for old in names if old == name or old.startswith(f"{name}, "))
        names.append(f"{name}, {again + 1}" if again else name)
    return names


def _name(label: str) -> str:
    bare = label.strip().strip("().")
    if re.fullmatch(r"[A-Za-z]?\d{0,2}|[ivxIVX]+", bare):
        return f"Part ({bare})"
    return bare[:1].upper() + bare[1:]
