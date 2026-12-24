"""Just enough algebra to write an answer as a formula.

An equation of motion is a sum of products (``m g sin θ``, ``−μ m g cos θ``, ``F``), so its
solution is one such sum over another. That is all this module knows: adding, multiplying and
tidying such sums, and writing them the way a textbook does.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from fractions import Fraction

from mechanicscanvas.formatting import fraction, number

type Product = tuple[tuple[str, int], ...]


@dataclass(frozen=True, slots=True)
class Sum:
    """A sum of products of symbols, each with a number in front."""

    terms: tuple[tuple[Product, Fraction], ...] = ()

    @staticmethod
    def of(terms: Mapping[Product, Fraction]) -> Sum:
        return Sum(tuple((product, value) for product, value in terms.items() if value))

    @staticmethod
    def symbol(name: str) -> Sum:
        return Sum((((((name, 1),), Fraction(1))),))

    @staticmethod
    def number(value: float | Fraction) -> Sum:
        exact = value if isinstance(value, Fraction) else Fraction(repr(float(value)))
        return Sum((((), exact),)) if exact else Sum()

    def __bool__(self) -> bool:
        return bool(self.terms)

    def __add__(self, other: Sum) -> Sum:
        total = dict(self.terms)
        for product, value in other.terms:
            total[product] = total.get(product, Fraction(0)) + value
        return Sum.of(total)

    def __neg__(self) -> Sum:
        return Sum(tuple((product, -value) for product, value in self.terms))

    def __sub__(self, other: Sum) -> Sum:
        return self + (-other)

    def __mul__(self, other: Sum) -> Sum:
        total: dict[Product, Fraction] = {}
        for one, a in self.terms:
            for two, b in other.terms:
                product = _multiply(one, two)
                total[product] = total.get(product, Fraction(0)) + a * b
        return Sum.of(total)

    def scaled(self, factor: int | Fraction) -> Sum:
        return Sum.of({product: value * factor for product, value in self.terms})

    def split(self, name: str) -> tuple[Sum, Sum]:
        """The part without ``name``, and what multiplies ``name`` in the rest."""
        without: dict[Product, Fraction] = {}
        beside: dict[Product, Fraction] = {}
        for product, value in self.terms:
            powers = dict(product)
            if name not in powers:
                without[product] = value
                continue
            powers[name] -= 1
            beside[tuple((k, p) for k, p in sorted(powers.items()) if p)] = value
        return Sum.of(without), Sum.of(beside)

    def symbols(self) -> set[str]:
        return {name for product, _ in self.terms for name, _ in product}

    def value(self, values: Mapping[str, float]) -> float:
        return math.fsum(
            float(factor) * math.prod(values[name] ** power for name, power in product)
            for product, factor in self.terms
        )


def _multiply(one: Product, two: Product) -> Product:
    powers = dict(one)
    for name, power in two:
        powers[name] = powers.get(name, 0) + power
    return tuple(sorted((name, power) for name, power in powers.items() if power))


@dataclass(frozen=True, slots=True)
class Ratio:
    """One sum over another, tidied."""

    above: Sum
    below: Sum

    def value(self, values: Mapping[str, float]) -> float:
        return self.above.value(values) / self.below.value(values)

    def symbols(self) -> set[str]:
        return self.above.symbols() | self.below.symbols()

    def __neg__(self) -> Ratio:
        return Ratio(-self.above, self.below)


def ratio(above: Sum, below: Sum) -> Ratio:
    """Cancel every symbol and number the two sums have in common."""
    if not above:
        return Ratio(above, Sum.number(1))
    common = _common(above.terms + below.terms)
    above, below = _without(above, common), _without(below, common)
    scale = _content(below.terms)
    if all(value < 0 for _, value in below.terms):
        scale = -scale
    above, below = above.scaled(1 / scale), below.scaled(1 / scale)
    whole = math.lcm(*(value.denominator for _, value in above.terms))
    if len(below.terms) == 1 and not below.terms[0][0]:
        return Ratio(above, below)
    return Ratio(above.scaled(whole), below.scaled(whole)) if whole < 1000 else Ratio(above, below)


def _common(terms: Iterable[tuple[Product, Fraction]]) -> dict[str, int]:
    shared: dict[str, int] | None = None
    for product, _ in terms:
        powers = dict(product)
        shared = (
            powers
            if shared is None
            else {k: min(p, powers[k]) for k, p in shared.items() if k in powers}
        )
    return shared or {}


def _without(total: Sum, common: Mapping[str, int]) -> Sum:
    left = {}
    for product, value in total.terms:
        powers = {name: power - common.get(name, 0) for name, power in product}
        left[tuple(sorted((k, p) for k, p in powers.items() if p))] = value
    return Sum.of(left)


def _content(terms: Iterable[tuple[Product, Fraction]]) -> Fraction:
    values = [abs(value) for _, value in terms]
    above = math.gcd(*(value.numerator for value in values))
    below = math.lcm(*(value.denominator for value in values))
    return Fraction(above, below)


# ----- Writing --------------------------------------------------------------------------


def _rank(name: str) -> tuple[int, str]:
    """Textbook order: μ m g cos θ."""
    if name.startswith("μ"):
        return 0, name
    if name[0] in "mM":
        return 1, name
    if name == "g":
        return 2, name
    if name.startswith(("sin", "cos", "tan")):
        return 4, name
    return 3, name


def _product_text(product: Product, *, brackets_follow: bool = False) -> str:
    parts = []
    for name, power in sorted(product, key=lambda item: _rank(item[0])):
        if power == 1:
            parts.append(name)
        elif name.startswith(("sin", "cos", "tan")):
            parts.append(f"{name[:3]}{_POWERS.get(power, f'^{power}')}{name[3:]}")
        else:
            parts.append(f"{name}{_POWERS.get(power, f'^{power}')}")
    return " ".join(parts)


_POWERS = {2: "²", 3: "³"}


def _number_text(value: Fraction) -> str:
    if value.denominator == 1:
        return str(value.numerator)
    decimal = f"{float(value):.6g}"
    if Fraction(decimal) == value and value.denominator > 12:
        return decimal
    if Fraction(decimal) == value and value.denominator in (2, 4, 5, 10) and "e" not in decimal:
        return decimal
    if value.denominator <= 12:
        return f"{value.numerator}/{value.denominator}"
    return number(float(value))


def sum_text(total: Sum) -> str:
    """``μ m g cos θ + F``, with a common factor in front of a bracket."""
    if not total:
        return "0"
    common = _common(total.terms)
    if common and len(total.terms) > 1:
        inner, number_of = _without(total, common), _content(total.terms)
        front = _product_text(tuple(common.items()))
        if number_of > 1 and number_of.denominator == 1:
            inner = inner.scaled(1 / number_of)
            front = f"{number_of.numerator}{front}"
        return f"{front}({_plain_sum(inner)})"
    return _plain_sum(total)


def _ordered(total: Sum) -> list[tuple[Product, Fraction]]:
    """The terms as they are written, the short ones first: ``sin θ + μ cos θ``.

    Symbols and numbers both use this order, so that each number stands under its term. What the
    terms share does not count, because it may stand in front of a bracket.
    """
    common = _common(total.terms)

    def place(term: tuple[Product, Fraction]) -> tuple[bool, int, list[tuple[int, str]]]:
        own = [name for name, power in term[0] if power > common.get(name, 0)]
        return term[1] < 0, len(own), sorted(_rank(name) for name in own)

    return sorted(total.terms, key=place)


def _plain_sum(total: Sum) -> str:
    text = ""
    for product, value in _ordered(total):
        size = abs(value)
        shown = _product_text(product)
        if not shown:
            shown = _number_text(size)
        elif size != 1:
            front = _number_text(size)
            shown = f"{front}{'' if front.isdigit() else ' '}{shown}"
        if text:
            text += " − " if value < 0 else " + "
        elif value < 0:
            text = "−"
        text += shown
    return text


def ratio_text(found: Ratio) -> str:
    below = found.below
    if len(below.terms) == 1 and not below.terms[0][0]:
        size = below.terms[0][1]
        whole = math.lcm(*(value.denominator for _, value in found.above.terms), 1)
        if size == 1 and whole != 1 and whole <= 24:
            return fraction(sum_text(found.above.scaled(whole)), str(whole))
        if size == 1:
            return sum_text(found.above)
    return fraction(sum_text(found.above), sum_text(below))


def with_numbers(total: Sum, values: Mapping[str, float], digits: int | None = None) -> str:
    """The same sum with every product worked out: ``24.5 + 8.487``."""
    text = ""
    for product, factor in _ordered(total):
        size = float(factor) * math.prod(values[name] ** power for name, power in product)
        if text:
            text += " − " if size < 0 else " + "
        elif size < 0:
            text = "−"
        text += number(abs(size), digits)
    return text or "0"


def ratio_with_numbers(found: Ratio, values: Mapping[str, float]) -> str:
    above = with_numbers(found.above, values)
    if len(found.below.terms) == 1 and not found.below.terms[0][0]:
        size = found.below.terms[0][1]
        return above if size == 1 else fraction(above, _number_text(size))
    return fraction(above, with_numbers(found.below, values))
