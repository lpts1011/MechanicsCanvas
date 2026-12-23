"""Solve a problem the way it is done on paper, one explained step at a time.

The order is the point. First suppose nothing moves and ask how much friction that would
take; compare it with the most the surfaces can give; only then, if something does move,
use F = ma, with friction against the motion just found. Going straight to F = ma is how
people get a "negative acceleration" for a block that is simply standing still.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from mechanicscanvas.domain.problem import (
    Place,
    Problem,
    direction_name,
    start_velocity,
)
from mechanicscanvas.formatting import newtons, number, quantity
from mechanicscanvas.solver.chain import Run, run_forces, total_drive, total_grip
from mechanicscanvas.solver.forces import (
    Analysis,
    components,
    force_symbols,
    rope_symbol,
    spring_along,
    symbol,
    weight,
    weight_along,
)
from mechanicscanvas.solver.motion import Motion, Stage, simulate

ACCELERATION = "m/s²"
#: More stages than this are summed up instead of being told one by one.
_TOLD = 4


@dataclass(frozen=True, slots=True)
class Step:
    title: str
    lines: tuple[str, ...]
    #: Blocks to outline in the picture while this step is read.
    blocks: tuple[int, ...] = ()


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
    """What one rope or spring carries."""

    name: str
    value: str


@dataclass(frozen=True, slots=True)
class WorkedSolution:
    headline: str
    steps: tuple[Step, ...]
    rows: tuple[BlockRow, ...]
    links: tuple[LinkRow, ...]
    motion: Motion

    @property
    def analysis(self) -> Analysis:
        return self.motion.stages[0].analysis


@dataclass(frozen=True, slots=True)
class _Term:
    """One force along the motion, e.g. ``W_A·sin 30°`` with its signed size."""

    text: str
    value: float


def listed(items: Sequence[str]) -> str:
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def degrees(value: float) -> str:
    return f"{number(value)}°"


def _signed_sum(terms: Sequence[_Term], *, values: bool = False) -> str:
    text = ""
    for term in terms:
        negative = term.value < 0
        shown = newtons(abs(term.value)) if values else term.text
        text += (
            (" − " if negative else " + ") + shown if text else ("−" if negative else "") + shown
        )
    return text or "0"


class _Writer:
    def __init__(self, motion: Motion) -> None:
        self.motion = motion
        self.analysis = motion.stages[0].analysis
        self.problem: Problem = motion.problem
        self.chain = self.analysis.chain
        self.outcome = self.analysis.outcome
        self.count = self.chain.count
        self.velocity = start_velocity(self.problem)
        self.steps: list[Step] = []

    # ----- Words ------------------------------------------------------------------------

    def label(self, index: int) -> str:
        return "the block" if self.count == 1 else self.problem.blocks[index].name

    def label_all(self, members: Sequence[int]) -> str:
        return listed([self.label(index) for index in members])

    def ways(self, members: Sequence[int], sign: float) -> str:
        """``A up the slope and B downwards``."""
        if self.count == 1:
            return direction_name(self.problem, 0, sign)
        return listed([f"{self.label(i)} {direction_name(self.problem, i, sign)}" for i in members])

    def add(self, title: str, lines: Sequence[str], members: Sequence[int] | None = None) -> None:
        blocks = tuple(range(self.count) if members is None else members)
        self.steps.append(Step(title, tuple(lines), blocks))

    # ----- Forces along the motion ----------------------------------------------------------

    def terms(self, index: int) -> list[_Term]:
        """Every forward or backward force on a block except friction and the ropes."""
        problem, block = self.problem, self.problem.blocks[index]
        found = []
        if block.place is not Place.FLOOR:
            name = symbol(problem, "W", index)
            text = name if block.place is Place.HANGING else f"{name}·sin {degrees(block.angle)}"
            found.append(_Term(text, weight_along(problem, index)))
        for name, force in zip(force_symbols(problem, index), block.forces, strict=True):
            along = components(problem, index, force)[0]
            if abs(along) < 1e-12:
                continue
            angle = block.angle if force.direction == "horizontal" else abs(force.angle)
            found.append(_Term(f"{name}·cos {degrees(angle)}" if angle else name, along))
        tie = problem.tie
        if tie is not None and tie.stretch:
            pull = spring_along(problem, index, tie.stretch)
            if pull:
                found.append(_Term("k·x", pull))
        return found

    def normal_step(self) -> None:
        lines = []
        for index, block in enumerate(self.problem.blocks):
            name = symbol(self.problem, "W", index)
            lines.append(
                f"{name} = m·g = {quantity(block.mass, 'kg')} × {number(self.problem.g)} "
                f"{ACCELERATION} = {newtons(weight(self.problem, index))}"
            )
        on_surface = [i for i, b in enumerate(self.problem.blocks) if b.place is not Place.HANGING]
        if on_surface:
            lines.append(
                "Nothing moves into or off a surface, so the forces at right angles to it balance:"
            )
        for index in on_surface:
            block = self.problem.blocks[index]
            name = symbol(self.problem, "W", index)
            text = f"{name}·cos {degrees(block.angle)}" if block.place is Place.SLOPE else name
            for applied, force in zip(
                force_symbols(self.problem, index), block.forces, strict=True
            ):
                away = components(self.problem, index, force)[1]
                if abs(away) < 1e-12:
                    continue
                angle = block.angle if force.direction == "horizontal" else abs(force.angle)
                part = f"{applied}·sin {degrees(angle)}" if angle else applied
                text += (" − " if away > 0 else " + ") + part
            lines.append(
                f"{symbol(self.problem, 'N', index)} = {text} = "
                f"{newtons(self.analysis.normal[index])}"
            )
        self.add("Find the normal forces" if on_surface else "Find the weights", lines)

    def direction_step(self) -> None:
        if self.count == 1:
            return
        self.add(
            "Choose which way counts as positive",
            (
                "A tight rope keeps its length, so the blocks it joins have the same speed and "
                "the same size of acceleration.",
                f"Positive: {self.ways(range(self.count), 1)}.",
            ),
        )

    # ----- Whether the ropes stay tight -------------------------------------------------------

    def slack_step(self) -> None:
        slack = [
            link
            for link in range(self.count + 1)
            if self.chain.tie(link) == "rope" and not self.outcome.tight[link]
        ]
        if not slack:
            return
        drive = total_drive(self.chain, 0, self.count - 1)
        direction = 1 if (self.velocity or drive) > 0 else -1
        acceleration, _, pulls = run_forces(self.chain, 0, self.count - 1, direction)
        lines = ["A rope can pull but it cannot push."]
        inner = [link for link in slack if 0 < link < self.count]
        tried = all(pulls[link - 1] < 0 for link in inner) and len(inner) == len(slack)
        if tried:
            lines.append(
                f"If every rope stayed tight, all the blocks would have a = "
                f"{quantity(acceleration, ACCELERATION)}, and then "
                + listed(
                    [f"{rope_symbol(self.problem, k)} = {newtons(pulls[k - 1])}" for k in inner]
                )
                + "."
            )
        for link in slack:
            if link in (0, self.count):
                lines.append(
                    "The block moves towards the wall, so the rope to the wall goes slack."
                )
            else:
                lines.append(
                    f"So the rope between {self.label(link - 1)} and {self.label(link)} goes "
                    "slack: its pull is 0 and the two sides are solved separately."
                )
        self.add("See whether the ropes stay tight", lines)

    # ----- One run of blocks joined by tight ropes --------------------------------------------

    def run_steps(self, run: Run) -> None:
        members = list(run.members)
        self.drive_step(run, members)
        if run.held:
            self.held_step(run, members)
            return
        if self.velocity:
            self.already_moving_step(run, members)
        else:
            self.rest_step(run, members)
        if run.direction:
            self.newton_step(run, members)
        self.tension_step(run, members)

    def drive_step(self, run: Run, members: Sequence[int]) -> None:
        rough = any(self.chain.grip[i] or self.chain.drag[i] for i in members)
        lines = []
        if self.count == 1:
            lines.append(f"Take {direction_name(self.problem, 0, 1)} as positive.")
        every: list[_Term] = []
        for index in members:
            terms = self.terms(index)
            every += terms
            prefix = "" if len(members) == 1 else f"{self.label(index)}: "
            text = _signed_sum(terms)
            total = newtons(sum(term.value for term in terms))
            if len(terms) > 1:
                text += f" = {_signed_sum(terms, values=True)}"
            lines.append(f"{prefix}{text} = {total}" if terms else f"{prefix}none")
        tie = self.problem.tie
        if tie is not None and tie.stretch and tie.stiffness is not None:
            word = "stretched" if tie.stretch > 0 else "squashed"
            action = "pulls" if tie.stretch > 0 else "pushes"
            spring_block = 0 if self.problem.start is not None else self.count - 1
            if spring_block in members:
                lines.insert(
                    0,
                    f"The spring is {word}, so it {action}: k·x = {number(tie.stiffness)} N/m × "
                    f"{quantity(abs(tie.stretch), 'm')} = "
                    f"{newtons(tie.stiffness * abs(tie.stretch))}",
                )
        drive = total_drive(self.chain, run.first, run.last)
        if len(members) > 1 and every:
            parts = [_Term("", self.chain.drive[index]) for index in members if self.terms(index)]
            if len(parts) > 1:
                lines.append(f"Together: {_signed_sum(parts, values=True)} = {newtons(drive)}")
        if abs(drive) <= self.chain.tolerance:
            lines.append("They balance." if every else "Nothing pushes or pulls along the surface.")
        elif not run.held and not self.velocity:
            who = "the block " if self.count == 1 else ""
            lines.append(
                f"On their own, these forces {'would move' if rough else 'move'} "
                f"{who}{self.ways(members, drive)}."
            )
        title = "Add up the forces along the motion"
        if rough:
            title += ", leaving friction out"
        if self.count > 1 and len(members) < self.count:
            title += f" ({self.label_all(members)})"
        self.add(title, lines, members)

    def _friction_limits(self, members: Sequence[int], *, sliding: bool) -> tuple[list[str], float]:
        lines, total = [], 0.0
        for index in members:
            block = self.problem.blocks[index]
            value = block.kinetic if sliding else block.static
            if not value:
                continue
            size = value * self.analysis.normal[index]
            total += size
            name = symbol(self.problem, "f", index)
            mu = "μ" if block.static == block.kinetic else ("μk" if sliding else "μs")
            left = name if sliding else f"{name} at most"
            lines.append(
                f"{left}{' =' if sliding else ':'} {mu}·{symbol(self.problem, 'N', index)} = "
                f"{number(value)} × {newtons(self.analysis.normal[index])} = {newtons(size)}"
            )
        return lines, total

    def rest_step(self, run: Run, members: Sequence[int]) -> None:
        drive = total_drive(self.chain, run.first, run.last)
        grip = total_grip(self.chain, run.first, run.last)
        if not grip:
            if not run.direction:
                self.add(
                    "Decide whether anything moves",
                    (
                        "There is no leftover force and nothing was moving, so everything stays "
                        "at rest: a = 0",
                    ),
                    members,
                )
            return
        limits, _ = self._friction_limits(members, sliding=False)
        gripping = [i for i in members if self.chain.grip[i]]
        lines = [
            f"Then friction would have to balance {newtons(abs(drive))}"
            + (
                f", so on {self.label_all(gripping)} it points "
                f"{listed(sorted({direction_name(self.problem, i, -drive) for i in gripping}))}."
                if abs(drive) > self.chain.tolerance
                else "."
            ),
            *limits,
        ]
        if len(limits) > 1:
            lines.append(f"Together at most {newtons(grip)}")
        needed, most = newtons(abs(drive)), newtons(grip)
        if run.direction and abs(drive) <= grip + self.chain.tolerance:
            lines.append(
                f"Friction could hold {self.label_all(members)} alone ({needed} is within {most}), "
                "but the tug of the rope jerks it loose, and sliding friction cannot stop it."
            )
        elif run.direction:
            lines.append(
                f"{needed} > {most}: friction cannot hold it, so {self.moves(members, drive)}."
            )
        else:
            sign = "=" if math.isclose(abs(drive), grip, rel_tol=1e-9) else "<"
            lines.append(
                f"{needed} {sign} {most}: friction is strong enough, so everything stays at rest "
                "and a = 0." + (" It is just on the point of slipping." if sign == "=" else "")
            )
            total = sum(self.chain.mass[i] for i in members)
            if abs(drive) > self.chain.tolerance and sign == "<":
                wrong = (abs(drive) - sum(self.chain.drag[i] for i in members)) / total
                if wrong < 0:
                    lines.append(
                        "Common mistake: putting the full friction into F = ma gives "
                        f"a = {quantity(wrong, ACCELERATION)}. That is meaningless: friction only "
                        "answers a push, it never starts a motion."
                    )
        self.add("Suppose nothing moves: how much friction would that take?", lines, members)

    def moves(self, members: Sequence[int], sign: float) -> str:
        if self.count == 1:
            return f"the block slides {direction_name(self.problem, 0, sign)}"
        return listed(
            [f"{self.label(i)} moves {direction_name(self.problem, i, sign)}" for i in members]
        )

    def already_moving_step(self, run: Run, members: Sequence[int]) -> None:
        limits, _ = self._friction_limits(members, sliding=True)
        if not limits:
            return
        rubbing = [i for i in members if self.chain.drag[i]]
        self.add(
            "Point friction against the motion",
            (
                ("The block is" if self.count == 1 else f"{self.label_all(members)} are")
                + " already moving, so this is sliding friction. It points the other way: "
                + (
                    direction_name(self.problem, 0, -run.direction)
                    if self.count == 1
                    else self.ways(rubbing, -run.direction)
                )
                + ".",
                *limits,
            ),
            members,
        )

    def _equation(self, index: int, run: Run) -> list[_Term]:
        """Every forward force on one block of a moving run, ropes as symbols."""
        terms = list(self.terms(index))
        if self.chain.drag[index]:
            terms.append(
                _Term(symbol(self.problem, "f", index), -run.direction * self.chain.drag[index])
            )
        return terms

    def newton_step(self, run: Run, members: Sequence[int]) -> None:
        lines = []
        limits, _ = self._friction_limits(members, sliding=True)
        if limits and not self.velocity:
            lines.append("Now it slides, so friction is the sliding friction, against the motion:")
            lines += limits
        parts: list[_Term] = []
        for index in members:
            terms = self._equation(index, run)
            parts += terms
            if len(members) > 1:
                pulls = ""
                if index > run.first:
                    pulls += f" − {rope_symbol(self.problem, index)}"
                if index < run.last:
                    pulls += f" + {rope_symbol(self.problem, index + 1)}"
                text = _signed_sum(terms) if terms else ""
                pulls = pulls if terms else pulls.strip().replace("− ", "−", 1).removeprefix("+ ")
                lines.append(
                    f"{self.label(index)}: {text}{pulls} = "
                    f"{quantity(self.chain.mass[index], 'kg')} × a"
                )
        mass = sum(self.chain.mass[i] for i in members)
        total = sum(term.value for term in parts)
        if len(members) > 1:
            lines.append(
                "Add these up. Each rope pulls one block forwards and the next one backwards, "
                "so its tension cancels:"
            )
        else:
            lines.append(f"{_signed_sum(parts)} = m·a")
        lines.append(
            f"{_signed_sum(parts, values=True)} = {quantity(mass, 'kg')} × a"
            if parts
            else f"0 = {quantity(mass, 'kg')} × a"
        )
        a = run.acceleration
        lines.append(f"a = {newtons(total)} / {quantity(mass, 'kg')} = {quantity(a, ACCELERATION)}")
        if abs(a) <= 1e-12:
            lines.append("The forces balance, so the speed stays the same.")
        elif self.velocity:
            slowing = a * self.velocity < 0
            lines.append(
                "It points against the motion, so the speed goes down."
                if slowing
                else "It points along the motion, so the speed goes up."
            )
        else:
            lines.append(f"So {self.moves(members, a)}.")
        self.add("Use F = ma", lines, members)

    def tension_step(self, run: Run, members: Sequence[int]) -> None:
        if len(members) < 2:
            return
        unsure = [
            link
            for link in range(run.first + 1, run.last + 1)
            if _wide(self.outcome.tension_range[link], self.chain.tolerance)
        ]
        lines = []
        if unsure:
            for link in range(run.first + 1, run.last + 1):
                lines.append(f"{rope_symbol(self.problem, link)}: {self.link_value(link)}")
            for index in members:
                if self.chain.grip[index]:
                    lines.append(
                        f"{symbol(self.problem, 'f', index)}: {self.friction_value(index)}"
                    )
            lines.append(
                "Several blocks can grip, and Newton's laws do not say how they share the work. "
                "Any tension in this range keeps everything still; the picture shows the case "
                "where each gives the same fraction of its limit."
            )
            self.add("Find the tension: here only a range", lines, members)
            return
        # Work from whichever end gives the shorter sum, as one would on paper.
        a = run.acceleration
        for link in range(run.last, run.first, -1):
            index = link  # the block just after this rope
            tension = self.outcome.tension[link]
            terms = self.terms(index)
            rub = self.outcome.friction[index]
            if abs(rub) > self.chain.tolerance:
                terms = [*terms, _Term(symbol(self.problem, "f", index), rub)]
            if link < run.last:
                terms = [
                    *terms,
                    _Term(rope_symbol(self.problem, link + 1), self.outcome.tension[link + 1]),
                ]
            name = rope_symbol(self.problem, link)
            m = self.chain.mass[index]
            left = _signed_sum(terms, values=True)
            if run.direction:
                lines.append(
                    f"From {self.label(index)}: {left} − {name} = {quantity(m, 'kg')} × "
                    f"{_bracketed(a)}, so {name} = {newtons(tension)}"
                )
            else:
                lines.append(
                    f"From {self.label(index)}: {left} − {name} = 0, so {name} = {newtons(tension)}"
                )
        first = run.first
        check = [*self.terms(first)]
        if abs(self.outcome.friction[first]) > self.chain.tolerance:
            check.append(_Term("", self.outcome.friction[first]))
        check.append(_Term("", self.outcome.tension[first + 1]))
        total = _tidy(sum(term.value for term in check), self.chain.tolerance)
        lines.append(
            f"Check with {self.label(first)}: "
            f"{_signed_sum(check, values=True)} = {newtons(total)}, "
            f"and m·a = {quantity(self.chain.mass[first], 'kg')} × {_bracketed(a)} = "
            f"{newtons(self.chain.mass[first] * a)} ✓"
        )
        ropes = "tension" if len(members) == 2 else "tensions"
        self.add(f"Find the {ropes}", lines, members)

    def held_step(self, run: Run, members: Sequence[int]) -> None:
        """Blocks held by a wall: through a rope, or through a spring that finds its own length."""
        problem = self.problem
        tie = problem.tie
        assert tie is not None
        link = 0 if problem.start is not None else self.count
        drive = total_drive(self.chain, run.first, run.last)
        grip = total_grip(self.chain, run.first, run.last)
        low, high = self.outcome.tension_range[link]
        wide = _wide((low, high), self.chain.tolerance)
        lines = []
        if tie.stiffness is None:
            name = rope_symbol(problem, link)
            lines.append("The rope to the wall holds everything still, so a = 0.")
            if grip:
                limits, _ = self._friction_limits(members, sliding=False)
                lines += limits
            if wide:
                lines.append(
                    f"Friction and the rope share {newtons(abs(drive))}, and Newton's laws do not "
                    f"say how: {name} is {self.link_value(link)}."
                )
                lines.append(
                    "The picture shows friction giving all it can and the rope only the rest."
                )
            else:
                lines.append(f"{name} = {newtons(self.outcome.tension[link])}")
            for other in range(run.first + 1, run.last + 1):
                lines.append(f"{rope_symbol(problem, other)}: {self.link_value(other)}")
            self.add("Find the tension", lines, members)
            return
        stretch = self.analysis.stretch or 0.0
        k = quantity(tie.stiffness, "N/m")
        word = "squashed" if stretch < 0 else "stretched"
        lines.append(
            "At rest the spring balances the other forces"
            + (" (leaving friction out): " if grip else ": ")
            + f"k·x = {newtons(abs(drive))}"
        )
        lines.append(
            f"x = {newtons(abs(drive))} / {k} = {quantity(abs(stretch), 'm')}"
            + (f" {word}" if stretch else "")
        )
        if self.analysis.stretch_range is not None:
            limits, most = self._friction_limits(members, sliding=False)
            lines += limits
            least, longest = self.analysis.stretch_range
            lines.append(
                f"Friction can hold up to {newtons(most)} either way, so it also stays still at "
                f"any stretch from {quantity(least, 'm')} to {quantity(longest, 'm')}"
                + (" (negative means squashed)." if least < 0 else ".")
            )
        for other in range(run.first + 1, run.last + 1):
            lines.append(f"{rope_symbol(problem, other)}: {self.link_value(other)}")
        self.add("Find how far the spring stretches", lines, members)
        if not any(self.chain.drag[i] for i in members):
            self.period_step(members)

    def period_step(self, members: Sequence[int]) -> None:
        tie = self.problem.tie
        assert tie is not None and tie.stiffness is not None
        mass = sum(self.chain.mass[i] for i in members)
        period = 2 * math.pi * math.sqrt(mass / tie.stiffness)
        self.add(
            "Find the period of its swing",
            (
                "Moved from there and let go, it swings to and fro about that point:",
                f"T = 2π·√(m/k) = 2π × √({quantity(mass, 'kg')} / {quantity(tie.stiffness, 'N/m')})"
                f" = {quantity(period, 's')}",
            ),
            members,
        )

    # ----- What happens afterwards ------------------------------------------------------------

    def motion_steps(self) -> None:
        motion = self.motion
        if not motion.moves:
            if self.problem.after is not None:
                self.add("Look ahead", ("Nothing moves, so it is still in the same place.",))
            return
        if any(line.omega for stage in motion.stages for line in stage.lines):
            self.spring_motion_step()
        elif len(motion.stages) > 1 or motion.ending:
            self.stages_step()
        if self.problem.after is not None:
            self.after_step()

    def _stage_line(self, stage: Stage, run: Run) -> str:
        line = stage.lines[run.first]
        who = self.label_all(list(run.members))
        several = len(run.members) > 1
        since = f"From t = {quantity(stage.start, 's')}: " if stage.start else ""
        who = who if since else who[0].upper() + who[1:]
        if not run.direction:
            chain = stage.analysis.chain
            drive = abs(total_drive(chain, run.first, run.last))
            grip = total_grip(chain, run.first, run.last)
            why = f" ({newtons(drive)} is within the limit of {newtons(grip)})" if grip else ""
            return f"{since}{who} {'stay' if several else 'stays'} at rest{why}."
        v, a = line.velocity, line.acceleration
        if v * a < 0:
            stop = line.stops()
            return (
                f"{since}{who} {'slow' if several else 'slows'} down from "
                f"{quantity(abs(v), 'm/s')} and {'stop' if several else 'stops'} after v/a = "
                f"{quantity(abs(v), 'm/s')} / {quantity(abs(a), ACCELERATION)} = "
                f"{quantity(stop, 's')}, having moved v²/(2a) = "
                f"{quantity(v * v / (2 * abs(a)), 'm')}."
            )
        way = self.moves(list(run.members), run.direction)
        way = way if since else way[0].upper() + way[1:]
        if stage.start and not v:
            drive = abs(total_drive(stage.analysis.chain, run.first, run.last))
            grip = total_grip(stage.analysis.chain, run.first, run.last)
            limit = f", more than the friction limit of {newtons(grip)}" if grip else ""
            way = f"the forces along the motion are {newtons(drive)}{limit}, so {way}"
        if not a:
            return f"{since}{way} at a steady {quantity(abs(v), 'm/s')}."
        return f"{since}{way}, speeding up with a = {quantity(abs(a), ACCELERATION)}."

    def stages_step(self) -> None:
        lines = []
        stages = self.motion.stages
        for stage in stages[:_TOLD]:
            seen = stage.analysis.outcome.runs
            lines += [self._stage_line(stage, run) for run in seen]
        if len(stages) > _TOLD:
            lines.append(f"It goes on like this for {len(stages) - _TOLD} more stages.")
        if any(
            not tight for stage in stages for tight in stage.analysis.outcome.tight[1 : self.count]
        ):
            lines.append(
                "With a slack rope the blocks draw nearer to each other. This holds until they "
                "touch, which depends on how long the rope is."
            )
        if self.motion.ending:
            lines.append(f"t = {quantity(stages[-1].end, 's')}: {self.motion.ending}")
        self.add("Follow what happens next", lines)

    def spring_motion_step(self) -> None:
        motion, problem = self.motion, self.problem
        tie = problem.tie
        assert tie is not None and tie.stiffness is not None and tie.stretch is not None
        block = 0 if problem.start is not None else self.count - 1
        lines = []
        stage = next(s for s in motion.stages if s.lines[block].omega)
        line = stage.lines[block]
        run = stage.analysis.outcome.run_of(block)
        mass = sum(self.chain.mass[i] for i in run.members)
        lines.append(
            "The spring's pull changes as the block moves, so a = "
            f"{quantity(line.acceleration, ACCELERATION)} holds only at the start. "
            "The block swings with period"
        )
        lines.append(
            f"T = 2π·√(m/k) = 2π × √({quantity(mass, 'kg')} / {quantity(tie.stiffness, 'N/m')}) = "
            f"{quantity(2 * math.pi / line.omega, 's')}"
        )
        amplitude = math.hypot(line.acceleration / line.omega**2, line.velocity / line.omega)
        top = amplitude * line.omega
        if not any(self.chain.drag[i] for i in run.members):
            lines.append(
                f"It goes {quantity(amplitude, 'm')} either side of its middle point (the "
                "amplitude A), and is fastest there: "
                f"A·2π/T = {quantity(top, 'm/s')}"
            )
        else:
            lost = 2 * sum(self.chain.drag[i] for i in run.members) / tie.stiffness
            lines.append(
                f"Friction shortens every half swing by 2f/k = {quantity(lost, 'm')}, until the "
                "spring is too weak to start it again."
            )
            rests = motion.comes_to_rest
            if rests:
                position = motion.at(rests).position[block]
                sign = 1 if problem.start is not None else -1
                final = tie.stretch + sign * position
                word = "squashed" if final < 0 else "stretched"
                lines.append(
                    f"It comes to rest for good after {quantity(rests, 's')}, with the spring "
                    f"{word} {quantity(abs(final), 'm')}."
                )
        if motion.ending:
            lines.append(f"t = {quantity(motion.stages[-1].end, 's')}: {motion.ending}")
        self.add("Follow the swing", lines, list(run.members))

    def after_step(self) -> None:
        after = self.problem.after
        assert after is not None
        motion = self.motion
        when: float | None = after.amount
        if after.unit == "m":
            when = motion.when_travelled(after.amount)
        moved = "it has moved " if after.unit == "m" else ""
        title = f"Look at the moment after {moved}{number(after.amount)} {after.unit}"
        if when is None or (motion.ending and when > motion.stages[-1].end * (1 + 1e-9)):
            furthest = max(
                abs(line.at(min(stage.end, 1e6) - stage.start)[0])
                for stage in motion.stages
                for line in stage.lines
            )
            self.add(
                title,
                (
                    f"It never gets that far: {quantity(furthest, 'm')} is the furthest it goes."
                    if when is None and not motion.ending
                    else "The motion cannot be followed that far.",
                ),
            )
            return
        moment = motion.at(when)
        first = motion.stages[0]
        lines = []
        for run in first.analysis.outcome.runs:
            line = first.lines[run.first]
            who = (
                "" if len(first.analysis.outcome.runs) == 1 else f"{self.label_all(run.members)}: "
            )
            v0, a = line.velocity, line.acceleration
            if when <= first.end * (1 + 1e-9) and not line.omega and run.direction:
                start = f"{quantity(v0, 'm/s')} + " if v0 else ""
                shown = _bracketed(a)
                if after.unit == "s":
                    t = quantity(when, "s")
                    lines.append(
                        f"{who}v = {'v₀ + ' if v0 else ''}a·t = {start}{shown} × {t} = "
                        f"{quantity(moment.velocity[run.first], 'm/s')}"
                    )
                    begin = f"{quantity(v0, 'm/s')} × {t} + " if v0 else ""
                    lines.append(
                        f"{who}s = {'v₀·t + ' if v0 else ''}½·a·t² = {begin}½ × {shown} × ({t})² = "
                        f"{quantity(moment.position[run.first], 'm')}"
                    )
                else:
                    begin = f"({quantity(v0, 'm/s')})² + " if v0 else ""
                    travelled = moment.position[run.first]
                    lines.append(
                        f"{who}v² = {'v₀² + ' if v0 else ''}2·a·s = {begin}2 × {shown} × "
                        f"{_bracketed(travelled, 'm')}, so the speed is "
                        f"{quantity(abs(moment.velocity[run.first]), 'm/s')}"
                    )
                    lines.append(f"{who}It takes {quantity(when, 's')}.")
            else:
                lines.append(
                    f"{who}At t = {quantity(when, 's')}: v = "
                    f"{quantity(moment.velocity[run.first], 'm/s')}, and it is "
                    f"{quantity(moment.position[run.first], 'm')} from its starting point."
                )
        lines.append(f"Positive means {self.ways(range(self.count), 1)}.")
        self.add(title, lines)

    # ----- Answers ----------------------------------------------------------------------------

    def link_value(self, link: int) -> str:
        return _ranged(
            self.outcome.tension[link], self.outcome.tension_range[link], self.chain.tolerance
        )

    def friction_value(self, index: int) -> str:
        block = self.problem.blocks[index]
        if block.place is Place.HANGING:
            return "–"
        low, high = self.outcome.friction_range[index]
        if _wide((low, high), self.chain.tolerance):
            forwards = direction_name(self.problem, index, 1)
            backwards = direction_name(self.problem, index, -1)
            low, high = _tidy(low, self.chain.tolerance), _tidy(high, self.chain.tolerance)
            if low >= 0:
                return f"{number(low)} to {newtons(high)} {forwards}"
            if high <= 0:
                return f"{number(-high)} to {newtons(-low)} {backwards}"
            return f"up to {newtons(-low)} {backwards} or {newtons(high)} {forwards}"
        value = self.outcome.friction[index]
        if abs(value) <= self.chain.tolerance:
            return "0 N"
        return f"{newtons(abs(value))} {direction_name(self.problem, index, value)}"

    def rows(self) -> tuple[BlockRow, ...]:
        rows = []
        for index, block in enumerate(self.problem.blocks):
            run = self.outcome.run_of(index)
            a = run.acceleration
            if not run.direction:
                moves = "stays at rest"
            elif self.velocity:
                moves = direction_name(self.problem, index, run.direction)
                if a:
                    moves += ", slowing down" if a * run.direction < 0 else ", speeding up"
            else:
                moves = direction_name(self.problem, index, run.direction)
            rows.append(
                BlockRow(
                    block.name,
                    quantity(block.mass, "kg"),
                    "–" if block.place is Place.HANGING else newtons(self.analysis.normal[index]),
                    self.friction_value(index),
                    quantity(abs(a), ACCELERATION),
                    moves,
                )
            )
        return tuple(rows)

    def links(self) -> tuple[LinkRow, ...]:
        rows = []
        tie = self.problem.tie
        for link in range(self.count + 1):
            at_wall = link in (0, self.count)
            if at_wall:
                if tie is None or (link == 0) != (self.problem.start is not None):
                    continue
                if tie.is_spring:
                    stretch = self.analysis.stretch or 0.0
                    assert tie.stiffness is not None
                    word = "squashed" if stretch < 0 else "stretched"
                    rows.append(
                        LinkRow(
                            "Spring",
                            f"{newtons(tie.stiffness * abs(stretch))}, {word} "
                            f"{quantity(abs(stretch), 'm')}",
                        )
                    )
                    continue
            slack = not self.outcome.tight[link]
            ends = (
                "to the wall"
                if at_wall
                else f"{self.problem.blocks[link - 1].name}–{self.problem.blocks[link].name}"
            )
            rows.append(
                LinkRow(
                    f"Rope {ends}, {rope_symbol(self.problem, link)}",
                    "0 N (slack)" if slack else self.link_value(link),
                )
            )
        return tuple(rows)

    def headline(self) -> str:
        runs = self.outcome.runs
        if self.analysis.at_rest:
            return "At rest" if self.count == 1 else "Everything stays at rest"
        parts = []
        for run in runs:
            members = list(run.members)
            if not run.direction:
                parts.append(f"{self.label_all(members)} at rest")
                continue
            a = quantity(abs(run.acceleration), ACCELERATION)
            way = self.ways(members, run.direction)
            if self.velocity and run.acceleration * run.direction < 0:
                parts.append(f"{way}, slowing down at {a}")
            elif not run.acceleration:
                parts.append(f"{way} at a steady speed")
            else:
                parts.append(f"{way}, a = {a}")
        text = "; ".join(parts)
        return text[0].upper() + text[1:]

    def solve(self) -> WorkedSolution:
        self.normal_step()
        self.direction_step()
        self.slack_step()
        for run in self.outcome.runs:
            self.run_steps(run)
        self.motion_steps()
        return WorkedSolution(
            self.headline(), tuple(self.steps), self.rows(), self.links(), self.motion
        )


def _bracketed(value: float, unit: str = ACCELERATION) -> str:
    text = quantity(value, unit)
    return f"({text})" if value < 0 else text


def _tidy(value: float, tolerance: float) -> float:
    return 0.0 if abs(value) <= tolerance else value


def _wide(allowed: tuple[float, float], tolerance: float) -> bool:
    return allowed[1] - allowed[0] > 10 * tolerance


def _ranged(value: float, allowed: tuple[float, float], tolerance: float) -> str:
    if _wide(allowed, tolerance):
        return f"{number(allowed[0])} to {newtons(allowed[1])}"
    return newtons(value)


def solve_by_hand(problem: Problem) -> WorkedSolution:
    """Every step and answer. Raises ProblemError if the problem has none."""
    return _Writer(simulate(problem)).solve()
