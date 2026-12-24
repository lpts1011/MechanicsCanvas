"""The forces on a row of blocks, written with symbols.

This is the same physics as ``solver/chain.py``, but kept as letters, so that an answer can be
shown as a formula and an unknown value can be isolated. Each result is compared with the
numerical solver before it is used.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from mechanicscanvas.domain.problem import Force, Place, Problem, Slot, climb, forward_sign
from mechanicscanvas.domain.values import Letter
from mechanicscanvas.formatting import number
from mechanicscanvas.solver.forces import drag_symbol, force_symbols, symbol

from .algebra import Ratio, Sum, ratio

ZERO = Sum()


def subscripted(problem: Problem, letter: str, index: int) -> str:
    return symbol(problem, letter, index)


def friction_symbol(problem: Problem, index: int) -> str:
    """The unknown coefficient: ``μ``, or ``μ_B`` when another block is rough too."""
    others = any(block.static for n, block in enumerate(problem.blocks) if n != index)
    return symbol(problem, "μ", index) if others else "μ"


@dataclass(slots=True)
class Equations:
    """Symbols for one problem, with the values that are known."""

    problem: Problem
    values: dict[str, float] = field(default_factory=dict)
    #: Letters the question left open, with a sample value each.
    samples: dict[str, float] = field(default_factory=dict)

    @property
    def everything(self) -> dict[str, float]:
        return self.values | self.samples

    def _known(self, name: str, value: float) -> Sum:
        self.values[name] = float(value)
        return Sum.symbol(name)

    def _size(self, name: str, value: float, slot: Slot) -> Sum:
        """A value as a symbol: its own letter if it was typed as one, otherwise ``name``."""
        if self.problem.unknown == slot:
            return Sum.symbol(name)
        if isinstance(value, Letter):
            self.samples[value.name] = value.unit
            return Sum.symbol(value.name).scaled(value.factor)
        return self._known(name, value)

    @property
    def g(self) -> Sum:
        return self._known("g", self.problem.g)

    def mass(self, index: int) -> Sum:
        block = self.problem.blocks[index]
        return self._size(symbol(self.problem, "m", index), block.mass, Slot("mass", index))

    def _turn(self, function: str, angle: float, slot: Slot, letter: str) -> Sum:
        if self.problem.unknown == slot:
            return Sum.symbol(f"{function} {letter}")
        work = math.sin if function == "sin" else math.cos
        if isinstance(angle, Letter):
            name = f"{function} {angle.text}"
            self.samples[name] = work(math.radians(float(angle)))
            return Sum.symbol(name)
        if not angle:
            return ZERO if function == "sin" else Sum.number(1)
        shown = f"{number(abs(angle))}°"
        return self._known(f"{function} {shown}", work(math.radians(abs(angle))))

    def slope(self, function: str, index: int) -> Sum:
        block = self.problem.blocks[index]
        return self._turn(function, block.angle, Slot("angle", index), "θ")

    def _applied(self, index: int, number_of: int) -> tuple[Sum, Sum]:
        """One applied force: (forwards, away from the surface)."""
        problem = self.problem
        block = problem.blocks[index]
        force: Force = block.forces[number_of]
        size = self._size(
            force_symbols(problem, index)[number_of], force.size, Slot("force", index, number_of)
        )
        slot = Slot("tilt", index, number_of)
        if block.place is Place.SLOPE and force.direction == "horizontal":
            uphill = forward_sign(problem, index, "up")
            return (
                (size * self.slope("cos", index)).scaled(uphill),
                -(size * self.slope("sin", index)),
            )
        across = size * self._turn("sin", force.angle, slot, "φ")
        along = size * self._turn("cos", force.angle, slot, "φ")
        below = force.angle < 0
        if force.direction == "into":
            up = forward_sign(problem, index, "up")
            return across.scaled(-up if below else up), -along
        if block.place is Place.FLOOR and force.direction in ("up", "down"):
            return ZERO, size if force.direction == "up" else -size
        sign = forward_sign(problem, index, force.direction)
        return along.scaled(sign), -across if below else across

    def weight_along(self, index: int) -> Sum:
        block = self.problem.blocks[index]
        if block.place is Place.FLOOR:
            return ZERO
        weight = self.mass(index) * self.g
        if block.place is Place.SLOPE:
            weight = weight * self.slope("sin", index)
        return -weight if climb(self.problem, index) > 0 else weight

    def normal(self, index: int) -> Sum:
        block = self.problem.blocks[index]
        if block.place is Place.HANGING:
            return ZERO
        total = ZERO
        if block.place is not Place.WALL:
            total = self.mass(index) * self.g
            if block.place is Place.SLOPE:
                total = total * self.slope("cos", index)
        for n in range(len(block.forces)):
            total = total - self._applied(index, n)[1]
        return total

    def spring(self, index: int) -> Sum:
        tie = self.problem.tie
        if tie is None or tie.stiffness is None or not tie.stretch:
            return ZERO
        end = 0 if self.problem.start is not None else len(self.problem.blocks) - 1
        if index != end:
            return ZERO
        k = self.stiffness()
        pull = k * self._known("x", abs(tie.stretch))
        inwards = -1 if self.problem.start is not None else 1
        return pull.scaled(inwards if tie.stretch > 0 else -inwards)

    def speed(self, index: int) -> Sum:
        block = self.problem.blocks[index]
        return self._size("v", block.speed, Slot("speed", index))

    def stiffness(self) -> Sum:
        tie = self.problem.tie
        assert tie is not None and tie.stiffness is not None
        return self._size("k", tie.stiffness, Slot("stiffness"))

    def drive(self, index: int) -> Sum:
        """Everything along the motion except friction, resistance and the links."""
        total = self.weight_along(index) + self.spring(index)
        for n in range(len(self.problem.blocks[index].forces)):
            total = total + self._applied(index, n)[0]
        return total

    def terms(self, index: int) -> list[Sum]:
        """The same, one force at a time."""
        found = [self.weight_along(index)]
        found += [self._applied(index, n)[0] for n in range(len(self.problem.blocks[index].forces))]
        return [term for term in (*found, self.spring(index)) if term]

    def coefficient(self, index: int, *, sliding: bool) -> Sum:
        block = self.problem.blocks[index]
        value = block.kinetic if sliding else block.static
        if self.problem.unknown == Slot("friction", index):
            return Sum.symbol(friction_symbol(self.problem, index))
        if not value:
            return ZERO
        name = "μ" if block.static == block.kinetic else ("μk" if sliding else "μs")
        others = {
            (b.static, b.kinetic)
            for b in self.problem.blocks
            if b.static and (b.static, b.kinetic) != (block.static, block.kinetic)
        }
        unknown = self.problem.unknown
        if others or (unknown is not None and unknown.kind == "friction"):
            name = symbol(self.problem, name, index)
        return self._size(name, value, Slot("friction", index))

    def drags(self, index: int) -> Sum:
        total = ZERO
        for n, drag in enumerate(self.problem.blocks[index].drags):
            name = drag_symbol(self.problem, index, n)
            total = total + self._size(name, drag.size, Slot("drag", index, n))
        return total

    def friction(self, index: int, *, sliding: bool) -> Sum:
        """The size of friction when it is as large as it can be."""
        return self.coefficient(index, sliding=sliding) * self.normal(index)

    def opposing(self, index: int, *, sliding: bool = True) -> Sum:
        return self.friction(index, sliding=sliding) + self.drags(index)

    def total(self, members: range, direction: int, *, sliding: bool = True) -> Sum:
        """The forward force on blocks that slide as one."""
        total = ZERO
        for index in members:
            total = total + self.drive(index)
            if direction:
                total = total - self.opposing(index, sliding=sliding).scaled(direction)
        return total

    def total_mass(self, members: range) -> Sum:
        total = ZERO
        for index in members:
            total = total + self.mass(index)
        return total

    def acceleration(self, members: range, direction: int) -> Ratio:
        return ratio(self.total(members, direction), self.total_mass(members))

    def link(self, members: range, direction: int, after: int) -> Ratio:
        """The pull in the link after block ``after`` when ``members`` slide as one."""
        before = range(members.start, after + 1)
        whole, mass = self.total(members, direction), self.total_mass(members)
        need = self.total_mass(before) * whole - self.total(before, direction) * mass
        return ratio(need, mass)
