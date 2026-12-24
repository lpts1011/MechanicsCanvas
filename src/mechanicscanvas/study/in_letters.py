"""Problems with letters: the answer is a formula.

Sample values decide which way things move; the formula is then written for that case, with
the condition for it. Every formula is compared with the numerical solver at the sample
values before it is shown. If only the masses were left out and they cancel, the formula
turns into a number after all.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import replace

from mechanicscanvas.domain.problem import (
    Place,
    Problem,
    ProblemError,
    direction_name,
    start_direction,
    start_velocity,
)
from mechanicscanvas.domain.values import is_letter
from mechanicscanvas.formatting import final, fraction, number, quantity
from mechanicscanvas.solver.chain import run_forces, total_drive, total_grip
from mechanicscanvas.solver.forces import analyse, rope_symbol, symbol
from mechanicscanvas.solver.motion import Motion, simulate

from .algebra import (
    Ratio,
    Sum,
    _common,
    _plain_sum,
    _without,
    ratio,
    ratio_text,
    sum_text,
    with_numbers,
)
from .equations import Equations
from .settle import Settled
from .solution import Answer, BlockRow, LinkRow, Solution, Step, mark_asked
from .worked import _HINTS, ACCELERATION, Words, _Writer, bodies, capital, listed


def solve_in_letters(problem: Problem, settled: Settled) -> Solution:
    writer = _Letters(settled)
    return writer.solve(problem, settled)


def start_velocity_of(problem: Problem) -> float:
    """The start speed as it was typed, letter or number."""
    return next((block.speed for block in problem.blocks if block.speed), 0.0)


class _Letters(Words):
    def __init__(self, settled: Settled) -> None:
        super().__init__(settled.problem)
        self.eq = Equations(self.problem)
        self.steps: list[Step] = []
        self.answers: list[Answer] = []
        self.members = range(self.count)
        problem = self.problem
        self.analysis = analyse(problem)
        chain = self.analysis.chain
        if not all(self.analysis.outcome.tight[1 : self.count]):
            raise ProblemError(
                "With letters, this app needs blocks that keep together. Here a rope would go slack; "
                "put numbers in to see each part move."
            )
        #: One block that hangs from a spring or lies still on one, with nothing else about.
        self.swings = self._only_a_spring(problem)
        if problem.tie is not None and not self.swings:
            raise ProblemError(
                "With letters, this app can work out one block on a spring, with no friction and no "
                "other force. Put numbers in for the rest."
            )
        drive = total_drive(chain, 0, self.count - 1)
        self.direction = start_direction(problem) or (
            1 if drive > chain.tolerance else -1 if drive < -chain.tolerance else 0
        )
        self.assumed = False
        #: The acceleration along the motion, once it is found.
        self.along: Ratio | None = None
        rests = self.analysis.at_rest and not start_direction(problem)
        #: Friction and the slope are numbers, so whether it slides is certain.
        certain = not any(
            is_letter(value) for b in problem.blocks for value in (b.static, b.kinetic, b.angle)
        ) and (self.count == 1 and not problem.blocks[0].forces and not problem.blocks[0].drags)
        if (
            rests
            and not certain
            and total_grip(chain, 0, self.count - 1)
            and "f" not in problem.find
        ):
            self.assumed, rests = True, False
        self.rests = rests

    @staticmethod
    def _only_a_spring(problem: Problem) -> bool:
        block, tie = problem.blocks[0], problem.tie
        return (
            tie is not None
            and tie.is_spring
            and tie.stretch is None
            and tie.natural is None
            and len(problem.blocks) == 1
            and not (block.forces or block.drags or block.static or block.kinetic or block.speed)
            and problem.unknown is None
            and problem.given is None
            and problem.after is None
        )

    def _is_number(self, names: set[str]) -> bool:
        return not names & set(self.eq.samples)

    def result(self, found: Ratio, of: str) -> tuple[str, float | None]:
        """A formula, or the number it comes to when every letter in it is known."""
        if self._is_number(found.symbols()):
            value = found.value(self.eq.values)
            if found.symbols() == {"g"}:
                # The masses were letters, so the question may well want "in terms of g".
                return f"{ratio_text(found)} = {final(value, of)}", value
            return final(value, of), value
        return ratio_text(found), None

    def line(self, name: str, found: Ratio, of: str) -> str:
        text = f"{name} = {ratio_text(found)}"
        if self._is_number(found.symbols()):
            value = found.value(self.eq.values)
            if found.symbols():
                text += f" = {quantity(value, of)}"
        return text

    def add(self, title: str, lines: Sequence[str], kind: str) -> None:
        self.steps.append(
            Step(title, tuple(lines), tuple(self.members), _HINTS.get(kind, ""), kind)
        )

    def solve(self, problem: Problem, settled: Settled) -> Solution:
        self.answers += settled.answers
        if not settled.found:
            self._normal()
            if self.count > 1:
                self.add(
                    "Choose which way counts as positive",
                    (
                        "Joined blocks have the same speed and the same size of acceleration.",
                        f"Positive: {self.ways(self.members, self.direction or 1)}.",
                    ),
                    "positive",
                )
            if self.swings:
                pass
            elif self.rests:
                self._at_rest()
            else:
                self._newton()
        if self.swings:
            self._on_a_spring()
        elif not self.rests or self.count > 1:
            self._tensions()
        headline = self._headline(settled)
        self._afterwards()
        analysis = self.analysis
        if self.assumed:
            analysis = analyse(self.problem, moving=[self.direction] * self.count)
        still = simulate(replace(self.problem, given=None)) if not self.assumed else None
        motion: Motion | None = None if self.rests else still
        usual = tuple(a.key for a in settled.answers if a.asked) or (
            ("x", "period")
            if self.swings
            else ("a", "T", "C")
            if not self.rests
            else ("f", "T", "C")
        )
        return Solution(
            case=problem,
            solved=self.problem,
            headline=headline,
            answers=tuple(mark_asked(self.answers, problem.find, usual)),
            steps=(*settled.steps, *self.steps),
            bodies=bodies(analysis),
            rows=self._rows(),
            links=tuple(
                LinkRow(f"{capital(self.link_name(k))}, {rope_symbol(self.problem, k)}", a.text)
                for k, a in zip(
                    range(1, self.count), [a for a in self.answers if a.key in "TC"], strict=False
                )
            ),
            motion=motion if motion is not None and motion.moves else None,
            in_letters=True,
        )

    def _on_a_spring(self) -> None:
        """How far a load stretches a spring, and the period of its swing."""
        drive, mass, stiffness = self.eq.drive(0), self.eq.mass(0), self.eq.stiffness()
        everything = self.eq.everything
        if drive:
            if drive.value(everything) < 0:
                drive = -drive
            found = ratio(drive, stiffness)
            stretch = self.analysis.stretch or 0.0
            self._compare(found.value(everything), abs(stretch))
            self.add(
                "Find how far the spring stretches",
                (
                    f"At rest the spring balances the pull along it: k x = {sum_text(drive)}",
                    self.line("x", found, "m"),
                ),
                "tension",
            )
            word = "squashed" if stretch < 0 else "stretched"
            text, value = self.result(found, "m")
            self.answers.append(Answer("x", f"spring {word} by", "x", text, value, "m"))
        text = f"2π √({ratio_text(ratio(mass, stiffness))})"
        self.add(
            "Find the period of its swing",
            (
                "Moved from there and let go, it swings to and fro about that point:",
                f"T = {text}",
            ),
            "period",
        )
        self.answers.append(Answer("period", "period of the swing", "T", text, None, "s"))

    def _afterwards(self) -> None:
        """Speeds, distances and times, when the acceleration is a number although the mass is not."""
        problem = self.problem
        if problem.after is None and problem.ground is None and not start_velocity(problem):
            return
        if (
            problem.after is None
            and problem.ground is None
            and is_letter(start_velocity_of(problem))
        ):
            self._stops()
            return
        known = any(answer.key == "a" and answer.value is not None for answer in self.answers)
        if not known or self.rests or is_letter(start_velocity_of(problem)):
            if problem.after is not None or problem.ground is not None:
                raise ProblemError("Put numbers in to ask about a certain moment.")
            return
        writer = _Writer(simulate(problem))
        writer.massless = True
        writer.motion_steps()
        self.steps += writer.steps
        self.answers += writer.later

    def _stops(self) -> None:
        """How far and how long it goes on, if it slows down: ``v²/(2 μ g)``."""
        a = self.along
        if a is None or a.value(self.eq.everything) >= 0:
            return
        slowing = -a
        block = next(i for i, b in enumerate(self.problem.blocks) if b.speed)
        u = self.eq.speed(block)
        far = ratio(u * u * slowing.below, slowing.above.scaled(2))
        time = ratio(u * slowing.below, slowing.above)
        size = abs(start_velocity(self.problem))
        rate = slowing.value(self.eq.everything)
        self._compare(far.value(self.eq.everything), size**2 / (2 * rate))
        self._compare(time.value(self.eq.everything), size / rate)
        name = sum_text(u)
        self.add(
            "Find where it stops",
            (
                f"It slows down from {name} to 0 at {ratio_text(slowing)}.",
                f"0 = {name}² − 2 a s, so s = {fraction(f'{name}²', '2 a')} = {ratio_text(far)}",
                f"0 = {name} − a t, so t = {fraction(name, 'a')} = {ratio_text(time)}",
            ),
            "motion",
        )
        for key, what, found, of in (
            ("s", "distance before it stops", far, "m"),
            ("t", "time until it stops", time, "s"),
        ):
            text, value = self.result(found, of)
            self.answers.append(Answer(key, what, key, text, value, of))

    def _headline(self, settled: Settled) -> str:
        if settled.found:
            first = settled.answers[0]
            return f"{first.symbol} = {first.text}"
        if self.swings:
            wanted = "period" if "period" in self.problem.find else "x"
            answer = next((a for a in self.answers if a.key == wanted), self.answers[-1])
            return f"{answer.symbol} = {answer.text}"
        if self.rests:
            return "It stays at rest" if self.count == 1 else "Everything stays at rest"
        a = next(answer for answer in self.answers if answer.key == "a")
        way = capital(self.moves(self.members, self.direction))
        if (
            start_velocity(self.problem)
            and a.value != 0.0
            and a.detail != self.ways(self.members, self.direction)
        ):
            return f"{way}, slowing down at {a.text}"
        return f"{way}, a = {a.text}"

    def _normal(self) -> None:
        lines = []
        for index, block in enumerate(self.problem.blocks):
            if block.place is Place.HANGING:
                continue
            normal = self.eq.normal(index)
            name = symbol(self.problem, "N", index)
            text = f"{name} = {_plain_sum(normal)}"
            value = None
            if self._is_number(normal.symbols()):
                value = normal.value(self.eq.values)
                text += f" = {quantity(value, 'N')}"
            lines.append(text)
            on = "" if self.count == 1 else f" on {block.name}"
            shown = final(value, "N") if value is not None else sum_text(normal)
            self.answers.append(Answer("N", f"normal force{on}", name, shown, value, "N"))
        if lines:
            self.add(
                "Resolve at right angles to the surface",
                ("Nothing accelerates into or off a surface, so those forces balance:", *lines),
                "normal",
            )

    def _at_rest(self) -> None:
        """One block on a rough slope whose friction is certainly enough."""
        lines = []
        drive = self.eq.total(self.members, 0)
        chain = self.analysis.chain
        needed = drive if total_drive(chain, 0, self.count - 1) > 0 else -drive
        grip = Sum()
        for index in self.members:
            grip = grip + self.eq.opposing(index, sliding=False)
        name = symbol(self.problem, "f", 0)
        lines.append(f"To stay at rest, friction has to supply {name} = {sum_text(needed)}")
        lines.append(f"The most it can supply is μ N = {sum_text(grip)}")
        common = _common((*needed.terms, *grip.terms)) if needed else {}
        if needed:
            low, high = _without(needed, common), _without(grip, common)
            if self._is_number(low.symbols() | high.symbols()):
                values = self.eq.values
                lines.append(
                    f"m g is in both, so compare the rest: {with_numbers(low, values)} < "
                    f"{with_numbers(high, values)}. It stays at rest whatever its mass is."
                )
        self.add("Suppose it stays at rest", lines, "rest")
        self.answers.append(
            Answer(
                "f",
                "friction",
                name,
                sum_text(needed),
                None,
                "N",
                direction_name(self.problem, 0, -self.direction) if self.direction else "",
            )
        )
        self.answers.append(
            Answer("a", "acceleration", "a", final(0.0, ACCELERATION), 0.0, ACCELERATION)
        )

    def _newton(self) -> None:
        d = self.direction
        lines = []
        rough = [
            i for i in self.members if self.eq.coefficient(i, sliding=True) or self.eq.drags(i)
        ]
        if start_direction(self.problem) and rough:
            lines.append(
                f"It is moving {self.ways(self.members, d)}, so friction points the other way."
            )
        elif self.assumed:
            lines.append(
                f"Take it that {self.moves(self.members, d)}; friction then points the other way."
            )
        for index in rough:
            friction = self.eq.friction(index, sliding=True)
            if not friction:
                continue
            name = symbol(self.problem, "f", index)
            lines.append(
                f"{name} = {self._mu(index)} {symbol(self.problem, 'N', index)} = {_plain_sum(friction)}"
            )
            on = "" if self.count == 1 else f" on {self.problem.blocks[index].name}"
            self.answers.append(
                Answer(
                    "f",
                    f"friction{on}",
                    name,
                    sum_text(friction),
                    None,
                    "N",
                    direction_name(self.problem, index, -d),
                )
            )
        for index in self.members:
            total = (self.eq.drive(index) - self.eq.opposing(index).scaled(d)).scaled(d or 1)
            text = _plain_sum(total) if total else ""
            for link, side in ((index, 1), (index + 1, -1)):
                if link in (0, self.count):
                    continue
                sign, name = self.on_link(link, side * (d or 1))
                text = f"{text} {sign} {name}" if text else (name if sign == "+" else f"−{name}")
            prefix = "" if self.count == 1 else f"{self.label(index)}: "
            lines.append(f"{prefix}{text or '0'} = {sum_text(self.eq.mass(index))} a")
        if self.count > 1:
            lines.append("Add these equations; the forces between the blocks cancel.")
        whole = self.eq.total(self.members, d).scaled(d or 1)
        a = ratio(whole, self.eq.total_mass(self.members))
        self._compare(
            a.value(self.eq.everything),
            run_forces(self.analysis.chain, 0, self.count - 1, d)[0] * (d or 1),
        )
        lines.append(self.line("a", a, ACCELERATION))
        masses = {name for i in self.members for name in self.eq.mass(i).symbols()}
        if not a.symbols() & masses and masses:
            lines.append("The mass has cancelled: every mass gives the same acceleration.")
        self.along = a
        condition = self._condition(whole)
        if condition and not self._is_number(a.symbols()):
            lines.append(f"This is the case where {condition}.")
        if start_direction(self.problem) and a.value(self.eq.everything) < 0:
            lines.append("It points against the motion, so the speed goes down.")
        self.add("Use Newton's second law along the motion", lines, "newton")
        text, value = self.result(a, ACCELERATION)
        way = self.ways(self.members, d or 1)
        if value is None and start_direction(self.problem) and a.value(self.eq.everything) < 0:
            text, way = ratio_text(-a), self.ways(self.members, -d)
        if value is not None and value < 0:
            text, value, way = final(-value, ACCELERATION), -value, self.ways(self.members, -d)
        self.answers.insert(0, Answer("a", "acceleration", "a", text, value, ACCELERATION, way))

    def _mu(self, index: int) -> str:
        block = self.problem.blocks[index]
        return "μ" if block.static == block.kinetic else "μk"

    def _condition(self, total: Sum) -> str:
        """What has to be true for the motion to go this way, such as ``m₂ > m₁``."""
        plus = [(p, v) for p, v in total.terms if v > 0]
        minus = [(p, -v) for p, v in total.terms if v < 0]
        if not plus or not minus:
            return ""
        common = _common(total.terms)
        more, less = _without(Sum(tuple(plus)), common), _without(Sum(tuple(minus)), common)
        return f"{_plain_sum(more)} > {_plain_sum(less)}"

    def _tensions(self) -> None:
        if self.count < 2:
            return
        d = self.direction
        lines = []
        moving = not self.rests
        chain = self.analysis.chain
        _, _, pulls = run_forces(chain, 0, self.count - 1, d if moving else 0)
        steady = start_direction(self.problem) or self.problem.given is not None
        for link in range(1, self.count):
            found = self.eq.link(self.members, d if moving else 0, link - 1)
            if self.pushes(link):
                found = -found
            size = abs(pulls[link - 1])
            self._compare(abs(found.value(self.eq.everything)), size)
            name = rope_symbol(self.problem, link)
            before = [self.label(i) for i in range(link)]
            lines.append(f"From {listed(before)}: {self.line(name, found, 'N')}")
            text, value = self.result(found, "N")
            what = "contact force" if self.pushes(link) else "tension"
            where = "" if self.count == 2 else f" in the {self.link_name(link)}"
            key = "C" if self.pushes(link) else "T"
            self.answers.append(Answer(key, f"{what}{where}", name, text, value, "N"))
        del steady
        self.add("Find the forces between the blocks", lines, "tension")

    def _compare(self, formula: float, solver: float) -> None:
        """A formula that disagrees with the numerical solver is not shown."""
        if not math.isclose(formula, solver, rel_tol=1e-6, abs_tol=1e-7):
            raise ProblemError(
                "The formula for this did not pass its check. Put numbers in to get an answer."
            )

    def _rows(self) -> tuple[BlockRow, ...]:
        rows = []
        a = next((x.text for x in self.answers if x.key == "a"), "0")
        for index, block in enumerate(self.problem.blocks):
            by_name = {x.symbol: x.text for x in self.answers}
            rows.append(
                BlockRow(
                    block.name,
                    quantity(block.mass, "kg") if not is_letter(block.mass) else number(block.mass),
                    by_name.get(symbol(self.problem, "N", index), "–"),
                    by_name.get(symbol(self.problem, "f", index), "–"),
                    a,
                    "stays at rest"
                    if self.rests
                    else direction_name(self.problem, index, self.direction or 1),
                )
            )
        return tuple(rows)
