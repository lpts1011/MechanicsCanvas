"""Numbers, units and symbols as they are shown (no Qt dependency).

Working is shown to four significant figures and final answers to three, unless the reader
chooses otherwise. Nothing is ever calculated from a rounded value.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from .domain.values import Letter


@dataclass(slots=True)
class Style:
    """How answers are written. One per running app; tests put it back."""

    #: Significant figures of a final answer; working gets one more.
    figures: int = 3
    normal: str = "N"
    friction: str = "f"
    weight: str = "W"

    @property
    def working(self) -> int:
        return self.figures + 1


STYLE = Style()


def _rounded(value: float, digits: int) -> float:
    """Halves go up, as at school: 0.1225 is 0.123, although the computer holds 0.12249999."""
    exact_enough = Decimal(f"{value:.12g}")
    last = Decimal((0, (1,), exact_enough.adjusted() - digits + 1))
    return float(exact_enough.quantize(last, ROUND_HALF_UP))


def number(value: float, digits: int | None = None, *, keep: bool = False) -> str:
    """``8.4870`` -> ``"8.487"``: significant figures, and no exponent for everyday sizes.

    ``keep`` leaves zeros that say how exact the number is: ``4.90``.
    """
    if isinstance(value, Letter):
        return value.text
    digits = STYLE.working if digits is None else digits
    if not math.isfinite(value):
        return "∞" if value > 0 else "−∞"
    if value == 0.0 or abs(value) < 1e-9:
        return "0"
    rounded = _rounded(value, digits)
    size = abs(rounded)
    if 1e-4 <= size < 1e9:
        places = max(0, digits - 1 - math.floor(math.log10(size)))
        text = f"{rounded:.{places}f}"
        if "." in text and not keep:
            text = text.rstrip("0").rstrip(".")
    else:
        text = f"{rounded:.{digits}g}"
    return text.replace("-", "−")


def quantity(value: float, unit: str, digits: int | None = None) -> str:
    if isinstance(value, Letter):
        return value.text
    return f"{number(value, digits)} {unit}".rstrip()


def final(value: float, unit: str = "") -> str:
    """A final answer, rounded as an examiner would expect."""
    if isinstance(value, Letter):
        return value.text
    text = number(value, STYLE.figures, keep=True)
    return f"{text}°" if unit == "°" else f"{text} {unit}".rstrip()


def newtons(value: float) -> str:
    return quantity(value, "N")


def exact(value: float) -> str:
    """A value the way it was typed, so that writing a problem and reading it back loses nothing."""
    text = f"{value:.15g}"
    if "e" in text:
        text = f"{value:.18f}".rstrip("0").rstrip(".")
    return text


# ----- Fractions and subscripts inside a line of working ----------------------------------

_FRACTION = re.compile(r"⟦([^⟦⟧|]*)\|([^⟦⟧|]*)⟧")


def fraction(above: str, below: str) -> str:
    """A fraction to be drawn with a bar; ``plain`` writes it on one line."""
    return f"⟦{above}|{below}⟧"


def _in_brackets(text: str, *, below: bool = False) -> str:
    """Put brackets round a part of a fraction when one line would change its meaning."""
    depth = 0
    outside = ""
    for sign in text:
        depth += (sign == "(") - (sign == ")")
        if not depth and sign != ")":
            outside += sign
    if re.search(r"(?<=.) [+−×] ", outside) or "/" in outside:
        return f"({text})"
    bare = re.sub(r"^\d*(?:sin|cos|tan) ", "", outside)
    # "u²/g(…)" and "v²/2F" could be read as (u²/g)(…) and (v²/2)F.
    product = re.search(r"(?<=.) |\w\(|\d[^\W\d]", bare if bare != outside else text)
    return f"({text})" if below and product else text


def plain(line: str) -> str:
    """A line of working without markup: fractions become ``(a + b)/c``."""
    while _FRACTION.search(line):
        line = _FRACTION.sub(
            lambda m: f"{_in_brackets(m[1])}/{_in_brackets(m[2], below=True)}", line
        )
    return line
