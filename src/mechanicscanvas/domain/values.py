"""Numbers that remember the letter they were written as.

``m``, ``2m`` or ``θ`` can stand where a number does. A Letter is a float with a sample
value, so every calculation works unchanged; only the text and the algebra look at its name.
"""

from __future__ import annotations

from fractions import Fraction


class Letter(float):
    """``factor`` times the letter ``name``, whose sample value is ``unit``."""

    __slots__ = ("factor", "name", "unit")

    name: str
    factor: Fraction
    unit: float

    def __new__(cls, name: str, unit: float, factor: Fraction | int = 1) -> Letter:
        made = super().__new__(cls, float(factor) * unit)
        made.name, made.factor, made.unit = name, Fraction(factor), unit
        return made

    @property
    def text(self) -> str:
        if self.factor == 1:
            return self.name
        if self.factor.denominator == 1:
            return f"{self.factor.numerator}{self.name}"
        if self.factor.numerator == 1:
            return f"{self.name}/{self.factor.denominator}"
        return f"{self.factor.numerator}{self.name}/{self.factor.denominator}"

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Letter):
            return self.name == other.name and self.factor == other.factor
        return False

    def __ne__(self, other: object) -> bool:
        return not self == other

    def __hash__(self) -> int:
        return hash((self.name, self.factor))

    def __reduce__(self) -> tuple[type[Letter], tuple[str, float, Fraction]]:
        return Letter, (self.name, self.unit, self.factor)

    def __repr__(self) -> str:
        return f"Letter({self.text})"


def is_letter(value: float) -> bool:
    return isinstance(value, Letter)
