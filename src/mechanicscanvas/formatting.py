"""Numbers and units as they are shown on screen (no Qt dependency)."""

from __future__ import annotations

import math


def number(value: float, digits: int = 4) -> str:
    """``8.4870`` -> ``"8.487"``: significant figures, and no exponent for everyday sizes."""
    if not math.isfinite(value):
        return "∞" if value > 0 else "−∞"
    if value == 0.0 or abs(value) < 1e-9:
        return "0"
    rounded = float(f"{value:.{digits}g}")
    size = abs(rounded)
    if 1e-4 <= size < 1e9:
        places = max(0, digits - 1 - math.floor(math.log10(size)))
        text = f"{rounded:.{places}f}"
        if "." in text:
            text = text.rstrip("0").rstrip(".")
    else:
        text = f"{rounded:.{digits}g}"
    return text.replace("-", "−")


def quantity(value: float, unit: str, digits: int = 4) -> str:
    return f"{number(value, digits)} {unit}".rstrip()


def newtons(value: float) -> str:
    return quantity(value, "N")


def exact(value: float) -> str:
    """A value the way it was typed, so that writing a problem and reading it back loses nothing."""
    text = f"{value:.15g}"
    if "e" in text:
        text = f"{value:.18f}".rstrip("0").rstrip(".")
    return text
