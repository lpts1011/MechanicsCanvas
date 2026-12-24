"""What a solved problem consists of, whatever kind of problem it was."""

from __future__ import annotations

from dataclasses import dataclass, replace

from mechanicscanvas.solver.forces import Arrow
from mechanicscanvas.solver.motion import Motion

from .notation import Case


@dataclass(frozen=True, slots=True)
class Step:
    title: str
    #: Lines of working. ``⟦a|b⟧`` is a fraction and ``f_A`` a subscript.
    lines: tuple[str, ...]
    #: Bodies to outline in the picture while this step is read.
    blocks: tuple[int, ...] = ()
    #: A question or nudge that helps to do the step oneself.
    hint: str = ""
    #: What kind of step it is: forces, normal, rest, newton, tension, motion...
    kind: str = ""


@dataclass(frozen=True, slots=True)
class Answer:
    key: str
    name: str
    symbol: str
    #: The answer as text, rounded for handing in, with its unit.
    text: str
    #: The unrounded size, or None when the answer is a formula or a range.
    value: float | None = None
    unit: str = ""
    #: Which way, or anything else that belongs to the answer.
    detail: str = ""
    asked: bool = False


@dataclass(frozen=True, slots=True)
class Body:
    """One free body: what a free-body diagram shows."""

    name: str
    caption: str
    arrows: tuple[Arrow, ...]
    #: Degrees by which its surface rises to the right; None if it touches none.
    tilt: float | None
    #: Its acceleration, to the right and up.
    acceleration: tuple[float, float] = (0.0, 0.0)
    #: "block" or "point".
    shape: str = "block"
    #: Its mass in kilograms, when it is known.
    mass: float | None = None


@dataclass(frozen=True, slots=True)
class FrictionCheck:
    """What friction would have to supply for everything to stay at rest, and its limit."""

    needed: float
    available: float
    holds: bool


@dataclass(frozen=True, slots=True)
class BlockRow:
    name: str
    mass: str
    normal: str
    friction: str
    acceleration: str
    moves: str


@dataclass(frozen=True, slots=True)
class LinkRow:
    """What one rope, contact or spring carries."""

    name: str
    value: str


@dataclass(frozen=True, slots=True)
class Solution:
    case: Case
    #: The case with every unknown filled in, as it is drawn.
    solved: Case
    #: The outcome in one line.
    headline: str
    answers: tuple[Answer, ...]
    steps: tuple[Step, ...]
    bodies: tuple[Body, ...]
    rows: tuple[BlockRow, ...] = ()
    links: tuple[LinkRow, ...] = ()
    friction: FrictionCheck | None = None
    motion: Motion | None = None
    #: Whether sizes are formulas, so the diagram shows letters instead of numbers.
    in_letters: bool = False
    #: ``m_B = 1.72 kg``: the one value that is drawn, when many are possible.
    example: str = ""

    @property
    def asked(self) -> tuple[Answer, ...]:
        return tuple(answer for answer in self.answers if answer.asked)


def mark_asked(
    answers: list[Answer], find: tuple[str, ...], usual: tuple[str, ...]
) -> list[Answer]:
    """Put what was asked for first. Without a request, the usual results are."""
    wanted = [key for key in find if any(answer.key == key for answer in answers)]
    keys = wanted or [key for key in usual if any(answer.key == key for answer in answers)]
    chosen = [replace(a, asked=True) for key in keys for a in answers if a.key == key]
    return chosen + [a for a in answers if a.key not in keys]
