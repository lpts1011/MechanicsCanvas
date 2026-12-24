"""Write a problem as a question in words.

The words come from the problem alone, so a description never gives the answer away: a block
that may or may not slide is asked about both ways.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Sequence
from fractions import Fraction

from mechanicscanvas.domain.problem import (
    DEFAULT_G,
    PULLEY,
    ROD,
    ROPE,
    TOUCH,
    Drag,
    Force,
    Journey,
    Place,
    Problem,
    ProblemError,
    Slot,
    Tie,
    climb,
    start_velocity,
)
from mechanicscanvas.domain.special import Carried, Knot, Lift, Movable, Pull, Special, Stack
from mechanicscanvas.domain.values import Letter, is_letter
from mechanicscanvas.formatting import exact

from .notation import Case
from .solution import Answer

#: More sentences than this are joined with semicolons.
_SENTENCES = 4
_ORDINARY = re.compile(
    r"(?:The|An|Between|Blocks?|Light|Air|Two|Vehicles?|They|Everything)\b"
    r"|A (?:horizontal|vertical|force|constant|driving|light|rope)\b"
)


def describe(case: Case) -> str:
    """``A 5 kg block is released from rest on a rough slope...``, ending with what to find."""
    told = _Row(case).sentences() if isinstance(case, Problem) else _special(case)
    question = told.pop()
    if case.g != DEFAULT_G:
        question = f"Taking g = {exact(case.g)} m/s², {question[0].lower()}{question[1:]}"
    # Some parts are two sentences already.
    sentences = [part for text in told for part in re.split(r"(?<=\.) (?=[A-Z])", text)]
    return " ".join(_joined([*sentences, question]))


def _joined(sentences: list[str]) -> list[str]:
    """Join the shortest neighbours until there are few enough; the question stays apart."""
    while len(sentences) > _SENTENCES:
        first = min(
            range(len(sentences) - 2), key=lambda n: len(sentences[n]) + len(sentences[n + 1])
        )
        after = sentences[first + 1]
        # A name such as "B" keeps its capital letter; the article "A" does not.
        if _ORDINARY.match(after):
            after = after[0].lower() + after[1:]
        sentences[first : first + 2] = [f"{sentences[first].rstrip('.')}; {after}"]
    return sentences


# ----- Small words --------------------------------------------------------------------------


def _number(value: float) -> str:
    """``0.3333333333`` was typed as ``1/3``, so it is written like that again."""
    if isinstance(value, Letter):
        return value.text
    text = exact(value)
    if len(text) > 8:
        near = Fraction(value).limit_denominator(20)
        if abs(float(near) - value) < 1e-9 * max(1.0, abs(value)):
            return str(near)
    return text


def _amount(value: float, unit: str) -> str:
    return value.text if isinstance(value, Letter) else f"{_number(value)} {unit}"


def _degrees(value: float) -> str:
    """``30°``, ``θ``, or ``θ, where tan θ = 3/4``."""
    if isinstance(value, Letter):
        return value.text
    if len(exact(value)) > 7:
        for name, ratio in (("tan", math.tan), ("sin", math.sin)):
            size = ratio(math.radians(value))
            near = Fraction(size).limit_denominator(30)
            if near and abs(float(near) - size) < 1e-9:
                return f"an angle θ to the horizontal, where {name} θ = {near}"
    return f"{exact(value)}°"


def _inclined(value: float) -> str:
    text = _degrees(value)
    return text if "horizontal" in text else f"{text} to the horizontal"


def _a(words: str) -> str:
    """``a`` or ``an``, also before a number: an 8 kg, an 11 kg, a 5 kg."""
    start = re.match(r"(\d+)", words)
    if start:
        return f"{'an' if start[1][0] == '8' or start[1] in ('11', '18') else 'a'} {words}"
    return f"{'an' if words[0] in 'aeiou' else 'a'} {words}"


def _listed(items: Sequence[str]) -> str:
    if len(items) <= 1:
        return "".join(items)
    joint = ", and " if any(" and " in item for item in items) else " and "
    return ", ".join(items[:-1]) + joint + items[-1]


def _sentence(text: str) -> str:
    return f"{text[0].upper()}{text[1:]}."


def _thing(mass: float, noun: str) -> str:
    """``5 kg block``, or ``block of mass m``."""
    if isinstance(mass, Letter):
        return f"{noun} of mass {mass.text}"
    return f"{_number(mass)} kg {noun}"


def _friction(static: float, kinetic: float, where: str) -> str:
    if static == kinetic:
        return f"the coefficient of friction {where} is {_number(static)}"
    return (
        f"{where} the coefficient of static friction is {_number(static)} and the coefficient of "
        f"kinetic friction is {_number(kinetic)}"
    )


def _answers(case: Case) -> tuple[Answer, ...]:
    from .worked import solve

    try:
        return solve(case).answers
    except ProblemError:
        return ()


def _unique(items: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(items))


# ----- Blocks in a row ----------------------------------------------------------------------


class _Row:
    def __init__(self, problem: Problem) -> None:
        self.problem = problem
        self.blocks = problem.blocks
        self.count = len(problem.blocks)
        self.single = self.count == 1
        heavy = all(not is_letter(b.mass) and b.mass >= 300 for b in self.blocks)
        flat = all(b.place is Place.FLOOR for b in self.blocks)
        #: Cars and trailers are on a road; anything lighter is a block on a floor.
        self.vehicles = heavy and flat and any(b.drags for b in self.blocks)
        self.answers = _answers(problem)

    # ----- Names -----

    @property
    def noun(self) -> str:
        if self.vehicles:
            return "vehicle"
        alone = self.single and self.blocks[0].place is Place.HANGING
        return "object" if alone and self.problem.tie is None else "block"

    def name(self, index: int) -> str:
        return f"the {self.noun}" if self.single else self.blocks[index].name

    def it(self, index: int) -> str:
        return "it" if self.single else self.blocks[index].name

    def hidden(self, kind: str, block: int = 0, number: int = 0) -> bool:
        return self.problem.unknown == Slot(kind, block, number)

    def of_mass(self, index: int) -> str:
        """``B of mass 3 kg``."""
        block = self.blocks[index]
        if self.hidden("mass", index):
            return f"{block.name} of unknown mass"
        return f"{block.name} of mass {_amount(block.mass, 'kg')}"

    def rough(self, index: int) -> bool:
        return bool(self.blocks[index].static) or self.hidden("friction", index)

    def surface(self, members: Sequence[int]) -> str:
        """``a rough slope inclined at 30° to the horizontal``."""
        block = self.blocks[members[0]]
        rough = [self.rough(i) for i in members]
        texture = "rough " if any(rough) else "smooth "
        rubs = any(drag.kind == "friction" for i in members for drag in self.blocks[i].drags)
        if not any(rough) and any(self.blocks[i].drags for i in members):
            texture = "rough " if rubs else ""
        if block.place is Place.SLOPE:
            if self.hidden("angle", members[0]):
                return f"{_a(f'{texture}slope')}"
            return f"{_a(f'{texture}slope')} inclined at {_inclined(block.angle)}"
        if block.place is Place.WALL:
            return _a(f"{texture}vertical wall")
        if self.vehicles:
            return "a straight level road"
        table = PULLEY in self.problem.joints
        return _a(f"{texture}horizontal {'table' if table else 'floor'}")

    def way(self, index: int, heading: str) -> str:
        place = self.blocks[index].place
        if place is Place.FLOOR:
            return f"to the {heading}"
        if place is Place.SLOPE:
            return f"{heading} the slope"
        return f"{heading} the wall" if place is Place.WALL else f"{heading}wards"

    # ----- The whole question -----

    def sentences(self) -> list[str]:
        found = self._alone() if self.single else self._setup()
        found += self._frictions()
        found += self._forces()
        found += self._drags()
        found += self._motion()
        return [*found, self._question()]

    @property
    def starts_moving(self) -> bool:
        problem = self.problem
        if problem.journey is not None:
            return True
        given = problem.given is not None and problem.given.kind in ("steady", "acceleration")
        return given or bool(start_velocity(problem))

    @property
    def undecided(self) -> bool:
        """Whether the student has to find out if anything moves at all."""
        problem = self.problem
        return (
            not self.starts_moving
            and problem.unknown is None
            and problem.given is None
            and problem.tie is None
            and not problem.find
            and any(b.static or b.drags for b in self.blocks)
            and not (
                (self.vehicles or self.noun == "object")
                and any(a.key == "a" and a.value for a in self.answers)
            )
            and not any(is_letter(v) for b in self.blocks for v in (b.mass, b.static, b.angle))
        )

    # ----- What there is -----

    def _alone(self) -> list[str]:
        block, problem = self.blocks[0], self.problem
        thing = (
            f"{self.noun} of unknown mass"
            if self.hidden("mass")
            else f"{self.noun} of mass {_amount(block.mass, 'kg')}"
            if self.vehicles
            else _thing(block.mass, self.noun)
        )
        if problem.tie is not None:
            return self._tied(_a(thing))
        surface = self.surface([0])
        if block.place is Place.HANGING:
            return [_sentence(self._in_the_air(_a(thing)))]
        if block.place is Place.WALL:
            state = "slides on" if self.starts_moving else "is held against"
            return [_sentence(f"{_a(thing)} {state} {surface}")]
        if block.speed:
            verb = "is projected" if block.place is Place.SLOPE else "is moving"
            along = "" if block.place is Place.SLOPE else " on"
            where = surface if not along else f"{along.strip()} {surface}"
            if block.place is Place.SLOPE:
                return [
                    _sentence(
                        f"{_a(thing)} is sliding {block.heading} {where} with an initial speed of "
                        f"{_amount(block.speed, 'm/s')}"
                    )
                ]
            return [
                _sentence(
                    f"{_a(thing)} {verb} {self.way(0, block.heading)} at "
                    f"{_amount(block.speed, 'm/s')} {where}"
                )
            ]
        if self.starts_moving:
            return [_sentence(f"{_a(thing)} is on {surface}")]
        waits = problem.given is not None or problem.unknown is not None
        if block.place is Place.SLOPE and not waits and not block.forces:
            return [_sentence(f"{_a(thing)} is released from rest on {surface}")]
        return [_sentence(f"{_a(thing)} rests on {surface}")]

    def _in_the_air(self, thing: str) -> str:
        """An object that touches nothing: falling, or pulled straight up or down."""
        block, given = self.blocks[0], self.problem.given
        if block.speed:
            return f"{thing} is moving {block.heading}wards at {_amount(block.speed, 'm/s')}"
        if given is not None and given.kind == "steady":
            return f"{thing} moves {given.heading}wards at a constant speed"
        if given is not None and given.kind == "acceleration":
            pace = _amount(given.value, "m/s²")
            return f"{thing} accelerates {given.heading}wards at {pace}"
        if self._pulled_first:
            return self._force(0, 0, block.forces[0]).replace("the object", thing)
        if not block.forces and not self.starts_moving:
            return (
                f"{thing} is dropped and falls freely"
                if not block.drags
                else (f"{thing} is falling")
            )
        return f"{thing} can move straight up or down"

    @property
    def _pulled_first(self) -> bool:
        """An object in the air with one force is introduced by that force."""
        block = self.blocks[0]
        return (
            self.noun == "object"
            and len(block.forces) == 1
            and not self.starts_moving
            and not self.hidden("mass")
        )

    def _tied(self, thing: str) -> list[str]:
        """One block on a rope or spring."""
        block, tie = self.blocks[0], self.problem.tie
        assert tie is not None
        holder = "spring" if tie.is_spring else "rope"
        if block.place is Place.HANGING:
            at = "the ceiling"
            first = f"{thing} hangs from {at} on {self._holder(tie)}"
        else:
            side = "left" if self.problem.start is not None else "right"
            at = f"a wall on its {side}"
            parallel = ""
            if block.place is Place.SLOPE:
                at = "a wall at the top of the slope"
                parallel = f", with the {holder} parallel to the slope"
            first = f"{thing} on {self.surface([0])} is attached to {at} by {self._holder(tie)}{parallel}"
        return [_sentence(first), *self._stretch(tie)]

    def _holder(self, tie: Tie) -> str:
        if tie.stiffness is None:
            return "a light rope"
        if self.hidden("stiffness"):
            return "a light spring of unknown stiffness k"
        return f"a light spring of stiffness {_amount(tie.stiffness, 'N/m')}"

    def _stretch(self, tie: Tie) -> list[str]:
        if tie.stretch is None:
            return []
        if not tie.stretch:
            text = "the spring is at its natural length"
        else:
            word = "compressed" if tie.stretch < 0 else "stretched"
            size = float(f"{abs(tie.stretch) * 100:.12g}")
            text = f"the spring is {word} by {_number(size)} cm"
        still = self.hidden("stiffness") and self.problem.given is None
        if not still and not self.starts_moving and self.problem.given is None:
            who = "the block is" if self.single else "the blocks are"
            text += f" and {who} released from rest"
        return [_sentence(text)]

    def _groups(self) -> list[list[int]]:
        """Blocks between two pulleys."""
        groups: list[list[int]] = [[0]]
        for index, joint in enumerate(self.problem.joints, start=1):
            if joint == PULLEY:
                groups.append([])
            groups[-1].append(index)
        return groups

    def _setup(self) -> list[str]:
        groups = self._groups()
        if len(groups) == 1:
            found = [self._line(groups[0])]
        elif len(groups) == 2 and all(
            len(g) == 1 and self.blocks[g[0]].place is Place.HANGING for g in groups
        ):
            found = [
                f"two blocks, {self.of_mass(0)} and {self.of_mass(1)}, hang from the two ends of a "
                "light rope that passes over a smooth fixed pulley"
            ]
        else:
            found = [self._over_pulleys(groups)]
        tie = self.problem.tie
        if tie is not None:
            found.append(self._row_tie(tie, len(groups)))
            found += [text.rstrip(".") for text in self._stretch(tie)]
        released = PULLEY in self.problem.joints and tie is None
        if released and self.problem.given is None and not self.starts_moving:
            if self.problem.ground is not None:
                index, height = self.problem.ground
                name = self.blocks[index].name
                found.append(
                    f"the blocks are released from rest with {name} {_amount(height, 'm')} above "
                    "the ground"
                )
            elif self.problem.unknown is None:
                found.append("the blocks are released from rest")
        elif self.problem.ground is not None:
            index, height = self.problem.ground
            found.append(f"{self.blocks[index].name} is {_amount(height, 'm')} above the ground")
        return [_sentence(text) for text in found]

    def _joined_by(self, members: Sequence[int]) -> str:
        """How the blocks of one group hold together."""
        kinds = [self.problem.joints[i] for i in members[:-1]]
        rod = "a light tow-bar" if self.vehicles else "a light rod"
        words = {ROPE: "a light rope", ROD: rod}
        if len(set(kinds)) == 1:
            if kinds[0] == TOUCH:
                return "touching each other"
            if len(kinds) == 1:
                return f"joined by {words[kinds[0]]}"
            plural = words[kinds[0]].removeprefix("a ") + "s"
            return f"joined in a line by {plural}"
        parts = []
        for i, kind in zip(members, kinds, strict=False):
            pair = f"{self.blocks[i].name} and {self.blocks[i + 1].name}"
            parts.append(f"{pair} touching" if kind == TOUCH else f"{pair} joined by {words[kind]}")
        return "with " + _listed(parts)

    def _line(self, members: Sequence[int]) -> str:
        """A group on one surface, or hanging in a line."""
        first = self.blocks[members[0]]
        named = _listed([self.of_mass(i) for i in members])
        if first.place is Place.HANGING:
            # Going forwards is up if there is no pulley before and no wall above the first one.
            rising = climb(self.problem, members[0]) > 0
            order = list(reversed(members)) if rising else list(members)
            below = [
                f"{self.of_mass(two)} hanging from {'it' if n == 0 else self.blocks[one].name}"
                for n, (one, two) in enumerate(zip(order, order[1:], strict=False))
            ]
            ropes = "a light rope" if len(below) == 1 else "light ropes"
            return f"block {self.of_mass(order[0])} has {_listed(below)} on {ropes}"
        together = self._joined_by(members)
        verb = "are" if self.starts_moving or first.place is not Place.FLOOR else "rest"
        few = len(members) == 2
        if first.place is Place.FLOOR:
            where = f"with {first.name} on the left" if few else "in that order from left to right"
        else:
            rising = climb(self.problem, members[0]) > 0
            ends = (members[-1], members[0]) if rising else (members[0], members[-1])
            top, low = (self.blocks[i].name for i in ends)
            where = (
                f"with {top} above {low} on the slope"
                if few
                else f"in that order, with {top} at the top"
            )
        if few:
            noun = self.noun
            who = f"{noun} {self.of_mass(members[0])} and {noun} {self.of_mass(members[1])}"
        else:
            who = f"{self.noun}s {named}"
        return f"{who} {verb} on {self.surface(members)}, {together}, {where}"

    def _place(self, index: int) -> str:
        if self.blocks[index].place is Place.HANGING:
            return "hangs freely"
        return f"is on {self.surface([index])}"

    def _over_pulleys(self, groups: list[list[int]]) -> str:
        """Blocks joined over one or two fixed pulleys."""
        parts = []
        for group in groups:
            if len(group) == 1:
                parts.append(f"block {self.of_mass(group[0])} {self._place(group[0])}")
            else:
                parts.append(self._line(group))
        ropes = []
        for one, two in zip(groups, groups[1:], strict=False):
            pair = f"{self.blocks[one[-1]].name} to {self.blocks[two[0]].name}"
            ropes.append(pair)
        if len(ropes) == 1:
            tail = f"a light rope over a smooth fixed pulley joins {ropes[0]}"
        else:
            tail = f"light ropes, each over its own smooth fixed pulley, join {_listed(ropes)}"
        if len(groups) == 2 and all(len(g) == 1 for g in groups):
            return self._pair(groups[0][0], groups[1][0])
        if len(parts) == 2:
            return f"{parts[0]}; {parts[1]}. {tail[0].upper()}{tail[1:]}"
        return f"{'; '.join(parts)}. {tail[0].upper()}{tail[1:]}"

    def _pair(self, one: int, two: int) -> str:
        a, b = self.blocks[one], self.blocks[two]
        if a.place is Place.HANGING:
            a, b, one, two = b, a, two, one
        if b.place is Place.HANGING:
            along = ", parallel to the slope," if a.place is Place.SLOPE else ""
            return (
                f"block {self.of_mass(one)} {self._place(one)}. A light rope{along} joins it over a "
                f"smooth fixed pulley to block {self.of_mass(two)}, which hangs freely"
            )
        along = "parallel to the slopes " if b.place is a.place else ""
        return (
            f"block {self.of_mass(one)} {self._place(one)}, and block {self.of_mass(two)} "
            f"{self._place(two)} on the other side. A light rope {along}joins them over a smooth "
            "fixed pulley between them"
        )

    def _row_tie(self, tie: Tie, groups: int) -> str:
        index = 0 if self.problem.start is not None else self.count - 1
        block = self.blocks[index]
        if groups > 1:
            where = {
                Place.HANGING: "the ground below it",
                Place.SLOPE: "a wall at the bottom of its slope",
            }.get(block.place, f"a wall on its {'left' if index == 0 else 'right'}")
        else:
            where = {
                Place.HANGING: "the ceiling",
                Place.SLOPE: "a wall at the top of the slope",
            }.get(block.place, f"a wall on its {'left' if self.problem.start else 'right'}")
        return f"{self._holder(tie)} joins {block.name} to {where}"

    # ----- What acts -----

    def _frictions(self) -> list[str]:
        rough = [
            i for i, b in enumerate(self.blocks) if b.static and not self.hidden("friction", i)
        ]
        if not rough:
            return []
        surface = {Place.FLOOR: "floor", Place.SLOPE: "slope", Place.WALL: "wall"}
        if self.vehicles:
            surface[Place.FLOOR] = "road"
        elif PULLEY in self.problem.joints:
            surface[Place.FLOOR] = "table"
        values = {(self.blocks[i].static, self.blocks[i].kinetic) for i in rough}
        places = {(self.blocks[i].place, float(self.blocks[i].angle)) for i in rough}
        on_surface = [i for i, b in enumerate(self.blocks) if b.place is not Place.HANGING]
        if len(values) == 1 and len(places) == 1:
            block = self.blocks[rough[0]]
            who = (
                f"the {self.noun}" if self.single else _listed([self.blocks[i].name for i in rough])
            )
            if len(rough) == len(on_surface) and len(rough) > 1:
                who = "each block"
            where = f"between {who} and the {surface[block.place]}"
            text = _friction(block.static, block.kinetic, where)
            if len(rough) < len(on_surface) and not self._other_unknown(rough):
                text += (
                    ", and the other contacts are smooth"
                    if len(on_surface) > 2
                    else (
                        f", and there is no friction on "
                        f"{_listed([self.blocks[i].name for i in on_surface if i not in rough])}"
                    )
                )
            return [_sentence(text)]
        parts = []
        for i in rough:
            block = self.blocks[i]
            if block.static == block.kinetic:
                parts.append(f"{_number(block.static)} for {block.name}")
            else:
                parts.append(
                    f"{_number(block.static)} (static) and {_number(block.kinetic)} (kinetic) for "
                    f"{block.name}"
                )
        smooth = [i for i in on_surface if i not in rough and not self.hidden("friction", i)]
        text = f"the coefficient of friction is {_listed(parts)}"
        if smooth:
            text += f"; there is no friction on {_listed([self.blocks[i].name for i in smooth])}"
        return [_sentence(text)]

    def _other_unknown(self, rough: Sequence[int]) -> bool:
        return any(self.hidden("friction", i) for i in range(self.count) if i not in rough)

    def _forces(self) -> list[str]:
        if self._pulled_first:
            return []
        clauses = [
            self._force(i, number, force)
            for i, block in enumerate(self.blocks)
            for number, force in enumerate(block.forces)
        ]
        return [_sentence(_listed_clauses(clauses))] if clauses else []

    def _size(self, index: int, number: int, force: Force) -> str:
        """``force of 40 N``, or ``force P``."""
        if self.hidden("force", index, number):
            return f"force {force.name or 'F'}"
        if isinstance(force.size, Letter):
            text = force.size.text
            return f"force {text}" if text[0].isalpha() else f"force of {text}"
        name = f" {force.name}" if force.name else ""
        return f"force{name} of {_amount(force.size, 'N')}"

    def _force(self, index: int, number: int, force: Force) -> str:
        block, who = self.blocks[index], self.name(index)
        size = self._size(index, number, force)
        if self.vehicles and force.direction in ("right", "left") and not force.angle:
            return f"a driving {size} acts on {who}, to the {force.direction}"
        tilt = force.angle
        unknown = self.hidden("tilt", index, number)
        slanted = bool(tilt) or unknown
        verb = "pushes" if tilt < 0 else "pulls"
        angle = (
            "an unknown angle" if unknown else _degrees(abs(tilt) if not is_letter(tilt) else tilt)
        )
        if block.place is Place.FLOOR:
            if force.direction in ("up", "down"):
                verb = "pulls" if force.direction == "up" else "pushes"
                return f"a vertical {size} {verb} {who} {force.direction}wards"
            if not slanted:
                step = 1 if force.direction == "right" else -1
                near = min(index, index + step)
                touches = 0 <= near < self.count - 1 and self.problem.joints[near] == TOUCH
                verb = "pushes" if touches else verb
                return f"a horizontal {size} {verb} {who} to the {force.direction}"
            side = "below" if tilt < 0 else "above"
            return (
                f"a {size} {verb} {who} to the {force.direction} at {angle} {side} the horizontal"
            )
        if block.place is Place.SLOPE:
            if force.direction == "horizontal":
                return f"a horizontal {size} pushes {who} towards the slope"
            if not slanted:
                return f"a {size} parallel to the slope {verb} {who} {force.direction} the slope"
            side = "into" if tilt < 0 else "away from"
            return (
                f"a {size} {verb} {who} {force.direction} the slope, at {angle} to the slope and "
                f"pointing {side} it"
            )
        if block.place is Place.WALL and force.direction == "into":
            if not slanted:
                return f"a horizontal {size} presses {who} against the wall"
            side = "below" if tilt < 0 else "above"
            return f"a {size} at {angle} {side} the horizontal presses {who} against the wall"
        verb = "pulls" if force.direction == "up" else "pushes"
        return f"a vertical {size} {verb} {who} {force.direction}wards"

    def _drag(self, index: int, number: int, drag: Drag) -> str:
        name = {"braking": "braking force", "friction": "friction force"}.get(
            drag.kind, "resistance"
        )
        if drag.kind == "resistance" and self.blocks[index].place is Place.HANGING:
            name = "air resistance"
        if self.hidden("drag", index, number):
            return f"an unknown {name}"
        size = _amount(drag.size, "N")
        return f"{'' if name == 'air resistance' else 'a constant '}{name} of {size}"

    def _drags(self) -> list[str]:
        parts = []
        for index, block in enumerate(self.blocks):
            for number, drag in enumerate(block.drags):
                on = "" if self.single else f" on {block.name}"
                parts.append(f"{self._drag(index, number, drag)}{on}")
        if not parts:
            return []
        verb = "opposes" if len(parts) == 1 else "oppose"
        motion = "any motion" if self.undecided else "the motion"
        return [_sentence(f"{_listed(parts)} {verb} {motion}")]

    # ----- What is said about the motion -----

    def _motion(self) -> list[str]:
        problem, given = self.problem, self.problem.given
        found = []
        if problem.journey is not None:
            found.append(self._journey(problem.journey))
        for index, block in enumerate(self.blocks):
            if block.speed and not self.single:
                # Over a pulley, one goes up as the other goes down.
                alike = (
                    len({(b.place, float(b.angle)) for b in self.blocks}) == 1
                    and PULLEY not in problem.joints
                )
                found.append(
                    f"{'they are' if alike else f'{block.name} is'} moving "
                    f"{self.way(index, block.heading)} at "
                    f"{_amount(block.speed, 'm/s')}"
                )
                break
        told = self.noun == "object" and given is not None and given.kind != "slipping"
        if given is not None and given.kind != "rest" and not told:
            who = self.name(given.block)
            way = self.way(given.block, given.heading)
            found.append(
                {
                    "steady": f"{who} moves {way} at a constant speed",
                    "slipping": f"{who} is on the point of slipping {way}"
                    if self.blocks[given.block].place is not Place.HANGING
                    else f"{who} is on the point of moving {way}",
                    "acceleration": f"{who} accelerates {way} at {_amount(given.value, 'm/s²')}",
                    "period": f"{who} swings to and fro with a period of {_amount(given.value, 's')}",
                }[given.kind]
            )
        return [_sentence(text) for text in found]

    def _journey(self, journey: Journey) -> str:
        who, way = self.name(journey.block), self.way(journey.block, journey.heading)
        u, v, s, t = journey.start, journey.end, journey.distance, journey.time
        time = "" if t is None else f"{_amount(t, 's')}"
        far = "" if s is None else f"{_amount(s, 'm')}"
        begin = "" if u is None else "from rest" if not u else f"from {_amount(u, 'm/s')}"
        over = f"in {time}" if time else f"over a distance of {far}"
        if u is not None and v is not None:
            if not v:
                return f"{who} is moving {way} at {_amount(u, 'm/s')} and comes to rest " + (
                    f"in {time}" if time else f"after {far}"
                )
            verb = "speeds up" if v > u else "slows down"
            return f"{who} moves {way} and {verb} {begin} to {_amount(v, 'm/s')} {over}"
        if u is not None:
            start = "starts from rest" if not u else f"starts at {_amount(u, 'm/s')}"
            return f"{who} {start} and moves {far} {way} in {time}"
        assert v is not None
        return f"{who} moves {far} {way} in {time} and is then moving at {_amount(v, 'm/s')}"

    # ----- What to find -----

    def _asked(self) -> list[str]:
        keys = [a.key for a in self.answers if a.asked]
        return _unique(keys) or [*self.problem.find] or ["a"]

    def _question(self) -> str:
        problem = self.problem
        if self.undecided:
            return self._decide()
        given = problem.given
        if problem.unknown is not None and (given is None or given.kind == "rest"):
            rest = "the block stays" if self.single else "the blocks stay"
            if problem.unknown.kind == "stiffness" and not any(b.static for b in self.blocks):
                still = "the block is" if self.single else "the blocks are"
                return f"Find the stiffness k of the spring when {still} at rest."
            many = "" if not any(self.rough(i) for i in range(self.count)) else "the values of "
            if problem.journey is None:
                return _sentence(
                    f"find {many}{self._unknown(problem.unknown)} for which {rest} at rest"
                )
        parts: list[str] = []
        for key in self._asked():
            words = self._want(key, first=not parts)
            if words and words not in parts:
                parts.append(words)
        return _sentence(f"find {_listed(parts or [self._want('a', first=True)])}")

    def _decide(self) -> str:
        who, do = ("the " + self.noun, "does") if self.single else ("the blocks", "do")
        if self.vehicles and not self.single:
            who = "the vehicles"
        its = "its" if self.single else "their"
        they = "it" if self.single else "they"
        parts = [f"{its} acceleration", *self._later(its, they)]
        tension = self._links()
        rest = "the friction force on it" if self.single else "the friction"
        if not any(b.static for b in self.blocks):
            rubs = any(drag.kind == "friction" for b in self.blocks for drag in b.drags)
            rest = rest if rubs else "the resistance"
        moves = "moves" if self.single else "move"
        text = (
            f"decide whether {who} {moves}, and find {_listed(parts)} if {they} {do} or {rest} if "
            f"{they} {do} not"
        )
        if tension:
            text += f"; also find {tension}"
        return f"{text[0].upper()}{text[1:]}."

    def _links(self, kinds: str = "TC") -> str:
        """``the tension in the rope and the contact force between B and C``."""
        joints = self.problem.joints if "T" in kinds else ()
        ropes = [j for j in joints if j in (ROPE, PULLEY)]
        rods = [j for j in joints if j == ROD]
        parts = []
        if ropes:
            parts.append(f"the tension in {'the rope' if len(ropes) == 1 else 'each rope'}")
        if rods:
            bar = "tow-bar" if self.vehicles else "rod"
            parts.append(f"the force in {'the' if len(rods) == 1 else 'each'} {bar}")
        if TOUCH in self.problem.joints and "C" in kinds:
            parts.append(self._contact())
        return _listed(parts)

    def _contact(self) -> str:
        pairs = [
            f"{self.blocks[i].name} and {self.blocks[i + 1].name}"
            for i, joint in enumerate(self.problem.joints)
            if joint == TOUCH
        ]
        if len(pairs) == 1:
            return f"the contact force between {pairs[0]}"
        return "the contact force between each pair of touching blocks"

    def _later(self, its: str, they: str) -> list[str]:
        after = self.problem.after
        if after is None:
            return []
        if after.unit == "s":
            return [
                f"{its} speed after {_amount(after.amount, 's')}",
                f"the distance {they} {'have' if they == 'they' else 'has'} moved by then",
            ]
        return [
            f"{its} speed after moving {_amount(after.amount, 'm')}",
            "the time this takes",
        ]

    def _unknown(self, slot: Slot) -> str:
        """The value written as "?", in words."""
        i = slot.block
        whose = self.name(i)
        if slot.kind == "mass":
            return f"the mass of {whose}"
        if slot.kind == "angle":
            return "the angle of the slope to the horizontal"
        if slot.kind == "friction":
            surface = {Place.FLOOR: "floor", Place.SLOPE: "slope"}.get(self.blocks[i].place, "wall")
            if surface == "floor" and PULLEY in self.problem.joints:
                surface = "table"
            return f"the coefficient of friction between {whose} and the {surface}"
        if slot.kind == "force":
            return f"the force {self.blocks[i].forces[slot.number].name or 'F'}"
        if slot.kind == "tilt":
            return "the angle of the force"
        if slot.kind == "drag":
            kind = self.blocks[i].drags[slot.number].kind
            air = kind == "resistance" and self.blocks[i].place is Place.HANGING
            name = {"braking": "braking force", "friction": "friction force"}.get(
                kind, "resistance"
            )
            return f"the {'air ' if air else ''}{name} on {whose}"
        return "the stiffness k of the spring"

    def _want(self, key: str, *, first: bool) -> str:
        """One thing to find; the first names the block, later ones say "its"."""
        problem, single = self.problem, self.single
        slot = problem.unknown
        unknown = {
            "mass": "m",
            "angle": "θ",
            "friction": "μ",
            "force": "F",
            "tilt": "φ",
            "drag": "R",
            "stiffness": "k",
        }
        if slot is not None and unknown.get(slot.kind) == key:
            return self._unknown(slot)
        group = "vehicles" if self.vehicles else "blocks"
        its = "its" if single else "their"
        whose = "the " + self.noun if single else f"the {group}"
        has = "it has" if single else "they have"
        after = problem.after
        on_surface = [i for i, b in enumerate(self.blocks) if b.place is not Place.HANGING]
        several = len([a for a in self.answers if a.key == "a"]) > 1
        if key == "a":
            if several and single:
                return "its acceleration, at the start and after it turns round"
            if several:
                return "the acceleration of each block"
            start = problem.tie is not None and problem.tie.stretch is not None
            text = f"the acceleration of {whose}" if first else f"{its} acceleration"
            return f"{text}{' just after release' if start and not self.starts_moving else ''}"
        if key in ("T", "C"):
            if problem.tie is not None and not problem.tie.is_spring:
                ropes = 1 + sum(j != TOUCH for j in problem.joints)
                return f"the tension in {'the rope' if ropes == 1 else 'each rope'}"
            return self._links(key)
        if key == "N":
            if single:
                return f"the normal force on {whose if first else 'it'}"
            on = self.blocks[on_surface[0]].name if len(on_surface) == 1 else "each block"
            return f"the normal force on {on}"
        if key == "f":
            rubbed = [i for i, b in enumerate(self.blocks) if b.static or b.drags]
            if single:
                return f"the friction force on {whose if first else 'it'}"
            on = self.blocks[rubbed[0]].name if len(rubbed) == 1 else "each block"
            return f"the friction force on {on}"
        if key == "v":
            if problem.ground is not None and after is None:
                return f"the speed with which {self.blocks[problem.ground[0]].name} hits the ground"
            text = f"the speed of {whose}" if first else f"{its} speed"
            if after is None:
                return text
            when = f"after {_amount(after.amount, 's')}"
            if after.unit == "m":
                when = f"when {has} moved {_amount(after.amount, 'm')}"
            return f"{text} {when}"
        if key in ("s", "t"):
            return self._distance_or_time(key, whose if first else "it" if single else "they")
        if key == "back":
            return f"{'the speed of ' + whose if first else its + ' speed'} when it is back at its starting point"
        if key == "height" and problem.ground is not None:
            other = 0 if problem.ground[0] else self.count - 1
            return f"the greatest height {self.blocks[other].name} reaches above its starting point"
        if key == "R":
            return "the force of the rope on the pulley"
        if key == "W":
            assert after is not None
            moved = _amount(after.amount, "m")
            names = [f.name or "the force" for b in self.blocks for f in b.forces]
            who = names[0] if len(names) == 1 else "each force"
            return f"the work done by {who} when {whose} {'moves' if single else 'move'} {moved}"
        if key == "x":
            hangs = self.blocks[0].place in (Place.HANGING, Place.SLOPE)
            plain = (
                hangs and not any(b.forces for b in self.blocks) and PULLEY not in problem.joints
            )
            return (
                "the extension of the spring when everything is at rest"
                if plain
                else "how far the spring is stretched or compressed when everything is at rest"
            )
        return "the period of the oscillation" if key == "period" else ""

    def _distance_or_time(self, key: str, who: str) -> str:
        """Both can be about a chosen moment, or about the moment it stops."""
        after = self.problem.after
        plural = who == "they" or not self.single
        move, stop = ("move", "stop") if plural else ("moves", "stops")
        stops = any("stops" in a.name for a in self.answers if a.key == key)
        about = any("stops" not in a.name for a in self.answers if a.key == key)
        parts = []
        if stops:
            parts.append(
                f"how far {who} {move} before {'they stop' if plural else 'it stops'}"
                if key == "s"
                else f"the time until {who} {stop}"
            )
        if about and after is not None:
            if key == "t":
                parts.append("the time this takes")
            else:
                then = f"after {_amount(after.amount, 's')}"
                if any("travelled" in a.name for a in self.answers if a.key == key):
                    have = "have" if plural else "has"
                    parts.append(f"how far {who} {have} travelled {then}")
                    parts.append(
                        f"how far {who} {'are' if plural else 'is'} from the starting point by then"
                    )
                else:
                    parts.append(f"how far {who} {move} in {_amount(after.amount, 's')}")
        return _listed(parts)


def _listed_clauses(clauses: Sequence[str]) -> str:
    if len(clauses) <= 1:
        return "".join(clauses)
    return ", ".join(clauses[:-1]) + ", and " + clauses[-1]


# ----- Special situations -------------------------------------------------------------------


def _special(case: Special) -> list[str]:
    if isinstance(case, Lift):
        return _lift(case)
    if isinstance(case, Carried):
        return _carried(case)
    if isinstance(case, Stack):
        return _stack(case)
    if isinstance(case, Knot):
        return _knot(case)
    return _movable(case)


def _keys(case: Special) -> list[str]:
    return _unique(a.key for a in _answers(case) if a.asked)


def _lift(case: Lift) -> list[str]:
    person = case.mass is not None and 30 <= case.mass <= 150 and case.lift_mass is None
    noun = "person" if person else "box"
    thing = f"{noun} of mass {_amount(case.mass, 'kg')}" if case.mass else f"{noun} of unknown mass"
    first = f"a {thing} {'stands on a set of scales' if person else 'is on the floor'} in a lift"
    if case.lift_mass is not None:
        first += f" of mass {_amount(case.lift_mass, 'kg')}"
    a = case.acceleration
    if a:
        first += (
            f"{',' if case.lift_mass else ''} {'which' if case.lift_mass else 'that'} is "
            f"accelerating {'upwards' if a > 0 else 'downwards'} at {_amount(abs(a), 'm/s²')}"
        )
    elif a is not None:
        first += f"{', which' if case.lift_mass else ' that'} is moving at a constant speed"
    found = [_sentence(first)]
    if case.tension is not None:
        found.append(f"The tension in the lift's cable is {_amount(case.tension, 'N')}.")
    if case.normal is not None:
        read = "The scales read" if person else "The floor of the lift pushes up on the box with"
        found.append(f"{read} {_amount(case.normal, 'N')}.")
    words = {
        "a": "the size and direction of the acceleration of the lift",
        "N": "the reading of the scales in newtons"
        if person
        else "the force of the lift's floor on the box",
        "m": f"the mass of the {noun}",
        "T": "the tension in the lift's cable",
    }
    return [*found, _sentence(f"find {_listed([words[key] for key in _keys(case)])}")]


def _carried(case: Carried) -> list[str]:
    box = "box" if case.mass is None else _thing(case.mass, "box")
    front = case.place == "front"
    carrier = "cart" if front else "lorry"
    a = case.acceleration
    if front:
        first = (
            f"only friction holds {_a(box)} against the vertical front of a cart that accelerates "
            f"forwards{f' at {_amount(a, "m/s²")}' if a is not None else ''}"
        )
    else:
        first = f"{_a(box)} rests on the flat bed of a lorry on a level road"
        if a is not None:
            first += f"; the lorry accelerates forwards at {_amount(a, 'm/s²')}"
    found = [_sentence(first)]
    if case.static is not None:
        kinetic = case.static if case.kinetic is None else case.kinetic
        found.append(
            _sentence(_friction(case.static, kinetic, f"between the box and the {carrier}"))
        )
    if case.speed is not None and not front:
        found.append(f"The lorry is moving at {_amount(case.speed, 'm/s')} when it brakes.")
        asked = "the shortest distance in which it can stop without the box slipping"
        return [
            *found,
            _sentence(f"find {asked if a is None else 'the distance in which it stops'}"),
        ]
    if a is None:
        asked = (
            "find the least acceleration of the cart for which the box does not slide down"
            if front
            else "find the greatest acceleration the lorry can have without the box slipping"
        )
        if case.mass is not None and {"f", "N"} & set(case.find):
            names = {"f": "the friction force on the box", "N": "the normal force on it"}
            asked = f"{asked}, and {_listed([names[k] for k in case.find if k in names])}"
        return [*found, _sentence(asked)]
    if case.static is None:
        return [
            *found,
            "Find the least coefficient of friction between the box and the "
            f"{carrier} that keeps the box in place.",
        ]
    slip = "slide" if front else "slip"
    if case.mass is None:
        return [
            *found,
            f"Decide whether the box {slip}s, and find its acceleration if it does.",
        ]
    return [
        *found,
        f"Decide whether the box {slip}s, and find its acceleration if it does or the friction force "
        "on it if it does not.",
    ]


def _stack(case: Stack) -> list[str]:
    floor = "rough" if case.floor_static else "smooth"
    found = [
        _sentence(
            f"{_a(_thing(case.top, 'block'))} lies on top of {_a(_thing(case.bottom, 'block'))}, "
            f"which is on a {floor} horizontal floor"
        )
    ]
    assert case.static is not None
    kinetic = case.static if case.kinetic is None else case.kinetic
    if (case.floor_static, case.floor_kinetic) == (case.static, kinetic):
        found.append(_sentence(_friction(case.static, kinetic, "at both surfaces")))
    else:
        found.append(_sentence(_friction(case.static, kinetic, "between the blocks")))
        if case.floor_static:
            where = "between the lower block and the floor"
            found.append(_sentence(_friction(case.floor_static, case.floor_kinetic, where)))
    which = "upper" if case.on == "top" else "lower"
    size = (
        "force F" if case.force is None or case.steady else f"force of {_amount(case.force, 'N')}"
    )
    steady = " at a constant speed" if case.steady else ""
    if case.tied:
        found.append(
            "The upper block is tied to a wall by a horizontal cord, and a horizontal "
            f"{size} pulls the lower block{steady}."
        )
        words = {
            "T": "the tension in the cord",
            "F": "the force F",
            "a": "the acceleration of the lower block",
            "f": "the friction between the blocks",
        }
        keys = [key for key in _keys(case) if key in words]
        return [*found, _sentence(f"find {_listed([words[key] for key in keys])}")]
    if case.steady:
        found.append(
            f"A horizontal {size} pulls the {which} block, and both move together{steady}."
        )
        return [*found, "Find the force F."]
    if case.force is None:
        found.append(f"A horizontal {size} pulls the {which} block.")
        return [*found, "Find the largest force F for which the upper block does not slip."]
    found.append(f"A horizontal {size} pulls the {which} block.")
    extra = " and the friction force between them" if "f" in case.find else ""
    return [
        *found,
        f"Decide whether the blocks move together, and find the acceleration of each block{extra}.",
    ]


def _towards(angle: float) -> str:
    """A direction in the plane, in words: ``40° above the horizontal to the left``."""
    turned = round(angle % 360.0, 9)
    level = {0.0: "horizontally to the right", 180.0: "horizontally to the left"}
    if turned in level:
        return level[turned]
    if turned in (90.0, 270.0):
        return "vertically upwards" if turned == 90.0 else "vertically downwards"
    left = 90.0 < turned < 270.0
    size = abs(180.0 - turned) if left else min(turned, 360.0 - turned)
    side = "above" if turned < 180.0 else "below"
    return f"at {exact(round(size, 9))}° {side} the horizontal to the {'left' if left else 'right'}"


def _pull(pull: Pull) -> str:
    """``a rope pulling at 40° above the horizontal to the left``."""
    way = "in an unknown direction" if pull.angle is None else _towards(pull.angle)
    if pull.kind == "rope" and pull.angle in (0.0, 180.0):
        way = f"to the {'left' if pull.angle else 'right'}"
        tension = "" if pull.size is None else f" with a tension of {_amount(pull.size, 'N')}"
        return f"a horizontal rope pulling {way}{tension}"
    if pull.kind == "rope":
        size = "" if pull.size is None else f" with a tension of {_amount(pull.size, 'N')}"
        return f"a rope pulling {way}{size}"
    size = "" if pull.size is None else f" of {_amount(pull.size, 'N')}"
    return f"a force {pull.name}{size} acting {way}"


def _added(case: Knot) -> list[str]:
    """Forces that need not balance."""
    parts = _listed_clauses([_pull(pull) for pull in case.pulls])
    if case.mass is None:
        return [
            _sentence(f"these forces act at one point: {parts}"),
            "Find the size and direction of their resultant.",
        ]
    body = _a(_thing(case.mass, "object"))
    return [
        _sentence(
            f"{body} on a smooth horizontal surface, seen from above, is acted on by these forces: {parts}"
        ),
        "Find the size and direction of its acceleration.",
    ]


def _knot(case: Knot) -> list[str]:
    if case.free:
        return _added(case)
    weighed = [p for p in case.pulls if p.name == "W" and p.size is None]
    pulls = [p for p in case.pulls if p not in weighed]
    ropes = [p for p in pulls if p.kind == "rope"]
    parts = _listed_clauses([_pull(p) for p in pulls])
    if case.mass is not None or weighed:
        load = "a load of unknown mass" if weighed else _a(_thing(case.mass or 0.0, "load"))
        by = f"{ {2: 'two', 3: 'three'}.get(len(ropes), str(len(ropes))) } ropes: "
        some = by if len(ropes) == len(pulls) and len(ropes) > 1 else ""
        found = [_sentence(f"{load} is held at rest by {some}{parts}")]
    else:
        found = [_sentence(f"these forces act at one point and balance: {parts}")]
    asked: list[str] = []
    unknown_ropes = [p for p in ropes if p.size is None]
    if weighed:
        asked.append("the mass of the load")
    if unknown_ropes:
        both = len(unknown_ropes) > 1
        asked.append(f"the tension in {'each' if both else 'the'} rope")
        if len(ropes) > len(unknown_ropes):
            asked[-1] = "the tension in the other rope"
    for pull in ropes:
        if pull.angle is None:
            which = "the rope" if len(ropes) == 1 else "the rope whose direction is unknown"
            asked.append(f"the angle of {which} to the horizontal")
    for pull in pulls:
        if pull.kind == "rope" or (pull.size is not None and pull.angle is not None):
            continue
        what = (
            "size and direction"
            if pull.size is None and pull.angle is None
            else "size"
            if pull.size is None
            else "direction"
        )
        asked.append(f"the {what} of {pull.name}")
        if "between" in case.find:
            asked.append(f"the angle between {pull.name} and each other force")
    return [*found, _sentence(f"find {_listed(asked)}")]


def _movable(case: Movable) -> list[str]:
    first = f"{_a(_thing(case.load, 'load'))} hangs from a light movable pulley"
    a = case.acceleration
    if case.other is None:
        size = "force F" if case.force is None else f"force of {_amount(case.force, 'N')}"
        found = [
            _sentence(
                f"{first}. The rope round this pulley is fixed at one end, and a vertical {size} pulls "
                "the other end upwards"
            )
        ]
        if a:
            way = "upwards" if a > 0 else "downwards"
            found.append(f"The load accelerates {way} at {_amount(abs(a), 'm/s²')}.")
        elif a is not None:
            found.append("The load moves at a constant speed.")
        asked = "the force F" if case.force is None else "the acceleration of the load"
        return [*found, f"Find {asked}."]
    block = case.other
    surface = "hangs freely"
    if block.place is not Place.HANGING:
        texture = "rough" if block.static else "smooth"
        kind = (
            f"slope inclined at {_inclined(block.angle)}"
            if block.place is Place.SLOPE
            else "horizontal table"
        )
        surface = f"is on a {texture} {kind}"
    found = [
        _sentence(
            f"{first}. The rope round this pulley is fixed at one end; from the pulley it runs over a "
            f"smooth fixed pulley to block {block.name} of mass {_amount(block.mass, 'kg')}, which "
            f"{surface}"
        )
    ]
    if block.static:
        where = f"between {block.name} and the {'slope' if block.place is Place.SLOPE else 'table'}"
        found.append(_sentence(_friction(block.static, block.kinetic, where)))
        found.append("Everything is released from rest.")
        return [
            *found,
            f"Decide whether anything moves, and find the acceleration of the load and of {block.name} "
            "and the tension in the rope.",
        ]
    found.append("Everything is released from rest.")
    return [
        *found,
        f"Find the acceleration of the load and of {block.name}, and the tension in the rope.",
    ]
