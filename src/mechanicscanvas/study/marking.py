"""Mark a student's own work: their free-body diagram and their answers.

A mark says why, in the terms of this very problem, and leaves the rest to the student: a
missing force is hinted at with a question, and a wrong answer is compared with what the usual
mistakes would have given. Those wrong answers are worked out from the problem itself, so a
diagnosis is only made when the numbers really match.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field, replace

from mechanicscanvas.domain.problem import (
    Block,
    Force,
    Given,
    Place,
    Problem,
    ProblemError,
    heading_name,
    start_direction,
)
from mechanicscanvas.domain.special import Carried, Knot, Lift, Movable, Pull, Stack
from mechanicscanvas.formatting import exact
from mechanicscanvas.solver.forces import Arrow, normal_force, symbol, unit

from .notation import Case, clean
from .solution import Answer, Body, Solution, Step

#: How far off a drawn arrow may be, in degrees.
_TOLERANCE = 12.0
_TINY = 1e-6
#: A wrong answer is only explained if the mistake gives that number, to the figures typed or
#: to within this part of it.
_CLOSE = 0.002
#: How far a right method may drift through rounding on the way.
_DRIFT = 0.02


@dataclass(frozen=True, slots=True)
class Mark:
    """What to say about one arrow, or about one that is missing (``index`` is None)."""

    ok: bool
    text: str
    #: Which of the student's arrows this is about.
    index: int | None = None
    #: The kind of force it is about, for a missing one only when it is given away.
    kind: str = ""


@dataclass(frozen=True, slots=True)
class Marked:
    marks: tuple[Mark, ...]
    complete: bool


@dataclass(frozen=True, slots=True)
class AnswerMark:
    ok: bool
    text: str


# ----- The free-body diagram ----------------------------------------------------------------


@dataclass(slots=True)
class _Need:
    """A force that belongs in the diagram."""

    arrow: Arrow
    angle: float
    #: It may be left out: it is zero, or could be.
    optional: bool = False
    #: It may also point the other way.
    either: bool = False

    @property
    def kind(self) -> str:
        return self.arrow.kind

    def off(self, angle: float) -> float:
        """Degrees between this force and an arrow drawn at ``angle``."""
        away = _turn(self.angle, angle)
        return min(away, 180.0 - away) if self.either else away


def _turn(one: float, other: float) -> float:
    return abs((one - other + 180.0) % 360.0 - 180.0)


def _capital(text: str) -> str:
    return text[:1].upper() + text[1:]


@dataclass(slots=True)
class _Diagram:
    """One body of a solved problem, and what can be said about its forces."""

    solution: Solution
    body: Body
    index: int = field(init=False)
    needs: list[_Need] = field(init=False)

    def __post_init__(self) -> None:
        bodies = self.solution.bodies
        self.index = next(
            (n for n, body in enumerate(bodies) if body is self.body), bodies.index(self.body)
        )
        self.needs = self._find_needs()

    # ----- The problem behind the body -----

    @property
    def case(self) -> Case:
        return self.solution.solved

    @property
    def row(self) -> Problem | None:
        case = self.case
        return case if isinstance(case, Problem) else None

    @property
    def block(self) -> Block | None:
        """The block this is, where the body is one."""
        case = self.case
        if isinstance(case, Problem):
            return case.blocks[self.index]
        if isinstance(case, Movable) and self.index == 0:
            return case.other
        return None

    @property
    def who(self) -> str:
        if self.row is not None:
            return "the block" if len(self.row.blocks) == 1 else self.body.name
        if isinstance(self.case, Movable) and self.block is not None:
            return self.body.name
        return f"the {self.body.name}"

    @property
    def moves(self) -> bool:
        started = self.row is not None and bool(start_direction(self.row))
        return started or any(abs(part) > _TINY for part in self.body.acceleration)

    @property
    def surface(self) -> str:
        """What the body rests on or leans against, in one word."""
        case, block = self.case, self.block
        if isinstance(case, Lift):
            return "floor of the lift"
        if isinstance(case, Carried):
            return "front of the cart" if case.place == "front" else "bed of the lorry"
        if isinstance(case, Stack):
            return "lower block" if self.index == 0 else "floor"
        places = {Place.SLOPE: "slope", Place.WALL: "wall"}
        return places.get(block.place, "floor") if block is not None else "surface"

    def way(self, angle: float) -> str:
        """A direction in words, along this body's surface."""
        turned = angle % 360.0
        tilt = self.body.tilt
        if tilt is not None and 0.0 < abs(tilt) < 90.0:
            up = tilt if tilt > 0 else 180.0 + tilt
            if _turn(turned, up) < 1.0:
                return "up the slope"
            if _turn(turned, up + 180.0) < 1.0:
                return "down the slope"
        words = {0.0: "to the right", 90.0: "upwards", 180.0: "to the left", 270.0: "downwards"}
        near = min(words, key=lambda at: _turn(turned, at))
        if _turn(turned, near) < 1.0:
            return words[near]
        side = "right" if turned < 90.0 or turned > 270.0 else "left"
        level = min(_turn(turned, 0.0), _turn(turned, 180.0))
        return f"to the {side}, {exact(round(level))}° {'above' if turned < 180 else 'below'} level"

    # ----- What has to be drawn -----

    def _find_needs(self) -> list[_Need]:
        arrows = self.body.arrows
        tiny = _TINY * (1.0 + sum(arrow.size for arrow in arrows))
        found = []
        for arrow in arrows:
            low, high = arrow.span or (0.0, 0.0)
            both = arrow.kind == "friction" and low < -tiny and high > tiny
            if arrow.size > tiny:
                angle = math.degrees(math.atan2(arrow.y, arrow.x)) % 360.0
                found.append(_Need(arrow, angle, either=both or self._undecided(arrow)))
            elif arrow.span is not None:
                found.append(_Need(arrow, self.body.tilt or 0.0, optional=True, either=True))
        kinds = {need.kind for need in found}
        block = self.block
        if block is not None and block.static and "friction" not in kinds and self._range:
            # The picture shows the middle of the range, where friction happens to be zero.
            still = Arrow("friction", "f", 0.0, 0.0)
            found.append(_Need(still, self.body.tilt or 0.0, optional=True, either=True))
        if block is not None and block.static and block.drags and "drag" not in kinds:
            # At rest nothing tells friction and resistance apart: one arrow or two are both right.
            for need in [n for n in found if n.kind == "friction"]:
                extra = replace(need.arrow, kind="drag")
                found.append(_Need(extra, need.angle, optional=True, either=need.either))
        return found

    def _undecided(self, arrow: Arrow) -> bool:
        return arrow.kind == "friction" and self._range

    @property
    def _range(self) -> bool:
        """Whether the question asks for every value that keeps things at rest."""
        case = self.solution.case
        if not isinstance(case, Problem) or case.unknown is None or self.solution.in_letters:
            return False
        first = next((a for a in self.solution.answers if a.asked), None)
        return first is not None and first.value is None and not self.moves

    # ----- Why each force points as it does -----

    def why(self, need: _Need) -> str:
        """One sentence that explains the direction of a force."""
        reasons = {
            "weight": self._why_weight,
            "normal": self._why_normal,
            "friction": self._why_friction,
            "drag": self._why_drag,
            "tension": self._why_tension,
            "push": self._why_push,
            "spring": self._why_spring,
            "applied": self._why_applied,
        }
        return reasons[need.kind](need)

    def _why_weight(self, need: _Need) -> str:
        if self.body.shape == "point":
            return "The load pulls straight down with its weight."
        extra = ", also on a slope" if self._sloping else ""
        return f"The weight always points straight down{extra}."

    @property
    def _sloping(self) -> bool:
        return self.body.tilt is not None and 0.0 < abs(self.body.tilt) < 90.0

    def _why_normal(self, need: _Need) -> str:
        if self._pressed(need):
            above = "upper block" if isinstance(self.case, Stack) else "load"
            return f"The {above} presses on {self.who} from above, so this force points down."
        if self._sloping:
            return (
                "The normal force is at right angles to the slope, away from it. "
                "On a slope that is not straight up."
            )
        if self.body.tilt is not None and abs(self.body.tilt) == 90.0:
            return (
                f"The {self.surface} is upright, so the normal force is level: it pushes "
                f"{self.who} straight away from it."
            )
        return f"The {self.surface} pushes at right angles to itself, away from it: that is straight up."

    def _pressed(self, need: _Need) -> bool:
        """Whether a normal force comes from something that lies on top."""
        return need.arrow.y < 0 and not self._sloping and abs(need.arrow.x) < abs(need.arrow.y)

    def _why_friction(self, need: _Need) -> str:
        way, back = self.way(need.angle), self.way(need.angle + 180.0)
        who, case = self.who, self.case
        if need.either:
            return (
                f"Friction could point either way here, {way} or {back}: it answers whichever way "
                f"{who} would slip."
            )
        if isinstance(case, Carried):
            if case.place == "front":
                return "Without friction the box would slide down, so friction points up."
            return (
                "Without friction the lorry would drive away from under the box, so friction pushes "
                "the box forwards."
            )
        if isinstance(case, Stack):
            return self._why_stack(need, way, back)
        if self.row is not None and start_direction(self.row):
            return f"{_capital(who)} is moving {back}, so friction points {way}."
        if self.moves:
            return f"The other forces make {who} slide {back}, so friction points {way}."
        return f"Without friction {who} would slide {back}, so friction points {way}."

    def _why_stack(self, need: _Need, way: str, back: str) -> str:
        case = self.case
        assert isinstance(case, Stack)
        if need.arrow.symbol.endswith("2"):
            return (
                f"The lower block slides, or would slide, {back} over the floor, so the floor's "
                f"friction points {way}."
            )
        upper = self.index == 0
        if case.on == "top":
            return (
                f"The pull would make the upper block slide {back} over the lower one, so friction "
                f"holds it back: it points {way}."
                if upper
                else f"The upper block drags the lower one along with it, so this friction points {way}."
            )
        return (
            f"The lower block slides, or would slide, {way} under the upper one and drags it along, "
            f"so this friction points {way}."
            if upper
            else f"The upper block holds the lower one back, so this friction points {way}."
        )

    def _why_drag(self, need: _Need) -> str:
        back = self.way(need.angle + 180.0)
        verb = "moves" if self.moves else "would move"
        return (
            f"Resistance points against the motion: {self.who} {verb} {back}, so it points "
            f"{self.way(need.angle)}."
        )

    def _why_tension(self, need: _Need) -> str:
        return f"A rope can only pull, so its tension points along the rope, away from {self.who}."

    def _why_push(self, need: _Need) -> str:
        name = self._neighbour(need)
        if self._rod:
            return (
                f"The rod pushes here, so this force points away from {name}, along the rod."
                if name
                else "The rod pushes here, along itself."
            )
        return (
            f"{name} can only push, so this force comes from the side of {name} and points away "
            "from it."
        )

    def _neighbour(self, need: _Need) -> str:
        """The block that pushes: the one behind the arrow."""
        row = self.row
        if row is None:
            return ""
        ux, uy = unit(row, self.index)
        forwards = need.arrow.x * ux + need.arrow.y * uy > 0
        other = self.index - 1 if forwards else self.index + 1
        return row.blocks[other].name if 0 <= other < len(row.blocks) else ""

    @property
    def _rod(self) -> bool:
        """Whether a rod, and not a rope or contact, joins this block to a neighbour."""
        row = self.row
        return row is not None and "rod" in row.joints[max(0, self.index - 1) : self.index + 1]

    def _why_spring(self, need: _Need) -> str:
        return (
            "A stretched spring pulls towards the end it is fixed to; a squashed one pushes away "
            "from it."
        )

    def _why_applied(self, need: _Need) -> str:
        return f"The question gives the direction of this force: {self.way(need.angle)}."

    # ----- One arrow of the student -----

    def right(self, need: _Need) -> str:
        """A short confirmation; for friction, the reason is the interesting part."""
        texts = {
            "weight": "Right: the weight pulls straight down.",
            "tension": "Right: a rope pulls, along itself.",
            "applied": "Right: this is the force from the question.",
            "spring": "Right: this is the force of the spring.",
            "push": "Right: this is the push from the neighbour.",
        }
        if need.kind == "normal":
            if self._pressed(need):
                return f"Right. {self.why(need)}"
            return f"Right: the {self.surface} pushes at right angles to itself."
        return texts.get(need.kind) or f"Right. {self.why(need)}"

    def wrong_way(self, need: _Need, angle: float) -> str:
        """The force belongs there, but it points another way."""
        text = f"There is such a force, but not in this direction. {self.why(need)}"
        if need.kind == "normal" and _turn(need.angle, angle) > 150.0 and not self._pressed(need):
            text = f"A surface can only push, never pull. {self.why(need)}"
        return text

    def stands_for(self, kind: str, need: _Need) -> str:
        """Another fair name for a force that is needed: what to say about it, or nothing."""
        name = need.arrow.symbol.replace("_", "")
        pair = kind, need.kind
        if pair in (("tension", "applied"), ("push", "applied")):
            return f"Right: this is the force {name} that the question gives."
        if pair == ("tension", "weight") and self.body.shape == "point":
            return "Right: the load below pulls straight down with its weight."
        if pair == ("normal", "push") and not self._rod:
            return f"Right: a push between touching blocks is a normal force too. Here it is called {name}."
        if pair == ("push", "normal") and self.row is None and not isinstance(self.case, Movable):
            return f"Right: this push is the normal force {name}."
        if pair == ("tension", "push") and self._rod:
            return "Right direction. The rod pushes here instead of pulling."
        if pair == ("friction", "drag") and self.body.tilt is not None:
            return f"Right: this is the resistance {name} that the question gives."
        if pair == ("drag", "friction"):
            return f"Right: this resistance is the friction {name}."
        return ""

    def extra(self, kind: str) -> str:
        """Why a force does not belong in this diagram."""
        there = any(need.kind == kind for need in self.needs)
        who = self.who
        if kind == "motion":
            return (
                "Leave this one out: motion needs no force. Only things that push or pull give "
                "forces, and m a is what those forces add up to, not one more force."
            )
        if kind == "weight":
            if there:
                return "One weight is enough: the Earth pulls once."
            return f"The weight of {who} is too small to matter here."
        if kind == "normal":
            return self._extra_normal(there)
        if kind == "friction":
            return self._extra_friction(there)
        if kind == "tension":
            return self._extra_tension(there)
        if kind == "push":
            if there:
                return f"You already have the push of every block that touches {who}."
            row = self.row
            if row is not None and "touch" in row.joints:
                return f"No block pushes {who} here: they part, or do not press on each other."
            return f"No other block touches {who}, so nothing pushes it like that."
        if kind == "spring":
            if self.row is not None and self.row.tie is not None and self.row.tie.is_spring:
                if there:
                    return "There is only one spring."
                return f"The spring does not act on {who} here."
            return "There is no spring in this problem."
        if kind == "applied":
            if there:
                return "That is one applied force too many. Count them in the question again."
            return f"The question names no such force on {who}. What would be pushing or pulling?"
        if kind == "drag":
            if there:
                return "You already have the resistance."
            return f"The question gives no air resistance or other drag on {who}."
        return "This is not a force that acts here."

    def _extra_normal(self, there: bool) -> str:
        if there:
            several = sum(need.kind == "normal" for need in self.needs) > 1
            return (
                "That is one normal force too many: each surface that touches it gives one."
                if several
                else f"One surface gives one normal force, and you already have that of the "
                f"{self.surface}."
            )
        if self.body.shape == "point":
            return "No surface touches this point, so there is no normal force."
        if self.body.tilt is None:
            return f"{_capital(self.who)} hangs in the air: no surface touches it, so nothing pushes back."
        return (
            f"{_capital(self.who)} does not press on the {self.surface}, so the normal force is 0."
        )

    def _extra_friction(self, there: bool) -> str:
        if there:
            return "You already have the friction: each rough surface gives one."
        who = self.who
        if self.body.tilt is None:
            return f"{_capital(who)} touches no surface, so nothing can rub against it."
        block, case = self.block, self.case
        rough = block is not None and bool(block.static)
        if isinstance(case, Stack):
            rough = bool(case.static)
        if isinstance(case, Lift):
            return "Nothing pushes the load sideways, so there is no friction."
        if not rough:
            if self.row is not None and any(b.static for b in self.row.blocks):
                return f"The question gives no friction for {who}: only for other blocks."
            return f"The {self.surface} is smooth, so there is no friction."
        return (
            f"The {self.surface} is rough, but nothing tries to make {who} slide, so the "
            "friction is 0."
        )

    def _extra_tension(self, there: bool) -> str:
        if there:
            return "That is one tension too many. Count the ropes that are tied to it."
        row = self.row
        if row is not None:
            tied = row.tie is not None and not row.tie.is_spring
            if tied or any(joint in ("rope", "pulley") for joint in row.joints):
                return f"No rope pulls {self.who} here: it is slack, or tied to other blocks."
        return f"No rope is tied to {self.who}, so nothing can pull it like that."

    # ----- What is missing -----

    def hint(self, need: _Need, again: bool) -> str:
        """A question that leads to a missing force without naming it."""
        if again:
            return {
                "tension": "Count the ropes, or parts of a rope, that pull here. Do you have them all?",
                "normal": f"How many things press on {self.who} or hold it up? Do you have them all?",
                "friction": f"How many rough surfaces does {self.who} rub against?",
                "applied": "How many forces does the question name? Do you have them all?",
            }.get(need.kind, "One more of the same kind acts here. Where does it come from?")
        if need.kind == "normal":
            if self._pressed(need):
                return f"Does anything press down on {self.who} from above?"
            return f"{_capital(self.who)} touches the {self.surface}. What does that do to it?"
        rough = self.surface
        pointed = self.body.shape == "point"
        return {
            "weight": "What hangs from this point, and what does it do?"
            if pointed
            else f"What would make {self.who} fall if everything else were taken away?",
            "friction": f"The {rough} is rough. What does it do when {self.who} slides, or would like to?",
            "tension": f"Is anything pulling on {self.who} through a rope?",
            "push": f"What else touches {self.who}?",
            "spring": f"What does the spring do to {self.who} when it is stretched or squashed?",
            "applied": f"Read the question again: who or what pushes or pulls {self.who}?",
            "drag": f"Does the question name anything that works against the motion of {self.who}?",
        }[need.kind]


def mark_diagram(solution: Solution, body: Body, drawn: Sequence[tuple[str, float]]) -> Marked:
    """``drawn`` holds (kind, direction in degrees anticlockwise from the right)."""
    diagram = _Diagram(solution, body)
    left = list(diagram.needs)
    marks: dict[int, Mark] = {}
    matched: list[str] = []

    def settle(index: int, need: _Need, ok: bool, text: str) -> None:
        # By identity: two parts of one rope give two equal needs.
        left[:] = [other for other in left if other is not need]
        matched.append(need.kind)
        marks[index] = Mark(ok, text, index, drawn[index][0])

    def pairs(alike: bool) -> list[tuple[float, int, _Need]]:
        """Unmarked arrows with unmatched forces of the same (or another) kind, nearest first."""
        found = [
            (need.off(angle), index, need)
            for index, (kind, angle) in enumerate(drawn)
            if index not in marks
            for need in left
            if (need.kind == kind) == alike
        ]
        return sorted(found, key=lambda pair: (pair[2].optional, pair[0], pair[1]))

    def take(alike: bool, near: bool) -> Iterator[tuple[int, _Need]]:
        while True:
            fits = [p for p in pairs(alike) if (p[0] <= _TOLERANCE) == near]
            fits = [p for p in fits if (p[1], id(p[2])) not in skipped]
            if not fits:
                return
            yield fits[0][1], fits[0][2]

    skipped: set[tuple[int, int]] = set()
    for index, need in take(alike=True, near=True):
        settle(index, need, True, diagram.right(need))
    for index, need in take(alike=False, near=True):
        remark = diagram.stands_for(drawn[index][0], need)
        if remark:
            settle(index, need, True, remark)
        else:
            skipped.add((index, id(need)))
    skipped.clear()
    for index, need in take(alike=True, near=False):
        settle(index, need, False, diagram.wrong_way(need, drawn[index][1]))
    for index, need in take(alike=False, near=True):
        if need.optional or drawn[index][0] == "motion":
            skipped.add((index, id(need)))
            continue
        settle(
            index,
            need,
            False,
            "Something does act in this direction, but it has another name. What is it that "
            "pushes or pulls here?",
        )
    for index, (kind, _) in enumerate(drawn):
        if index not in marks:
            marks[index] = Mark(False, diagram.extra(kind), index, kind)
    result = [marks[index] for index in sorted(marks)]
    for need in left:
        if not need.optional:
            result.append(Mark(False, diagram.hint(need, need.kind in matched), None, need.kind))
            matched.append(need.kind)
    return Marked(tuple(result), all(mark.ok for mark in result))


# ----- Reading a typed answer ---------------------------------------------------------------

_SUPERSCRIPTS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻", "0123456789-")
#: How each unit may be written, without spaces and hats, and its size in the answer's unit.
_UNITS: dict[str, dict[str, float]] = {
    "m/s²": {
        "m/s2": 1.0,
        "m/s/s": 1.0,
        "ms-2": 1.0,
        "n/kg": 1.0,
        "cm/s2": 0.01,
        "cms-2": 0.01,
        "mm/s2": 0.001,
        "km/s2": 1000.0,
    },
    "m/s": {
        "m/s": 1.0,
        "ms-1": 1.0,
        "cm/s": 0.01,
        "cms-1": 0.01,
        "km/h": 1 / 3.6,
        "kmh-1": 1 / 3.6,
        "kph": 1 / 3.6,
    },
    "N": {"n": 1.0, "newton": 1.0, "newtons": 1.0, "kgm/s2": 1.0, "kgms-2": 1.0, "kn": 1000.0},
    "kg": {"kg": 1.0, "g": 0.001, "t": 1000.0, "tonnes": 1000.0, "tonne": 1000.0},
    "m": {"m": 1.0, "cm": 0.01, "mm": 0.001, "km": 1000.0, "metres": 1.0, "metre": 1.0},
    "s": {"s": 1.0, "sec": 1.0, "seconds": 1.0, "second": 1.0, "ms": 0.001, "min": 60.0},
    "°": {"°": 1.0, "deg": 1.0, "degrees": 1.0, "degree": 1.0, "rad": 180 / math.pi},
    "N/m": {"n/m": 1.0, "nm-1": 1.0, "n/cm": 100.0, "n/mm": 1000.0, "kn/m": 1000.0},
    "J": {"j": 1.0, "joules": 1.0, "joule": 1.0, "nm": 1.0, "kj": 1000.0},
    "": {},
}
_MEASURED = {
    "m/s²": "An acceleration is measured in m/s²",
    "m/s": "A speed is measured in m/s",
    "N": "A force is measured in newtons, N",
    "kg": "A mass is measured in kilograms, kg",
    "m": "A length is measured in metres, m",
    "s": "A time is measured in seconds, s",
    "°": "This angle is measured in degrees, °",
    "N/m": "A stiffness is measured in N/m",
    "J": "Work is measured in joules, J",
    "": "A coefficient of friction has no unit: it is one force divided by another",
}
_WAYS = r"up(?:wards?)?|down(?:wards?)?|left(?:wards?)?|right(?:wards?)?|forwards?|backwards?"
_FILLER = (
    rf"\b(?:{_WAYS}|uphill|downhill|to|the|of|on|in|at|it|its|is|by|from|into|away|towards?|along|and|"
    r"about|approx(?:imately)?|slopes?|inclined?|planes?|ramps?|hill|walls?|floors?|tables?|surface|"
    r"pulleys?|direction|motion|horizontal(?:ly)?|vertical(?:ly)?|each|both|blocks?|box(?:es)?|load|"
    r"lift|lorry|above|below|point(?:s|ing)?|acting|against|opposite)\b"
)


@dataclass(frozen=True, slots=True)
class _Typed:
    """A typed answer, brought to the unit of the real one."""

    value: float
    #: How many figures were typed.
    figures: int
    unit: str
    #: Whether the unit fits the kind of answer; true if there is none.
    fits: bool
    way: str


def _read(text: str, wanted: str) -> _Typed | None:
    """``a = 160 cm/s² down``: the number, its unit and the direction, if there are any."""
    cleaned = clean(re.sub(r"10([⁻⁰¹²³⁴⁵⁶⁷⁸⁹]+)", r"10^\1", text)).translate(_SUPERSCRIPTS)
    cleaned = re.sub(r"^(?:at least|at most|about|[≥≤<>]=?)\s*", "", cleaned, flags=re.I)
    match = re.fullmatch(
        r"(?:[A-Za-zμθφ]\w*\s*(?:=|≈|~)|[=≈~])?\s*([-+]?)\s*(\d+\.?\d*|\.\d+)"
        r"(?:\s*/\s*(\d+\.?\d*))?(?:e([-+]?\d+)|\s*[x*·]\s*10\s*\^?\s*\(?([-+]?\d+)\)?)?\s*(.*)",
        cleaned,
    )
    if not match:
        return None
    sign, digits, below, short, power, rest = match.groups()
    value = float(digits)
    if below:
        if not float(below):
            return None
        value /= float(below)
    try:
        value *= 10.0 ** int(short or power or 0)
    except OverflowError:
        return None
    figures = 9 if below else max(1, len(digits.replace(".", "").lstrip("0")))
    if "." not in digits and not below:
        # The noughts of 1200 may only show its size.
        figures = max(2, len(digits.strip("0"))) if len(digits) > 1 else figures
    way = re.search(rf"\b(?:({_WAYS})|(up|down)hill)\b", rest, re.I)
    named, factor = _unit(rest, wanted)
    if factor is None and wanted == "" and named == "%":
        factor = 0.01
    value = -value if sign == "-" else value
    return _Typed(
        value * (1.0 if factor is None else factor),
        figures,
        named,
        factor is not None,
        re.sub(r"wards?$|s$", "", (way[1] or way[2]).lower()) if way else "",
    )


def _squeezed(text: str) -> str:
    return re.sub(r"[\s^().·*,;]", "", text).lower()


def _unit(rest: str, wanted: str) -> tuple[str, float | None]:
    """The unit that begins the text after the number, and what it is worth.

    Words about the direction may follow: ``3.2 m/s² down the plane``. The unit is unknown (None)
    only if something is there that is neither a unit nor such words.
    """
    units = _UNITS[wanted]
    words = rest.split()
    for many in range(min(len(words), 6), 0, -1):
        named = _squeezed("".join(words[:many]))
        if named in units:
            return named, units[named]
    left = re.sub(_FILLER, " ", rest, flags=re.I)
    # Names of blocks: "A and B to the right".
    left = re.sub(r"(?<![\w/])[A-F](?![\w/])", " ", left)
    named = _squeezed(left)
    return named, units.get(named) if named else 1.0


def _half_step(value: float, figures: int) -> float:
    """Half a unit in the last of so many significant figures, with a little for rounding."""
    power = math.floor(math.log10(abs(value))) if value else 0
    return 0.5 * math.pow(10.0, power + 1 - figures) * (1 + 1e-9)


def _rounds_to(typed: _Typed, value: float) -> bool:
    """Whether the typed number is this value, rounded to the figures that were typed."""
    figures = max(2, min(typed.figures, 3))
    return abs(abs(typed.value) - abs(value)) <= _half_step(value, figures)


#: Answers with a direction, for which a minus sign can make sense.
_SIGNED = ("m/s²", "m/s", "N", "m")
_NEVER_NEGATIVE = ("N", "T", "C", "R", "s", "height", "W")


def mark_answer(case: Case, solution: Solution, answer: Answer, text: str) -> AnswerMark:
    """Mark a typed answer, and say what probably went wrong if it is not right."""
    if not text.strip():
        return AnswerMark(False, "Type your answer first, such as 1.6 m/s².")
    if answer.value is None:
        return AnswerMark(
            False,
            "This answer is a formula or a range, so it cannot be marked as one number. Compare "
            "yours with the solution.",
        )
    typed = _read(text, answer.unit)
    if typed is None:
        return AnswerMark(False, "That is not a number I can read. Write it like 1.6 or 1.6 m/s².")
    value = float(answer.value)
    checked = _check_size(case, solution, answer, typed)
    if not checked.ok:
        note = "" if typed.fits else f" Also check the unit: {_unit_note(answer.unit)}"
        return AnswerMark(False, checked.text + note)
    if not typed.fits:
        return AnswerMark(
            False, f"The number is right, but the unit is not. {_unit_note(answer.unit)}"
        )
    turned = _wrong_way(answer, typed)
    if turned:
        return AnswerMark(False, turned)
    remarks = [checked.text]
    if typed.value < 0 < value:
        if "pushes" in answer.detail:
            remarks.append("The minus sign means that the rod pushes instead of pulling.")
            return AnswerMark(True, " ".join(remarks))
        if answer.unit not in _SIGNED or answer.key in _NEVER_NEGATIVE:
            return AnswerMark(
                False, f"The size is right, but the {answer.name} cannot be negative here."
            )
        remarks.append(
            "The minus sign is only right if you chose the other direction as positive, so say "
            "which way it points."
        )
    if answer.unit and not typed.unit:
        remarks.append(f"Add the unit: {answer.unit}.")
    return AnswerMark(True, " ".join(remarks))


def _unit_note(unit_of: str) -> str:
    return f"{_MEASURED.get(unit_of, 'Compare it with the question')}."


def _wrong_way(answer: Answer, typed: _Typed) -> str:
    """A direction typed after the number has to be the right one."""
    opposite = {"up": "down", "down": "up", "left": "right", "right": "left"}
    other = opposite.get(typed.way, "")
    said = set(re.findall(r"up|down|left|right", answer.detail))
    if other in said and typed.way not in said:
        return "The size is right, but it points the other way. Which way does it speed up or push?"
    return ""


def _check_size(case: Case, solution: Solution, answer: Answer, typed: _Typed) -> AnswerMark:
    """Compare the number alone, without its sign."""
    assert answer.value is not None
    value, given = abs(float(answer.value)), abs(typed.value)
    if value < 1e-9:
        if given < 0.005:
            return AnswerMark(True, "Right.")
        return AnswerMark(False, _diagnose(case, solution, answer, typed))
    if _rounds_to(typed, value):
        if typed.figures == 1 and abs(given - value) > _half_step(value, 3):
            return AnswerMark(True, "Right, but rounded very roughly: give two or three figures.")
        return AnswerMark(True, "Right.")
    for g in (9.8, 9.81, 10.0):
        if abs(g - case.g) < 1e-9:
            continue
        other = _Slips(replace(case, g=g), solution, answer).result(replace(case, g=g))
        if other and _rounds_to(typed, other):
            return AnswerMark(
                True,
                f"Right for g = {exact(g)} m/s². This problem uses g = {exact(case.g)} m/s², which "
                "gives a slightly different number.",
            )
    alone = _friction_alone(solution, answer)
    if alone and _rounds_to(typed, alone):
        return AnswerMark(True, "Right: that is the friction, without the other resistance.")
    slip = _slip(case, solution, answer, typed) if typed.figures >= 3 else ""
    if slip:
        return AnswerMark(False, slip)
    if abs(given - value) <= min(_half_step(value, 2), _DRIFT * value):
        return AnswerMark(
            True,
            "Right to two figures, but the last ones are off. Perhaps you rounded on the way: keep "
            "one more figure in your working.",
        )
    if typed.figures == 1 and abs(given - value) <= _half_step(value, 1):
        return AnswerMark(
            False, "That could be the right number, but it is rounded too much. Give three figures."
        )
    return AnswerMark(False, _diagnose(case, solution, answer, typed))


def _friction_alone(solution: Solution, answer: Answer) -> float | None:
    """Friction without a resistance that the answer counts with it."""
    if answer.key != "f":
        return None
    for body in solution.bodies:
        kinds = {arrow.kind for arrow in body.arrows}
        if {"friction", "drag"} <= kinds:
            for arrow in body.arrows:
                if arrow.kind == "friction" and arrow.symbol == answer.symbol:
                    return arrow.size
    return None


# ----- What probably went wrong -------------------------------------------------------------

type Slip = tuple[str, float | None]


def _slip(case: Case, solution: Solution, answer: Answer, typed: _Typed) -> str:
    """The usual mistake that gives this number, if there is one."""
    given = abs(typed.value)
    for text, wrong in _Slips(case, solution, answer).all():
        if not wrong or not math.isfinite(wrong):
            continue
        if _rounds_to(typed, wrong) or abs(given - abs(wrong)) <= _CLOSE * abs(wrong):
            return text
    return ""


def _diagnose(case: Case, solution: Solution, answer: Answer, typed: _Typed) -> str:
    """Name the usual mistake that gives this number, or point to the step to check."""
    slip = _slip(case, solution, answer, typed)
    if slip:
        return slip
    given = abs(typed.value)
    value = abs(answer.value or 0.0)
    step = _step_to_check(solution, answer)
    if value < 1e-9:
        return f"Not right. Ask first whether anything moves at all. {step}".rstrip()
    much = "much " if given > 5 * value or given < value / 5 else ""
    size = "large" if given > value else "small"
    return f"Not right: this is {much}too {size}. {step}".rstrip()


def _step_to_check(solution: Solution, answer: Answer) -> str:
    """The step in which this answer is found."""
    wanted = {
        "a": ("newton", "rest", "kinematics"),
        "T": ("tension", "newton"),
        "C": ("tension", "newton"),
        "N": ("normal", "newton"),
        "f": ("rest", "friction", "newton"),
        "R": ("pulley", "newton"),
        "W": ("work",),
        "period": ("period", "motion"),
        "x": ("tension",),
    }.get(answer.key, ("motion", "newton"))
    if answer.key in ("m", "μ", "F", "θ", "φ", "k"):
        wanted = ("newton",)
    if answer.key in ("v", "s", "t", "back", "height"):
        wanted = ("motion", "newton")
    if answer.key == "a" and answer.value == 0.0:
        wanted = ("rest", "newton")
    steps: Sequence[Step] = solution.steps
    for kind in wanted:
        for number, step in enumerate(steps, start=1):
            if step.kind == kind:
                return f"Check step {number}, “{step.title}”."
    return f"Check step 1, “{steps[0].title}”." if steps else ""


def _in_numbers(case: Case) -> Case:
    """Letters replaced by sample values: an answer that is a number does not depend on them."""
    if not isinstance(case, Problem):
        return case
    blocks = tuple(
        replace(
            block,
            mass=float(block.mass),
            angle=float(block.angle),
            static=float(block.static),
            kinetic=float(block.kinetic),
            speed=float(block.speed),
            forces=tuple(
                replace(force, size=float(force.size), angle=float(force.angle))
                for force in block.forces
            ),
            drags=tuple(replace(drag, size=float(drag.size)) for drag in block.drags),
        )
        for block in case.blocks
    )
    return replace(case, blocks=blocks)


class _Slips:
    """What the usual mistakes would have given, worked out from the problem itself.

    Every slip is another problem, solved in the ordinary way: without friction, with the angle
    counted from the other side, with g left out. That keeps each diagnosis honest.
    """

    def __init__(self, case: Case, solution: Solution, answer: Answer) -> None:
        self.case = case
        self.solution = solution
        self.answer = answer
        self.value = abs(answer.value or 0.0)

    def result(self, case: Case) -> float | None:
        """The same answer in another problem."""
        found = self._solve(case)
        # A letter may no longer cancel once something has changed.
        return self._solve(_in_numbers(case)) if found is None else found

    def _solve(self, case: Case) -> float | None:
        from .worked import solve

        try:
            answers = solve(case).answers
        except (ProblemError, ValueError, ArithmeticError, LookupError):
            # The mistake leads to something impossible, so it explains nothing.
            return None
        mine = self.answer
        same = [a for a in answers if a.key == mine.key and a.symbol == mine.symbol]
        named = [a for a in same if a.name == mine.name]
        found = named or same or [a for a in answers if a.key == mine.key]
        # An answer of the same kind for another block is not the same answer.
        if not named and len(found) != 1:
            return None
        value = found[0].value if found else None
        return None if value is None else abs(value)

    def all(self) -> Iterator[Slip]:
        """The most common mistakes first."""
        case = self.case
        if isinstance(case, Problem):
            yield from self._row(case)
        elif isinstance(case, Lift):
            yield from self._lift(case)
        elif isinstance(case, Carried):
            yield from self._carried(case)
        elif isinstance(case, Stack):
            yield from self._stack(case)
        elif isinstance(case, Knot):
            yield from self._knot(case)
        else:
            yield from self._movable(case)
        yield from self._common()

    # ----- Mistakes that fit any problem -----

    def _g_slips(self) -> Iterator[Slip]:
        left_out = (
            "It looks as if g was left out. A mass in kilograms is not a force: the weight is m g."
        )
        yield left_out, self.result(replace(self.case, g=1.0))
        yield (
            "It looks as if g was used twice. If you already have the weight in newtons, do not "
            "multiply by g again.",
            self.result(replace(self.case, g=self.case.g**2)),
        )
        if self.answer.key == "a":
            yield (
                "It looks as if you divided by the weight. In F = m a, m is the mass in kilograms.",
                self.value / self.case.g,
            )
        if self.answer.key == "m":
            yield (
                "That looks like the weight in newtons. The question asks for the mass.",
                self.value * self.case.g,
            )

    def _common(self) -> Iterator[Slip]:
        value, key, of = self.value, self.answer.key, self.answer.unit
        for other in self.solution.answers:
            alike = other.key == key and other.symbol == self.answer.symbol
            if other.value is None or alike and other.name == self.answer.name:
                continue
            if other.unit == of and other.value:
                yield (
                    f"That is the {other.name}. Here the {self.answer.name} is asked.",
                    other.value,
                )
        slip = {
            "N": "Were all masses in kilograms and all lengths in metres?",
            "kg": "Did you mix up grams and kilograms?",
            "m": "Did you mix up centimetres and metres?",
            "m/s²": "Were all masses in kilograms and all lengths in metres?",
        }.get(of, "Check the units you put in.")
        for power in (3, 2, 1):
            for wrong in (value * 10.0**power, value / 10.0**power):
                yield (
                    f"The digits are right, but the size is out by a factor of {10**power}. {slip}",
                    wrong,
                )
        if key in ("v", "back"):
            yield "That looks like v², not v. Take the square root at the end.", value**2
        if key == "s":
            yield "It looks as if the ½ in s = ½ a t² was left out.", 2 * value
        if key == "period":
            yield "It looks as if the 2π was left out.", value / (2 * math.pi)
        if key == "θ":
            yield (
                "That is the angle from the vertical. The angle from the horizontal is asked.",
                90.0 - value,
            )
            yield "That is the angle in radians. Give it in degrees.", math.radians(value)
            slope = math.tan(math.radians(value))
            yield "That is the tangent of the angle. Use tan⁻¹ to get the angle.", slope
            if slope < 1:
                yield (
                    "It looks as if sin⁻¹ was used. Which of sin and tan is f / N here?",
                    math.degrees(math.asin(slope)),
                )
        if key == "μ" and value:
            yield (
                "It looks as if the fraction is upside down: μ is friction divided by the normal force.",
                1 / value,
            )

    # ----- Blocks in a row -----

    def _row(self, case: Problem) -> Iterator[Slip]:
        about_normal = self.answer.key == "N"
        yield from self._resting(case)
        yield from self._friction(case)
        if about_normal:
            yield from self._normals(case)
        yield from self._angles(case)
        if not about_normal:
            yield from self._normals(case)
        yield from self._tensions(case)
        yield from self._masses(case)
        yield from self._g_slips()
        yield from self._journeys(case)
        yield from self._radians(case)

    def _solved(self) -> Problem:
        solved = _in_numbers(self.solution.solved)
        assert isinstance(solved, Problem)
        return solved

    def _friction_on(self, index: int) -> float:
        """The friction that was found on a block, forwards positive."""
        row = self._solved()
        ux, uy = unit(row, index)
        arrows = self.solution.bodies[index].arrows
        return sum(a.x * ux + a.y * uy for a in arrows if a.kind in ("friction", "drag"))

    def _with_forces(self, case: Problem, coefficient: str, turn: float) -> float | None:
        """Friction written as a force of size μN, against (1) or along (−1) its real direction.

        The wrong friction then no longer waits to be needed: it pushes, as it does on paper.
        """
        row = self._solved()
        blocks = []
        for index, block in enumerate(case.blocks):
            drags = sum(float(drag.size) for drag in block.drags)
            try:
                normal = normal_force(row, index)
            except ProblemError:
                return None
            size = float(getattr(row.blocks[index], coefficient)) * normal + drags
            if not size:
                blocks.append(block)
                continue
            sign = turn * (self._friction_on(index) or -1.0)
            way = heading_name(row, index, sign)
            blocks.append(
                replace(
                    block,
                    static=0.0,
                    kinetic=0.0,
                    drags=(),
                    forces=(*block.forces, Force(size, way, 0.0, "f")),
                )
            )
        return self.result(replace(case, blocks=tuple(blocks)))

    @property
    def _still(self) -> bool:
        return not any(any(body.acceleration) for body in self.solution.bodies)

    def _own_block(self) -> int | None:
        """The block that an N or f belongs to, from its symbol."""
        row = self._solved()
        letter = {"N": "N", "f": "f"}.get(self.answer.key)
        if letter is None:
            return None
        found = [i for i in range(len(row.blocks)) if symbol(row, letter, i) == self.answer.symbol]
        return found[0] if found else None

    def _resting(self, case: Problem) -> Iterator[Slip]:
        """Friction taken as μN although less is needed."""
        if not self._still or start_direction(self._solved()) or case.unknown is not None:
            return
        full = (
            "It looks as if friction was taken as μN. That is only its largest value: friction gives "
            "just as much as is needed. First ask how much it takes to keep everything still."
        )
        index = self._own_block()
        row = self._solved()
        for coefficient in ("static", "kinetic"):
            if self.answer.key == "f" and index is not None:
                size = float(getattr(row.blocks[index], coefficient)) * normal_force(row, index)
                yield full, size
            else:
                yield full, self._with_forces(case, coefficient, 1.0)

    def _friction(self, case: Problem) -> Iterator[Slip]:
        smooth = tuple(replace(b, static=0.0, kinetic=0.0) for b in case.blocks)
        rough = any(b.static for b in case.blocks)
        if rough:
            yield (
                "It looks as if friction was left out. The surface is rough, so where does friction "
                "come in?",
                self.result(replace(case, blocks=smooth)),
            )
        if any(b.drags for b in case.blocks):
            free = tuple(replace(b, drags=()) for b in case.blocks)
            yield (
                "It looks as if the resistance was left out. It works against the motion.",
                self.result(replace(case, blocks=free)),
            )
        if rough or any(b.drags for b in case.blocks):
            wrong_way = (
                "It looks as if friction has the wrong direction. It points against the sliding, or "
                "against the way it would slide."
            )
            coefficient = (
                "static" if self._still and not start_direction(self._solved()) else "kinetic"
            )
            yield wrong_way, self._with_forces(case, coefficient, -1.0)
            if case.given is not None and case.given.kind in ("steady", "slipping"):
                turned = {"up": "down", "down": "up", "left": "right", "right": "left"}
                given = replace(case.given, heading=turned[case.given.heading])
                yield wrong_way, self.result(replace(case, given=given))
        if any(b.static != b.kinetic for b in case.blocks):
            still = tuple(replace(b, kinetic=b.static) for b in case.blocks)
            slides = tuple(replace(b, static=b.kinetic) for b in case.blocks)
            yield (
                "It looks as if μs was used. Once it slides, friction is μk N.",
                self.result(replace(case, blocks=still)),
            )
            yield (
                "It looks as if μk was used. As long as it does not slide, μs sets the limit.",
                self.result(replace(case, blocks=slides)),
            )

    def _angles(self, case: Problem) -> Iterator[Slip]:
        swapped = (
            "It looks as if sine and cosine are swapped. Draw the weight and its two parts: which one "
            "lies next to the angle?"
        )
        if any(b.place is Place.SLOPE for b in case.blocks):
            turned = tuple(
                replace(b, angle=90.0 - b.angle) if b.place is Place.SLOPE else b
                for b in case.blocks
            )
            yield swapped, self.result(replace(case, blocks=turned))
        if not any(f.angle for b in case.blocks for f in b.forces):
            return

        def turn(change: str) -> Problem:
            def new(force: Force) -> Force:
                if not force.angle:
                    return force
                angle = float(force.angle)
                kinds = {
                    "swap": math.copysign(90.0 - abs(angle), angle),
                    "flip": -angle,
                    "level": 0.0,
                }
                return replace(force, angle=kinds[change])

            blocks = tuple(replace(b, forces=tuple(new(f) for f in b.forces)) for b in case.blocks)
            return replace(case, blocks=blocks)

        yield (
            "It looks as if sine and cosine are swapped for the slanted force. Which part lies along "
            "the surface?",
            self.result(turn("swap")),
        )
        yield (
            "It looks as if the slanted force changes the normal force the wrong way. Pulling up makes "
            "N smaller; pushing down makes it larger.",
            self.result(turn("flip")),
        )
        yield (
            "It looks as if the whole slanted force was used along the surface. Only a part of it "
            "points that way, and the other part changes N.",
            self.result(turn("level")),
        )

    def _normals(self, case: Problem) -> Iterator[Slip]:
        """N = m g where that is not true."""
        text = (
            "It looks as if N = m g was used. That only holds on level ground when nothing else pulls "
            "up or pushes down. Balance the forces at right angles to the surface."
        )
        row = self._solved()
        index = self._own_block()
        if self.answer.key == "N" and index is not None:
            block = row.blocks[index]
            yield text, block.mass * row.g
            if block.place is Place.SLOPE:
                yield (
                    "That is the part of the weight along the slope. The normal force balances the part "
                    "at right angles to it.",
                    block.mass * row.g * math.sin(math.radians(block.angle)),
                )
            return
        if row.blocks[0].place is Place.WALL and self.answer.key == "F":
            wall = row.blocks[0]
            yield (
                "It looks as if the weight was multiplied by μ. On a wall friction carries the weight, "
                "and friction is μ times the push.",
                wall.static * wall.mass * row.g,
            )
        if self.answer.key == "μ" and case.unknown is not None:
            block, i = row.blocks[case.unknown.block], case.unknown.block
            yield text, self.value * normal_force(row, i) / (block.mass * row.g)
        elif any(b.static for b in case.blocks):
            yield text, self._flat(case, row)
        if any(b.place is Place.SLOPE for b in case.blocks) and (
            case.unknown is None or case.unknown.kind != "mass"
        ):
            level = tuple(
                replace(
                    b,
                    forces=(
                        *b.forces,
                        Force(b.mass * case.g * math.sin(math.radians(b.angle)), "up", 0.0, "W"),
                    ),
                )
                if b.place is Place.SLOPE
                else b
                for b in case.blocks
            )
            yield (
                "It looks as if the part of the weight along the slope, m g sin θ, was left out.",
                self.result(replace(case, blocks=level)),
            )

    def _flat(self, case: Problem, row: Problem) -> float | None:
        """The answer with friction μ m g instead of μ N.

        Scaling μ does it. An unknown force can change N itself, so go round until it settles.
        """
        from .worked import solve

        found: float | None = None
        for _ in range(1 if case.unknown is None else 25):
            blocks = []
            for index, block in enumerate(case.blocks):
                try:
                    normal = normal_force(row, index)
                except ProblemError:
                    return None
                scale = block.mass * case.g / normal if normal else 1.0
                blocks.append(
                    replace(block, static=block.static * scale, kinetic=block.kinetic * scale)
                )
            wrong = replace(case, blocks=tuple(blocks))
            found = self.result(wrong)
            if case.unknown is None or found is None:
                return found
            solved = solve(wrong).solved
            assert isinstance(solved, Problem)
            row = solved
        return found

    def _tensions(self, case: Problem) -> Iterator[Slip]:
        if self.answer.key not in ("T", "C"):
            return
        row = self._solved()
        if not self._still:
            for block in row.blocks:
                if block.place is Place.HANGING:
                    yield (
                        f"That is the weight of {block.name}. The tension would only equal it if "
                        f"{block.name} did not accelerate.",
                        block.mass * row.g,
                    )
        yield from self._without_friction(row)
        for block in row.blocks:
            for force in block.forces:
                yield (
                    f"That is the whole force on {block.name}. Part of it is used to accelerate or hold "
                    f"{block.name} itself, so what is passed on is different.",
                    force.size,
                )

    def _without_friction(self, row: Problem) -> Iterator[Slip]:
        """The tension from an end block whose friction was forgotten."""
        if len(row.blocks) != 2:
            return
        from mechanicscanvas.solver.forces import analyse

        outcome = analyse(row).outcome
        for index, block in enumerate(row.blocks):
            rub = outcome.friction[index]
            if abs(rub) < _TINY:
                continue
            # On the first block the link pulls forwards, on the second backwards.
            size = outcome.tension[1] + (rub if index == 0 else -rub)
            yield (
                f"It looks as if the friction on {block.name} was left out when its forces were added up.",
                abs(size),
            )

    def _masses(self, case: Problem) -> Iterator[Slip]:
        if self.answer.key != "a" or len(case.blocks) < 2:
            return
        row = self._solved()
        whole = self.value * sum(block.mass for block in row.blocks)
        for block in row.blocks:
            yield (
                f"It looks as if only the mass of {block.name} was used in F = m a. Everything that "
                "moves together has to be accelerated.",
                whole / block.mass,
            )

    def _journeys(self, case: Problem) -> Iterator[Slip]:
        """Slips with u, v, s and t."""
        journey = case.journey
        if journey is not None:
            u, v, s, t = journey.start, journey.end, journey.distance, journey.time

            def paced(a: float) -> float | None:
                given = Given("acceleration", journey.block, journey.heading, a)
                return self.result(replace(case, journey=None, given=given))

            if s and u is not None and v is not None:
                yield (
                    "It looks as if v was used where v² belongs: v² = u² + 2 a s.",
                    abs(v - u) / (2 * s) if self.answer.key == "a" else paced((v - u) / (2 * s)),
                )
                a = (v * v - u * u) / s
                yield (
                    "It looks as if the 2 in v² = u² + 2 a s was left out.",
                    abs(a) if self.answer.key == "a" else paced(a),
                )
            if s and t and u is not None and v is None:
                a = (s - u * t) / t**2
                yield (
                    "It looks as if the ½ in s = u t + ½ a t² was left out.",
                    abs(a) if self.answer.key == "a" else paced(a),
                )
        speed = next((float(b.speed) for b in case.blocks if b.speed), 0.0)
        pace = next((x.value for x in self.solution.answers if x.key == "a" and x.value), None)
        if speed and pace and self.answer.key == "s" and "stops" in self.answer.name:
            yield "It looks as if u was used where u² belongs: v² = u² + 2 a s.", speed / (2 * pace)

    def _radians(self, case: Problem) -> Iterator[Slip]:
        """A calculator set to radians, for one block on a slope."""
        block = case.blocks[0]
        if len(case.blocks) > 1 or block.place is not Place.SLOPE or case.unknown is not None:
            return
        text = "Your calculator seems to be set to radians. Set it to degrees."
        weight = block.mass * case.g
        along, press = weight * math.sin(block.angle), weight * math.cos(block.angle)
        if self.answer.key == "N":
            yield text, abs(press)
        if self.answer.key == "f" and self._still:
            yield text, abs(along)
        if self.answer.key == "a" and not block.forces:
            for sign in (1, -1):
                yield text, abs(along + sign * block.kinetic * press) / block.mass

    # ----- Special situations -----

    def _lift(self, case: Lift) -> Iterator[Slip]:
        a, key = case.acceleration, self.answer.key
        if a:
            yield (
                "That is what you would get if the lift did not accelerate. Then the forces balance; "
                "here they do not.",
                self.result(replace(case, acceleration=0.0)),
            )
            yield (
                "It looks as if the acceleration has the wrong sign. Is the total force up or down here?",
                self.result(replace(case, acceleration=-a)),
            )
        if key == "N" and case.mass is not None:
            pace = next(
                (x.value for x in self.solution.answers if x.key == "a" and x.value), abs(a or 0.0)
            )
            yield (
                "That is m a, the total force. The floor also has to carry the weight.",
                case.mass * pace,
            )
        if key == "a" and case.mass is not None:
            if case.normal is not None:
                yield (
                    "It looks as if the weight was left out: the total force is N − m g.",
                    case.normal / case.mass,
                )
            if case.tension is not None and case.lift_mass is not None:
                whole = case.lift_mass + case.mass
                yield (
                    "It looks as if the weight was left out: the total force is T − (M + m) g.",
                    case.tension / whole,
                )
                yield (
                    "It looks as if only the mass of the lift was used. The cable moves the load as well.",
                    abs(case.tension / case.lift_mass - case.g),
                )
        if key == "T" and case.mass is not None and case.lift_mass is not None:
            pull = case.g + (a or 0.0)
            for mass in (case.lift_mass, case.mass):
                yield (
                    "It looks as if only one of the two masses was used. The cable carries the lift and "
                    "its load.",
                    mass * pull,
                )
        yield from self._g_slips()

    def _carried(self, case: Carried) -> Iterator[Slip]:
        friction = self.solution.friction
        if self.answer.key == "f" and friction is not None and friction.holds:
            yield (
                "That is the largest friction there could be, μN. It only gives as much as the box needs.",
                friction.available,
            )
        if case.kinetic is not None and case.static != case.kinetic:
            yield (
                "It looks as if μk was used. As long as the box does not slip, μs sets the limit.",
                self.result(replace(case, static=case.kinetic)),
            )
            yield (
                "It looks as if μs was used. Once the box slips, friction is μk N.",
                self.result(replace(case, kinetic=case.static)),
            )
        other = "front" if case.place == "bed" else "bed"
        yield (
            "It looks as if the two directions are mixed up. Which force carries the weight here, and "
            "which one makes the box speed up?",
            self.result(replace(case, place=other)),
        )
        if self.answer.key == "a" and case.acceleration is not None:
            yield (
                "That is the acceleration of the vehicle. The box slips, so it has its own.",
                case.acceleration,
            )
        if self.answer.key == "a" and case.static is not None:
            yield "It looks as if g was left out: friction is μ N, and N = m g.", case.static
        yield from self._g_slips()

    def _stack(self, case: Stack) -> Iterator[Slip]:
        assert case.static is not None and case.kinetic is not None
        if case.force is not None:
            stuck = replace(case, static=1e6, kinetic=1e6)
            whole = case.force - (case.floor_kinetic * (case.top + case.bottom) * case.g)
            if not case.tied and self.answer.key == "a":
                yield (
                    "That is right only if the blocks move together. Is friction strong enough for that?",
                    self.result(stuck),
                )
                for mass, name in ((case.top, "upper"), (case.bottom, "lower")):
                    yield (
                        f"It looks as if only the {name} mass was used, without the friction from the "
                        "other block.",
                        whole / mass,
                    )
        if self.answer.key == "F":
            hold = case.static * case.top * case.g
            yield (
                "That is the friction between the blocks. The force also has to accelerate or free the "
                "other block.",
                hold,
            )
            yield (
                "It looks as if only one mass was accelerated. Both blocks move with the same "
                "acceleration.",
                case.static * case.g * case.bottom,
            )
            if case.floor_static:
                lower = case.kinetic * case.top * case.g if case.tied else 0.0
                yield (
                    "It looks as if the floor only carries the lower block. It carries the upper one too.",
                    lower + case.floor_kinetic * case.bottom * case.g,
                )
        if case.floor_static:
            smooth = replace(case, floor_static=0.0, floor_kinetic=0.0)
            yield "It looks as if the friction with the floor was left out.", self.result(smooth)
        if case.static != case.kinetic:
            yield (
                "It looks as if μs was used. Once the block slips, friction is μk N.",
                self.result(replace(case, kinetic=case.static)),
            )
            yield (
                "It looks as if μk was used. Until the block slips, μs sets the limit.",
                self.result(replace(case, static=case.kinetic)),
            )
        yield from self._g_slips()

    def _knot(self, case: Knot) -> Iterator[Slip]:
        def lean(pull: Pull) -> Pull:
            if pull.angle is None or pull.angle % 90.0 == 0.0:
                return pull
            quarter = pull.angle // 90.0
            return replace(pull, angle=quarter * 90.0 + 90.0 - pull.angle % 90.0)

        yield (
            "It looks as if sine and cosine are swapped, or an angle was taken from the vertical. For an "
            "angle from the horizontal, cos gives the level part.",
            self.result(replace(case, pulls=tuple(lean(p) for p in case.pulls))),
        )
        if case.mass is not None and self.answer.unit == "N":
            weight = case.mass * case.g
            ropes = sum(p.kind == "rope" for p in case.pulls)
            if ropes > 1:
                yield (
                    "That is an equal share of the weight. It is only right for ropes that go straight "
                    "up: a slanted rope has to pull harder.",
                    weight / ropes,
                )
            yield (
                "That is the whole weight. Balance the upright parts of all the forces instead.",
                weight,
            )
        yield from self._g_slips()

    def _movable(self, case: Movable) -> Iterator[Slip]:
        one_rope = "It looks as if only one part of the rope was counted. Two parts hold the movable pulley."
        if self.answer.key in ("F", "T"):
            yield one_rope, 2 * self.value
        if case.force is not None and self.answer.key == "a":
            yield one_rope, abs(case.force / case.load - case.g)
            yield (
                "It looks as if the weight was left out. The total force is 2 T − m g.",
                2 * case.force / case.load,
            )
        if case.acceleration and self.answer.key == "F":
            yield (
                "That is enough to hold the load, but here it accelerates.",
                self.result(replace(case, acceleration=0.0)),
            )
        if case.other is not None:
            block = case.other
            if block.static:
                smooth = replace(block, static=0.0, kinetic=0.0)
                yield (
                    "It looks as if friction was left out. The surface is rough.",
                    self.result(replace(case, other=smooth)),
                )
            if block.place is Place.SLOPE:
                turned = replace(block, angle=90.0 - block.angle)
                yield (
                    "It looks as if sine and cosine are swapped on the slope.",
                    self.result(replace(case, other=turned)),
                )
            if block.place is Place.HANGING and self.answer.key == "T":
                yield (
                    f"That is the weight of {block.name}. The tension would only equal it if "
                    f"{block.name} did not accelerate.",
                    block.mass * case.g,
                )
        yield from self._g_slips()
