"""Situations that are not blocks in a row: each has its own few numbers.

``None`` stands for a value that is not known. Solving is in ``study/special_worked.py``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .problem import DEFAULT_G, Block, Place, ProblemError


@dataclass(frozen=True, slots=True)
class Lift:
    """Someone or something standing in a lift."""

    mass: float | None
    #: Upward acceleration of the lift (negative: downwards), if known.
    acceleration: float | None = None
    #: Force from the floor, or the reading of scales.
    normal: float | None = None
    #: The lift itself and its cable, when the question involves them.
    lift_mass: float | None = None
    tension: float | None = None
    g: float = DEFAULT_G
    find: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Carried:
    """A box on the bed of a lorry, or against the front of a cart, that accelerates forwards."""

    mass: float | None
    place: str  # "bed" or "front"
    static: float | None
    kinetic: float | None = None
    acceleration: float | None = None
    #: Speed from which the lorry brakes, when the question is about its stopping distance.
    speed: float | None = None
    g: float = DEFAULT_G
    find: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Stack:
    """One block on top of another, with friction between them and perhaps with the floor."""

    top: float
    bottom: float
    #: Friction between the blocks, then between the lower block and the floor.
    static: float | None
    kinetic: float | None
    floor_static: float = 0.0
    floor_kinetic: float = 0.0
    #: Horizontal pull; None asks for the largest one without slipping.
    force: float | None = None
    on: str = "bottom"  # or "top"
    #: The upper block is tied back to a wall by a level cord.
    tied: bool = False
    #: The lower block is pulled along at constant speed.
    steady: bool = False
    g: float = DEFAULT_G
    find: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Pull:
    """One force at a point. ``angle`` is in degrees, anticlockwise from "to the right"."""

    name: str
    kind: str  # "rope" or "force"
    size: float | None
    angle: float | None


@dataclass(frozen=True, slots=True)
class Knot:
    """Forces that meet at a point: ropes holding something up, or forces to be added.

    When ``free`` they need not balance: the question is about their resultant, seen from above
    or without the weight.
    """

    mass: float | None
    pulls: tuple[Pull, ...]
    free: bool = False
    g: float = DEFAULT_G
    find: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Movable:
    """A load on a movable pulley: two parts of one rope hold it up.

    The free end is either pulled with a force or tied to a block over a fixed pulley.
    """

    load: float
    other: Block | None = None
    force: float | None = None
    #: Upward acceleration of the load, if that is given (0 at a steady speed).
    acceleration: float | None = None
    g: float = DEFAULT_G
    find: tuple[str, ...] = ()


type Special = Lift | Carried | Stack | Knot | Movable


def _more_than_zero(value: float | None, what: str) -> None:
    if value is not None and not (math.isfinite(value) and 0 < value < 1e12):
        raise ProblemError(f"{what} must be more than 0.")


def _friction(static: float | None, kinetic: float | None, where: str) -> None:
    if static is not None and static < 0:
        raise ProblemError(f"The friction {where} cannot be negative.")
    if static is not None and kinetic is not None and not 0 <= kinetic <= static:
        raise ProblemError(f"The friction {where}: μk cannot be more than μs.")


def check_special(case: Special) -> Special:
    _more_than_zero(case.g, "g")
    if isinstance(case, Lift):
        _more_than_zero(case.mass, "The mass in the lift")
        _more_than_zero(case.lift_mass, "The mass of the lift")
        _more_than_zero(case.tension, "The tension")
        if case.normal is not None and case.normal < 0:
            raise ProblemError("The force from the floor cannot be negative.")
        if case.acceleration is not None and case.acceleration < -case.g:
            raise ProblemError("A lift falling faster than g would leave its passenger behind.")
        known = sum(v is not None for v in (case.mass, case.acceleration, case.normal))
        cable = case.tension is not None and case.lift_mass is not None and case.mass is not None
        if known < 2 and not cable:
            raise ProblemError(
                "For a lift, give two of: the mass, its acceleration, the force from the floor."
            )
    elif isinstance(case, Carried):
        _more_than_zero(case.mass, "The mass of the box")
        _more_than_zero(case.acceleration, "The acceleration")
        _more_than_zero(case.speed, "The speed")
        _friction(case.static, case.kinetic, "of the box")
        if case.static is None and case.acceleration is None:
            raise ProblemError("Give the friction, the acceleration, or both.")
    elif isinstance(case, Stack):
        _more_than_zero(case.top, "The mass of the upper block")
        _more_than_zero(case.bottom, "The mass of the lower block")
        _more_than_zero(case.force, "The force")
        _friction(case.static, case.kinetic, "between the blocks")
        _friction(case.floor_static, case.floor_kinetic, "with the floor")
        if case.static is None:
            raise ProblemError("Give the friction between the two blocks, such as μ = 0.4.")
        if case.tied and not (case.steady or case.force is not None):
            raise ProblemError("Say how the lower block is pulled: F = 60 N, or constant speed.")
    elif isinstance(case, Knot):
        _more_than_zero(case.mass, "The mass")
        unknown = sum((p.size is None) + (p.angle is None) for p in case.pulls)
        for pull in case.pulls:
            _more_than_zero(pull.size, f"The size of {pull.name}")
        if not case.pulls:
            raise ProblemError("Say what holds it: rope 40° left, rope 40° right.")
        if case.free:
            if unknown:
                raise ProblemError(
                    "Give the size and direction of every force that is to be added."
                )
            return case
        if unknown != 2:
            raise ProblemError(
                "Forces that balance at a point settle exactly two unknown values, and this has "
                f"{unknown}. Leave two of the sizes or angles out."
            )
    else:
        _more_than_zero(case.load, "The load")
        _more_than_zero(case.force, "The force")
        if case.other is not None and case.other.place is Place.WALL:
            raise ProblemError("The other block has to be on the floor, on a slope or hanging.")
        if case.other is None and case.force is None and case.acceleration is None:
            raise ProblemError("Give the pull, or how the load moves: constant speed.")
    return case
