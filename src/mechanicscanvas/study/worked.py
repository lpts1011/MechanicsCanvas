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
    ProblemError,
    climb,
    direction_name,
    letters,
    start_direction,
    start_velocity,
)
from mechanicscanvas.domain.values import Letter, is_letter
from mechanicscanvas.formatting import (
    final,
    fraction,
    newtons,
    number,
    quantity,
)
from mechanicscanvas.solver.chain import Run, run_forces, total_drive, total_grip
from mechanicscanvas.solver.forces import (
    Analysis,
    analyse,
    drag_symbol,
    rope_symbol,
    symbol,
    unit,
)
from mechanicscanvas.solver.motion import Motion, Stage, simulate

from .algebra import Ratio, Sum, ratio, ratio_text, ratio_with_numbers, sum_text
from .equations import Equations
from .notation import Case
from .settle import settle
from .solution import (
    Answer,
    BlockRow,
    Body,
    FrictionCheck,
    LinkRow,
    Solution,
    Step,
    mark_asked,
)

ACCELERATION = "m/s²"
#: More stages than this are summed up instead of being told one by one.
_TOLD = 4


def solve(case: Case) -> Solution:
    """Every step and answer. Raises ProblemError if the problem has none."""
    try:
        if isinstance(case, Problem):
            return _solve_row(case)
        from .special_worked import solve_special

        return solve_special(case)
    except (OverflowError, ZeroDivisionError):
        raise ProblemError("These numbers are too large or too small to work with.") from None


#: The name used before 1.0.
solve_by_hand = solve


def listed(items: Sequence[str]) -> str:
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def capital(text: str) -> str:
    return text[:1].upper() + text[1:]


def _solve_row(problem: Problem) -> Solution:
    settled = settle(problem)
    solved = settled.problem
    if letters(solved):
        from .in_letters import solve_in_letters

        return solve_in_letters(problem, settled)
    writer = _Writer(simulate(solved))
    writer.write(found=settled.found)
    answers = [*settled.answers]
    known = {answer.key for answer in answers}
    symbols = {answer.symbol for answer in answers}
    others = [a for a in writer.answers() if a.key not in known and a.symbol not in symbols]
    steps, headline, varies = [*settled.steps, *writer.steps], writer.headline(), False
    if problem.given is not None and problem.given.kind == "period":
        # The question is about the swing, not about where it would rest.
        steps = [*settled.steps]
        headline = f"{settled.answers[0].symbol} = {settled.answers[0].text}"
    elif settled.found and settled.limits is None and writer.analysis.at_rest:
        answer = settled.answers[0]
        slips = problem.given is not None and problem.given.kind == "slipping"
        state = "On the point of slipping" if slips else headline
        headline = f"{state}, with {answer.symbol} = {answer.text}"
    if settled.limits is not None:
        from .spread import example_of, spread_out

        others, more, varies = spread_out(problem, settled.limits, solved, others)
        if varies:
            steps = [*settled.steps, *more]
        headline = _rests_for(headline, settled.answers[0])
    answers += others
    usual: tuple[str, ...] = (
        ("a", "T", "C") if not writer.analysis.at_rest else ("f", "T", "C", "x")
    )
    if settled.answers:
        usual = tuple(answer.key for answer in settled.answers if answer.asked) or usual
    elif start_direction(solved) and writer.count == 1 and not problem.after:
        usual = ("a", "stops")
    if problem.after is not None:
        usual = (*usual, "v", "s", "t")
    return Solution(
        case=problem,
        solved=solved,
        headline=headline,
        answers=tuple(mark_asked(answers, problem.find, usual)),
        steps=tuple(steps),
        example=example_of(problem, solved) if varies else "",
        bodies=bodies(writer.analysis),
        # A table has room for one number each, which would be the example's.
        rows=() if varies else writer.rows(),
        links=() if varies else writer.links(),
        friction=None if varies else writer.friction_check,
        motion=writer.motion,
    )


def _rests_for(headline: str, answer: Answer) -> str:
    """``It stays at rest for F of at least 123 N``."""
    if answer.text == "any value":
        return f"{headline}, whatever {answer.symbol} is"
    ends = answer.text.startswith("at ")
    return f"{headline} for {answer.symbol} {'of' if ends else 'from'} {answer.text}"


def bodies(analysis: Analysis) -> tuple[Body, ...]:
    problem = analysis.problem
    found = []
    for index, block in enumerate(problem.blocks):
        ux, uy = unit(problem, index)
        a = analysis.outcome.acceleration[index]
        tilt = None if block.place is Place.HANGING else climb(problem, index)
        found.append(
            Body(
                block.name,
                quantity(block.mass, "kg"),
                analysis.arrows[index],
                tilt,
                (a * ux, a * uy),
                mass=float(block.mass),
            )
        )
    return tuple(found)


@dataclass(frozen=True, slots=True)
class _Later:
    """What the motion adds to the answers."""

    answers: tuple[Answer, ...] = ()


class Words:
    """Ways to name blocks and directions, shared by every writer."""

    def __init__(self, problem: Problem) -> None:
        self.problem = problem
        self.count = len(problem.blocks)

    def label(self, index: int) -> str:
        return "the block" if self.count == 1 else self.problem.blocks[index].name

    def label_all(self, members: Sequence[int]) -> str:
        return listed([self.label(index) for index in members])

    def ways(self, members: Sequence[int], sign: float) -> str:
        """``A up the slope and B downwards``, or ``A and B to the right``."""
        if self.count == 1:
            return direction_name(self.problem, 0, sign)
        return listed([f"{listed(who)} {way}" for way, who in self._by_way(members, sign)])

    def _by_way(self, members: Sequence[int], sign: float) -> list[tuple[str, list[str]]]:
        """Blocks grouped by the direction they go, in the order of the row."""
        groups: list[tuple[str, list[str]]] = []
        for i in members:
            way = direction_name(self.problem, i, sign)
            if groups and groups[-1][0] == way:
                groups[-1][1].append(self.label(i))
            else:
                groups.append((way, [self.label(i)]))
        return groups

    def moves(self, members: Sequence[int], sign: float) -> str:
        verbs = []
        for way, who in self._by_way(members, sign):
            verb = "move" if way.endswith("wards") else "slide"
            verbs.append(f"{listed(who)} {verb}{'s' if len(who) == 1 else ''} {way}")
        return listed(verbs)

    def link_name(self, link: int) -> str:
        """``rope between A and B``, ``contact between A and B`` or ``rope to the wall``."""
        if link in (0, self.count):
            return "rope to the wall"
        kind = {"touch": "contact", "rod": "rod"}.get(self.problem.joints[link - 1], "rope")
        return f"{kind} between {self.label(link - 1)} and {self.label(link)}"

    def pushes(self, link: int) -> bool:
        return link not in (0, self.count) and self.problem.joints[link - 1] == "touch"

    def on_link(self, link: int, side: int) -> tuple[str, str]:
        """Sign and symbol of the link's force on the block after (+1) or before (−1) it."""
        forwards = (side > 0) == self.pushes(link)
        return ("+" if forwards else "−"), rope_symbol(self.problem, link)


_HINTS = {
    "forces": "What touches each block? Everything that touches it can push or pull it. "
    "Then add its weight.",
    "normal": "Does anything accelerate at right angles to the surface? If not, those forces balance.",
    "positive": "Joined blocks share one speed. Choose one direction along the whole row.",
    "rest": "Suppose nothing moves. How much friction would that take, and how much is there?",
    "newton": "Write ΣF = m a along the motion for each block, then add the equations up.",
    "tension": "Choose the block with the fewest forces and write ΣF = m a for it alone.",
    "slack": "A rope can only pull. What would happen if it had to push?",
    "motion": "The forces are constant, so the constant-acceleration equations apply.",
}


class _Writer(Words):
    def __init__(self, motion: Motion) -> None:
        super().__init__(motion.problem)
        self.motion = motion
        self.analysis = motion.stages[0].analysis
        self.chain = self.analysis.chain
        self.outcome = self.analysis.outcome
        self.velocity = start_velocity(self.problem)
        self.direction = start_direction(self.problem)
        self.eq = Equations(self.problem)
        self.steps: list[Step] = []
        self.friction_check: FrictionCheck | None = None
        self.later: list[Answer] = []
        #: The masses were not given, so nothing may be said in newtons.
        self.massless = False

    def add(
        self,
        title: str,
        lines: Sequence[str],
        members: Sequence[int] | None = None,
        kind: str = "",
        hint: str = "",
    ) -> None:
        blocks = tuple(range(self.count) if members is None else members)
        self.steps.append(Step(title, tuple(lines), blocks, hint or _HINTS.get(kind, ""), kind))

    def write(self, *, found: bool = False) -> None:
        """Every step; ``found`` when the forces along the motion were already dealt with."""
        if found:
            self.found_steps()
        else:
            self.forces_step()
            self.normal_step()
            self.direction_step()
            self.slack_step()
            for run in self.outcome.runs:
                self.run_steps(run)
        self.pulley_step()
        self.motion_steps()

    def found_steps(self) -> None:
        """After an unknown came out: what is left is the forces inside the row."""
        for run in self.outcome.runs:
            members = list(run.members)
            if run.held:
                self.held_step(run, members)
            else:
                self.tension_step(run, members)
        tie = self.problem.tie
        swings = tie is not None and tie.is_spring and self.analysis.at_rest and self.count == 1
        if swings and not self.chain.drag[0] and "period" in self.problem.find:
            self._period(
                [0],
                "Pulled a little further and let go, it swings to and fro about this point:",
            )

    # ----- Setting up -------------------------------------------------------------------------

    def forces_step(self) -> None:
        names = {
            "weight": "weight",
            "normal": "normal force",
            "friction": "friction",
            "drag": "resistance",
            "tension": "tension",
            "push": "push from its neighbour",
            "spring": "spring force",
            "applied": "applied force",
        }
        lines = []
        for index, block in enumerate(self.problem.blocks):
            listed_forces = []
            for arrow in self.analysis.arrows[index]:
                name = names[arrow.kind]
                if arrow.kind == "drag" and arrow.symbol.startswith("B"):
                    name = "braking force"
                listed_forces.append(f"{name} {arrow.symbol}")
            lines.append(f"{block.name}: {', '.join(listed_forces)}")
        self.add("Draw the forces on each block", lines, None, "forces")

    def normal_step(self) -> None:
        lines = []
        for index, block in enumerate(self.problem.blocks):
            weight = float(block.mass) * self.problem.g
            name, product = (
                symbol(self.problem, "W", index),
                f"{symbol(self.problem, 'm', index)} g",
            )
            lines.append(
                f"{name}{'' if name == product else f' = {product}'} = "
                f"{number(block.mass)} × {number(self.problem.g)} = {newtons(weight)}"
            )
        on_surface = [i for i, b in enumerate(self.problem.blocks) if b.place is not Place.HANGING]
        if not on_surface:
            self.add(
                "Work out the weights", lines, None, "normal", "Weight is W = m g, straight down."
            )
            return
        lines.append("Nothing accelerates into or off a surface, so those forces balance:")
        for index in on_surface:
            normal = self.eq.normal(index)
            text = f"{symbol(self.problem, 'N', index)} = {sum_text(normal)}"
            if len(normal.terms) > 1:
                text += f" = {_numbers(normal, self.eq)}"
            lines.append(f"{text} = {newtons(self.analysis.normal[index])}")
        self.add("Resolve at right angles to the surface", lines, None, "normal")

    def direction_step(self) -> None:
        if self.count == 1:
            return
        if "touch" in self.problem.joints:
            why = "As long as blocks touch, they have the same speed and the same acceleration."
        elif "rod" in self.problem.joints:
            why = "Blocks joined by a rod have the same speed and the same acceleration."
        else:
            why = (
                "A tight rope keeps its length, so the blocks it joins have the same speed and the "
                "same size of acceleration."
            )
        self.add(
            "Choose which way counts as positive",
            (why, f"Positive: {self.ways(range(self.count), 1)}."),
            None,
            "positive",
        )

    # ----- Whether the links stay tight -------------------------------------------------------

    def slack_step(self) -> None:
        slack = [
            link
            for link in range(self.count + 1)
            if self.chain.tie(link) in ("rope", "touch") and not self.outcome.tight[link]
        ]
        if not slack:
            return
        drive = total_drive(self.chain, 0, self.count - 1)
        direction = self.direction or (1 if drive > 0 else -1)
        a, _, pulls = run_forces(self.chain, 0, self.count - 1, direction)
        inner = [link for link in slack if 0 < link < self.count]
        lines = []
        if any(not self.pushes(link) for link in slack):
            lines.append("A rope can pull but it cannot push.")
        if any(self.pushes(link) for link in slack):
            lines.append("Blocks that touch can push each other but not pull.")
        wrong = [
            link for link in inner if (pulls[link - 1] > 0) == self.pushes(link) and pulls[link - 1]
        ]
        if len(wrong) == len(slack):
            lines.append(
                f"If they all kept together, a would be {quantity(a, ACCELERATION)}, and then "
                + listed(
                    [
                        f"{rope_symbol(self.problem, k)} = "
                        f"{newtons(-pulls[k - 1] if self.pushes(k) else pulls[k - 1])}"
                        for k in wrong
                    ]
                )
                + ", which cannot be."
            )
        for link in slack:
            if link in (0, self.count):
                lines.append(
                    "The block is pushed towards the wall, so the rope to the wall is slack and pulls "
                    "with 0 N."
                )
            elif self.pushes(link):
                lines.append(
                    f"So {self.label(link - 1)} and {self.label(link)} part, and each side is "
                    "solved on its own."
                )
            else:
                lines.append(
                    f"So the {self.link_name(link)} is slack: it pulls with 0 N and each side is "
                    "solved on its own."
                )
        if any(run.direction for run in self.outcome.runs) and inner:
            lines.append(
                "This holds until the blocks meet or the rope pulls tight again, which depends on how "
                "far apart they are."
            )
        self.add("See whether they stay together", lines, None, "slack")

    # ----- One run of blocks that keep together -----------------------------------------------

    def run_steps(self, run: Run) -> None:
        members = list(run.members)
        if run.held:
            self.held_step(run, members)
            return
        if self.direction:
            self.sliding_friction_step(run, members)
        else:
            self.rest_step(run, members)
        if run.direction:
            self.newton_step(run, members)
        self.tension_step(run, members)

    def _title(self, title: str, members: Sequence[int]) -> str:
        """Say which blocks a step is about, when they have come apart."""
        return title if len(members) == self.count else f"{title}: {self.label_all(members)}"

    def _drive_lines(self, run: Run, members: Sequence[int]) -> list[str]:
        """The forces along the motion without friction, block by block and added up."""
        lines = []
        shown = 0
        tie = self.problem.tie
        end = 0 if self.problem.start is not None else self.count - 1
        if tie is not None and tie.stretch and tie.stiffness is not None and end in members:
            word, action = ("stretched", "pulls") if tie.stretch > 0 else ("squashed", "pushes")
            lines.append(
                f"The spring is {word}, so it {action}: F_s = k x = {number(tie.stiffness)} × "
                f"{number(abs(tie.stretch))} = {newtons(tie.stiffness * abs(tie.stretch))}"
            )
        for index in members:
            total = self.eq.drive(index)
            if not total:
                continue
            shown += 1
            prefix = "" if self.count == 1 else f"{self.label(index)}: "
            text = f"{prefix}{sum_text(total) if len(total.terms) == 1 else _plain(total)}"
            if len(total.terms) > 1:
                text += f" = {_numbers(total, self.eq)}"
            lines.append(f"{text} = {newtons(self.chain.drive[index])}")
        drive = total_drive(self.chain, run.first, run.last)
        if shown > 1:
            parts = [self.chain.drive[i] for i in members if self.eq.drive(i)]
            lines.append(
                f"Together: {_added(parts)} = {newtons(_tidy(drive, self.chain.tolerance))}"
            )
        if not shown:
            lines.append("Nothing but friction acts along the motion.")
        return lines

    def _limits(self, members: Sequence[int], *, sliding: bool) -> list[str]:
        """The largest friction (and fixed resistance) on each block."""
        lines = []
        for index in members:
            block = self.problem.blocks[index]
            value = block.kinetic if sliding else block.static
            if value:
                name = symbol(self.problem, "f", index)
                mu = "μ" if block.static == block.kinetic else ("μk" if sliding else "μs")
                left = name if sliding else f"{name} at most"
                normal = self.analysis.normal[index]
                lines.append(
                    f"{left} = {mu} {symbol(self.problem, 'N', index)} = {number(value)} × "
                    f"{number(normal)} = {newtons(float(value) * normal)}"
                )
            for drag in block.drags:
                lines.append(
                    f"{capital(drag.kind)} on {self.label(index)}: {newtons(float(drag.size))}, "
                    "always against the motion"
                )
        return lines

    def rest_step(self, run: Run, members: Sequence[int]) -> None:
        drive = total_drive(self.chain, run.first, run.last)
        grip = total_grip(self.chain, run.first, run.last)
        lines = (
            [] if self.count > 1 else [f"Take {direction_name(self.problem, 0, 1)} as positive."]
        )
        lines += self._drive_lines(run, members)
        balanced = abs(drive) <= self.chain.tolerance
        who = "it" if len(members) == 1 else "everything"
        stay = f"{self.label_all(members)} {'stays' if len(members) == 1 else 'stay'} at rest"
        if not grip:
            if balanced:
                lines.append(f"The forces balance and nothing was moving, so {stay}: a = 0.")
                title = "See whether it moves"
            else:
                lines.append(
                    f"There is no friction to hold {who}, so {self.moves(members, drive)}."
                )
                title = "See which way it moves"
            self.add(
                self._title(title, members),
                lines,
                members,
                "rest",
                "With no friction, any force left over sets it moving.",
            )
            return
        self.friction_check = FrictionCheck(abs(drive), grip, not run.direction)
        needed, most = newtons(abs(drive)), newtons(grip)
        rough = [i for i in members if self.chain.grip[i]]
        resists = "Friction"
        if all(not self.problem.blocks[i].static for i in rough):
            resists = "Resistance"
        if balanced:
            lines.append(f"These forces balance on their own, so {stay} without friction: a = 0.")
        else:
            lines.append(
                f"Without {resists.lower()}, that would move {self._object(members, drive)}."
            )
            if len(rough) == 1:
                way = f", {direction_name(self.problem, rough[0], -drive)}"
                on = "" if self.count == 1 else f" on {self.label(rough[0])}"
                lines.append(
                    f"To keep it still, {resists.lower()}{on} would have to supply {needed}{way}."
                )
            else:
                lines.append(
                    f"To keep them still, {resists.lower()} would have to supply {needed} altogether, against "
                    f"that motion: {self.ways(rough, -drive)}."
                )
        lines += self._limits(members, sliding=False)
        if len(rough) > 1:
            lines.append(f"Together at most {most}")
        if run.direction and abs(drive) <= grip + self.chain.tolerance:
            lines.append(
                f"Friction could hold {self.label_all(members)} alone ({needed} is within {most}), "
                "but the tug of the rope jerks it loose, and sliding friction cannot stop it."
            )
        elif run.direction:
            lines.append(
                f"{needed} > {most}: too much for {resists.lower()}, so {self.moves(members, drive)}."
            )
        elif not balanced:
            limit = math.isclose(abs(drive), grip, rel_tol=1e-9)
            lines.append(
                f"{needed} {'=' if limit else '<'} {most}: {resists.lower()} can supply that, so {stay} and a = 0."
                + (" It is just on the point of slipping." if limit else "")
            )
            wrong = abs(drive) - sum(self.chain.drag[i] for i in members)
            if not limit and wrong < 0:
                a = wrong / sum(self.chain.mass[i] for i in members)
                lines.append(
                    f"Common mistake: using the full {most} in F = m a gives a = "
                    f"{quantity(a, ACCELERATION)}. That means nothing: {resists.lower()} only answers a "
                    "push, it never starts a motion."
                )
        self.add(self._title("Suppose it stays at rest", members), lines, members, "rest")

    def _object(self, members: Sequence[int], sign: float) -> str:
        return f"{'the block ' if self.count == 1 else ''}{self.ways(members, sign)}"

    def sliding_friction_step(self, run: Run, members: Sequence[int]) -> None:
        limits = self._limits(members, sliding=True)
        if not limits:
            return
        rubbing = [i for i in members if self.chain.drag[i]]
        ways = self.ways(members, run.direction)
        subject = f"The block is already moving {ways}"
        if self.count > 1:
            one = " " not in listed([way for way, _ in self._by_way(members, run.direction)][1:])
            same = len(self._by_way(members, run.direction)) == 1 and one
            subject = f"They are already moving: {ways}"
            if same:
                subject = f"{self.label_all(members)} are already moving " + direction_name(
                    self.problem, members[0], run.direction
                )
        self.add(
            self._title("Point friction against the motion", members),
            (
                f"{subject}. {self._what_resists()} the other way: "
                f"{self.ways(rubbing, -run.direction)}.",
                *limits,
            ),
            members,
            "friction",
            "Which way is it moving? Sliding friction points the other way.",
        )

    def _what_resists(self) -> str:
        rubs = any(block.kinetic for block in self.problem.blocks)
        drags = {drag.kind for block in self.problem.blocks for drag in block.drags}
        rubs = rubs or "friction" in drags
        words = ["friction"] * rubs + ["resistance"] * ("resistance" in drags)
        words += ["the brakes"] * ("braking" in drags)
        if words == ["friction"] or words == ["resistance"]:
            return f"{capital(words[0])} points"
        return f"{capital(listed(words))} {'act' if 'the brakes' in words else 'point'}"

    def newton_step(self, run: Run, members: Sequence[int]) -> None:
        lines = []
        if not self.direction:
            limits = self._limits(members, sliding=True)
            if limits:
                lines.append("It slides, so friction is sliding friction, against the motion:")
                lines += limits
        for index in members:
            total = self.eq.drive(index) - self.eq.opposing(index).scaled(run.direction)
            text = _plain(total) if total else ""
            for link, side in ((index, 1), (index + 1, -1)):
                if link in (run.first, run.last + 1):
                    continue
                sign, name = self.on_link(link, side)
                if text:
                    text += f" {sign} {name}"
                else:
                    text = name if sign == "+" else f"−{name}"
            prefix = "" if self.count == 1 else f"{self.label(index)}: "
            lines.append(f"{prefix}{text or '0'} = {symbol(self.problem, 'm', index)} a")
        if len(members) > 1:
            lines.append(
                "Add these equations. The forces between the blocks come in opposite pairs, so they "
                "cancel:"
            )
        a = run.acceleration
        group = range(run.first, run.last + 1)
        found = self.eq.acceleration(group, run.direction)
        if found.above:
            numbers = ratio_with_numbers(
                Ratio(self.eq.total(group, run.direction), self.eq.total_mass(group)),
                self.eq.values,
            )
            lines.append(f"a = {ratio_text(found)} = {numbers} = {quantity(a, ACCELERATION)}")
        else:
            lines.append("a = 0")
        if not a:
            lines.append("The forces balance, so the speed stays the same.")
        elif self.direction:
            lines.append(
                "It points against the motion, so the speed goes down."
                if a * self.direction < 0
                else "It points along the motion, so the speed goes up."
            )
        elif a < 0:
            lines.append(f"Negative means the other way: {self.moves(members, a)}.")
        self.add(
            self._title("Use Newton's second law along the motion", members),
            lines,
            members,
            "newton",
        )

    def tension_step(self, run: Run, members: Sequence[int]) -> None:
        if len(members) < 2:
            return
        inside = range(run.first + 1, run.last + 1)
        unsure = [k for k in inside if _wide(self.outcome.tension_range[k], self.chain.tolerance)]
        lines = []
        if unsure:
            for link in inside:
                lines.append(f"{rope_symbol(self.problem, link)}: {self.link_value(link)}")
            for index in members:
                if self.chain.grip[index]:
                    lines.append(
                        f"{symbol(self.problem, 'f', index)}: {self.friction_value(index)}"
                    )
            lines.append(
                "Several blocks can grip, and Newton's laws do not say how they share the work: only "
                "the total is fixed. The picture shows the case where each gives the same fraction of "
                "its limit."
            )
            self.add("Find the forces between the blocks: only a range", lines, members, "tension")
            return
        a = run.acceleration
        for link in range(run.last, run.first, -1):
            index = link  # the block just after this link
            others = self._others(index, run, link)
            sign, name = self.on_link(link, 1)
            m = symbol(self.problem, "m", index)
            left = _added([value for _, value in others]) if others else ""
            equation = f"{left} {sign} {name}" if left else (name if sign == "+" else f"−{name}")
            force = abs(self.outcome.tension[link])
            right = f"{m} a = {number(self.chain.mass[index])} × {_bracketed(a, '')}" if a else "0"
            size = newtons(force)
            if self.outcome.tension[link] < 0 and not self.pushes(link):
                size = f"−{size}: the rod pushes with {size}"
            lines.append(f"{self.label(index)}: {equation} = {right}, so {name} = {size}")
        first = run.first
        check = self._others(first, run, first)
        total = _tidy(sum(value for _, value in check), self.chain.tolerance)
        lines.append(
            f"Check with {self.label(first)}: {_added([value for _, value in check])} = {number(total)}"
            + (f" and m a = {number(self.chain.mass[first] * a)} ✓" if a else " ✓")
        )
        contact = all(self.pushes(link) for link in inside)
        rods = all(self.problem.joints[link - 1] == "rod" for link in inside)
        what = "contact force" if contact else "force in the rod" if rods else "tension"
        if rods and len(members) > 2:
            what = "forces in the rods"
        self.add(
            self._title(f"Find the {what}{'s' if len(members) > 2 and not rods else ''}", members),
            lines,
            members,
            "tension",
        )

    def _others(self, index: int, run: Run, leave_out: int) -> list[tuple[str, float]]:
        """Every forward force on a block except the link ``leave_out``, as numbers."""
        found = []
        drive = self.eq.drive(index)
        if drive:
            found.append(("drive", self.chain.drive[index]))
        rub = self.outcome.friction[index]
        if abs(rub) > self.chain.tolerance:
            found.append(("friction", rub))
        for link, side in ((index, -1.0), (index + 1, 1.0)):
            if link == leave_out and link != run.first:
                continue
            if run.first < link <= run.last or (
                link in (0, self.count) and self.outcome.tension[link]
            ):
                found.append(("link", side * self.outcome.tension[link]))
        return found

    def held_step(self, run: Run, members: Sequence[int]) -> None:
        """Blocks held by a wall: through a rope, or a spring that finds its own length."""
        problem = self.problem
        tie = problem.tie
        assert tie is not None
        link = 0 if problem.start is not None else self.count
        drive = total_drive(self.chain, run.first, run.last)
        grip = total_grip(self.chain, run.first, run.last)
        away = drive * (1 if link == 0 else -1) > self.chain.tolerance
        wide = _wide(self.outcome.tension_range[link], self.chain.tolerance)
        lines = [] if self.count > 1 else [f"Take {direction_name(problem, 0, 1)} as positive."]
        lines += self._drive_lines(run, members)
        inside = [
            f"{rope_symbol(problem, k)} = {self.link_value(k)}"
            for k in range(run.first + 1, run.last + 1)
        ]
        if tie.stiffness is None:
            name = rope_symbol(problem, link)
            if not away:
                lines.append(
                    "That does not pull on the rope to the wall, so the rope is not needed."
                )
                lines += self._limits(members, sliding=False)
                lines.append(
                    f"Friction holds it and {name} = 0 N, unless the rope was tightened before."
                )
            else:
                lines.append("The rope to the wall holds everything still, so a = 0.")
                lines += self._limits(members, sliding=False)
                if wide:
                    lines.append(
                        f"Friction and the rope share {newtons(abs(drive))}, and Newton's laws do not say "
                        f"how: {name} is {self.link_value(link)}. The picture shows friction giving all it "
                        "can and the rope only the rest."
                    )
                else:
                    lines.append(f"{name} = {newtons(self.outcome.tension[link])}")
            self.add(
                "Balance the forces at rest",
                [*lines, *inside],
                members,
                "tension",
                "Nothing moves, so the forces along the surface add up to 0.",
            )
            return
        stretch = self.analysis.stretch or 0.0
        word = "squashed" if stretch < 0 else "stretched"
        apart = " (leaving friction out)" if grip else ""
        lines.append(
            f"At rest the spring balances that{apart}: k x = {newtons(abs(drive))}, so x = "
            f"{fraction(number(abs(drive)), number(tie.stiffness))} = {quantity(abs(stretch), 'm')}"
            + (f" {word}" if stretch else "")
        )
        if self.analysis.stretch_range is not None:
            lines += self._limits(members, sliding=False)
            least, longest = self.analysis.stretch_range
            lines.append(
                f"Friction can hold {newtons(grip)} either way, so it also rests at any stretch from "
                f"{quantity(least, 'm')} to {quantity(longest, 'm')}"
                + (" (negative means squashed)." if least < 0 else ".")
            )
        self.add(
            "Find how far the spring stretches",
            [*lines, *inside],
            members,
            "tension",
            "At rest, the spring's pull k x balances the other forces.",
        )
        if not any(self.chain.drag[i] for i in members):
            self._period(
                members, "Moved from there and let go, it swings to and fro about that point:"
            )

    def _period(self, members: Sequence[int], first: str) -> None:
        tie = self.problem.tie
        assert tie is not None and tie.stiffness is not None
        mass = sum(self.chain.mass[i] for i in members)
        period = 2 * math.pi * math.sqrt(mass / tie.stiffness)
        self.later.append(
            Answer("period", "period of the swing", "T", final(period, "s"), period, "s")
        )
        self.add(
            "Find the period of its swing",
            (
                first,
                f"T = 2π √(m/k) = 2π × √({number(mass)}/{number(tie.stiffness)}) = "
                f"{quantity(period, 's')}",
            ),
            members,
            "period",
            "The period of a mass on a spring depends only on m and k.",
        )

    def pulley_step(self) -> None:
        """The force on a pulley, when it is asked for."""
        if "R" not in self.problem.find or "pulley" not in self.problem.joints:
            return
        link = self.problem.joints.index("pulley") + 1
        tension = self.outcome.tension[link]
        before, after = unit(self.problem, link - 1), unit(self.problem, link)
        # The rope pulls the pulley towards both blocks.
        x, y = -before[0] + after[0], -before[1] + after[1]
        size = tension * math.hypot(x, y)
        half = math.degrees(math.acos(max(-1.0, min(1.0, math.hypot(x, y) / 2))))
        name = rope_symbol(self.problem, link)
        self.later.append(Answer("R", "force on the pulley", "R", final(size, "N"), size, "N"))
        self.add(
            "Find the force on the pulley",
            (
                "The rope pulls on the pulley with its tension along both of its parts.",
                f"The two parts are {number(2 * half)}° apart, so R = 2 {name} cos {number(half)}° = "
                f"{newtons(size)}",
            ),
            (link - 1, link),
            "pulley",
            "The rope pulls the pulley twice, once along each part. Add the two as vectors.",
        )

    # ----- What happens afterwards ------------------------------------------------------------

    def motion_steps(self) -> None:
        motion = self.motion
        if not motion.moves:
            self.work_step()
            if self.problem.after is not None and not self.direction:
                self.add(
                    "Look ahead",
                    ("Nothing moves, so it is still in the same place.",),
                    None,
                    "motion",
                )
            return
        if any(line.omega for stage in motion.stages for line in stage.lines):
            self.swing_step()
        elif len(motion.stages) > 1 or motion.ending or self.problem.ground is not None:
            self.stages_step()
        if self.problem.after is not None:
            self.after_step()
        self.work_step()

    def work_step(self) -> None:
        """Work done by the applied forces over the distance in the question."""
        after = self.problem.after
        if "W" not in self.problem.find or after is None or after.unit != "m":
            return
        from mechanicscanvas.solver.forces import components, force_symbols

        lines = []
        for index, block in enumerate(self.problem.blocks):
            names = force_symbols(self.problem, index)
            for name, force in zip(names, block.forces, strict=True):
                part = abs(components(self.problem, index, force)[0])
                work = part * after.amount
                lines.append(
                    f"Only the part of {name} along the motion does work: W = {number(part)} × "
                    f"{number(after.amount)} = {quantity(work, 'J')}"
                )
                self.later.append(
                    Answer("W", f"work done by {name}", "W", final(work, "J"), work, "J")
                )
        if lines:
            self.add(
                "Find the work done",
                lines,
                None,
                "work",
                "Work is force along the motion times distance.",
            )

    def _stage_lines(self, number_of: int, stage: Stage) -> list[str]:
        found: list[str] = []
        landed = stage.analysis.landed
        before = self.motion.stages[number_of - 1].analysis.landed if number_of else frozenset()
        for run in stage.analysis.outcome.runs:
            if run.first in landed:
                if run.first not in before:
                    # The landing causes what the others do next, so it comes first.
                    found.insert(0, self._landing_line(stage, run.first))
                continue
            found.append(self._stage_line(stage, run))
        return found

    def _landing_line(self, stage: Stage, index: int) -> str:
        assert self.problem.ground is not None
        height = self.problem.ground[1]
        previous = self.motion.stages[self.motion.stages.index(stage) - 1]
        speed = abs(previous.lines[index].at(previous.end - previous.start)[1])
        a = abs(previous.lines[index].acceleration)
        self.later.append(
            Answer(
                "v",
                f"speed of {self.label(index)} at the ground",
                "v",
                final(speed, "m/s"),
                speed,
                "m/s",
            )
        )
        start = abs(previous.lines[index].velocity)
        formula = f"√(2 a h) = √(2 × {number(a)} × {number(height)})"
        if start:
            formula = f"√(u² + 2 a h) = √({number(start)}² + 2 × {number(a)} × {number(height)})"
        return (
            f"{self.label(index)} reaches the ground after {quantity(stage.start, 's')} with v = "
            f"{formula} = {quantity(speed, 'm/s')}. It stays there, and the rope goes slack."
        )

    def _stage_line(self, stage: Stage, run: Run) -> str:
        line = stage.lines[run.first]
        members = list(run.members)
        who = self.label_all(members)
        several = len(members) > 1
        since = f"From t = {quantity(stage.start, 's')}: " if stage.start else ""
        who = who if since else capital(who)
        chain = stage.analysis.chain
        if not run.direction:
            drive = abs(total_drive(chain, run.first, run.last))
            grip = total_grip(chain, run.first, run.last)
            why = f" ({newtons(drive)} is within the limit of {newtons(grip)})" if grip else ""
            if drive <= chain.tolerance:
                why = ""  # Nothing pulls on it any more, so there is nothing to compare.
            why = " (friction can hold it)" if self.massless else why
            return f"{since}{who} {'stay' if several else 'stays'} at rest{why}."
        v, a = line.velocity, line.acceleration
        # A size with a direction, so that nothing seems to change sign where it turns round.
        size = f"a = {quantity(abs(a), ACCELERATION)}"
        if self.count == 1 and a:
            size += f" {direction_name(self.problem, 0, a)}"
        if v * a < 0:
            return (
                f"{since}{who} {'slow' if several else 'slows'} down from {quantity(abs(v), 'm/s')} with "
                f"{size}, and {'stop' if several else 'stops'} after "
                f"t = {fraction(number(abs(v)), number(abs(a)))} = {quantity(line.stops(), 's')}, "
                f"having gone s = {fraction(f'{number(abs(v))}²', f'2 × {number(abs(a))}')} = "
                f"{quantity(v * v / (2 * abs(a)), 'm')}."
            )
        way = self.moves(members, run.direction)
        way = way if since else capital(way)
        if stage.start and not v:
            drive = abs(total_drive(chain, run.first, run.last))
            grip = total_grip(chain, run.first, run.last)
            limit = f", more than the friction limit of {newtons(grip)}" if grip else ""
            why = f"the forces along the motion are {newtons(drive)}{limit}"
            if self.massless:
                why = "friction is too weak to hold it there"
            way = f"{why}, so {way}"
        if not a:
            return f"{since}{way} at a steady {quantity(abs(v), 'm/s')}."
        return f"{since}{way}, speeding up with {size}."

    def stages_step(self) -> None:
        lines = []
        stages = self.motion.stages
        for n, stage in enumerate(stages[:_TOLD]):
            lines += self._stage_lines(n, stage)
            if n == 1 and self.problem.ground is not None:
                lines += self._turning_answers()
        if len(stages) > _TOLD:
            lines.append(f"It goes on like this for {len(stages) - _TOLD} more stages.")
        if self.motion.ending:
            lines.append(f"t = {quantity(stages[-1].end, 's')}: {self.motion.ending}")
        if self.problem.ground is None:
            lines += self._turning_answers()
        self.add("Follow what happens next", lines, None, "motion")

    def _turning_answers(self) -> list[str]:
        """How far it goes before stopping, how high, and how fast it comes back."""
        lines = []
        stages = self.motion.stages
        first = stages[0].lines[0]
        if self.problem.ground is not None and len(stages) > 1:
            other = next((n for n in range(self.count) if n != self.problem.ground[0]), None)
            if other is not None and self.problem.blocks[other].place is Place.HANGING:
                top = max(
                    abs(stage.lines[other].at(stage.end - stage.start)[0]) for stage in stages[:2]
                )
                name = self.label(other)
                lines.append(
                    f"Altogether {name} rises {quantity(self.problem.ground[1], 'm')} + "
                    f"{quantity(top - self.problem.ground[1], 'm')} = {quantity(top, 'm')}."
                )
                self.later.append(
                    Answer(
                        "height",
                        f"greatest height of {name} above its start",
                        "h",
                        final(top, "m"),
                        top,
                        "m",
                    )
                )
            return lines
        if first.velocity * first.acceleration < 0:
            far = first.velocity**2 / (2 * abs(first.acceleration))
            time = first.stops()
            self.later.append(
                Answer("s", "distance before it stops", "s", final(far, "m"), far, "m", "")
            )
            self.later.append(Answer("t", "time until it stops", "t", final(time, "s"), time, "s"))
            if len(stages) > 1 and self.count == 1 and stages[1].lines[0].acceleration:
                back = math.sqrt(2 * abs(stages[1].lines[0].acceleration) * far)
                lines.append(
                    f"Back at its starting point it has v = √(2 a s) = √(2 × "
                    f"{number(abs(stages[1].lines[0].acceleration))} × {number(far)}) = "
                    f"{quantity(back, 'm/s')}."
                )
                again = abs(stages[1].lines[0].acceleration)
                self.later.append(
                    Answer(
                        "a",
                        "acceleration on the way back",
                        "a",
                        final(again, ACCELERATION),
                        again,
                        ACCELERATION,
                        self.ways([0], stages[1].lines[0].acceleration),
                    )
                )
                self.later.append(
                    Answer(
                        "back",
                        "speed when it is back at the start",
                        "v",
                        final(back, "m/s"),
                        back,
                        "m/s",
                    )
                )
        return lines

    def swing_step(self) -> None:
        motion, problem = self.motion, self.problem
        tie = problem.tie
        assert tie is not None and tie.stiffness is not None and tie.stretch is not None
        block = 0 if problem.start is not None else self.count - 1
        stage = next(s for s in motion.stages if s.lines[block].omega)
        line = stage.lines[block]
        run = stage.analysis.outcome.run_of(block)
        members = list(run.members)
        mass = sum(self.chain.mass[i] for i in members)
        period = 2 * math.pi / line.omega
        lines = [
            "The spring's pull changes as the block moves, so a = "
            f"{quantity(line.acceleration, ACCELERATION)} holds only at the start. It swings with period "
            f"T = 2π √(m/k) = 2π × √({number(mass)}/{number(tie.stiffness)}) = {quantity(period, 's')}"
        ]
        self.later.append(
            Answer("period", "period of the swing", "T", final(period, "s"), period, "s")
        )
        amplitude = math.hypot(line.acceleration / line.omega**2, line.velocity / line.omega)
        top = amplitude * line.omega
        if not any(self.chain.drag[i] for i in members):
            lines.append(
                f"It goes A = {quantity(amplitude, 'm')} either side of its middle point, and is "
                f"fastest there: v = {fraction('2π A', 'T')} = {quantity(top, 'm/s')}"
            )
        else:
            rub = sum(self.chain.drag[i] for i in members)
            lines.append(
                f"With friction, every turning point is {fraction('2 f', 'k')} = "
                f"{fraction(f'2 × {number(rub)}', number(tie.stiffness))} = "
                f"{quantity(2 * rub / tie.stiffness, 'm')} nearer to the middle than the "
                "one before, until the spring is too weak to start it again."
            )
            rests = motion.comes_to_rest
            if rests:
                position = motion.at(rests).position[block]
                at_end = tie.stretch + (1 if problem.start is not None else -1) * position
                word = "squashed" if at_end < 0 else "stretched"
                lines.append(
                    f"It comes to rest for good after {quantity(rests, 's')}, with the spring {word} "
                    f"{quantity(abs(at_end), 'm')}."
                )
        if motion.ending:
            lines.append(f"t = {quantity(motion.stages[-1].end, 's')}: {motion.ending}")
        self.add(
            "Follow the swing",
            lines,
            members,
            "motion",
            "How does the spring's force change on the way?",
        )

    def speed_step(self, speed: float) -> None:
        """When, and how far on, a given speed is reached."""
        when = self.motion.when_as_fast(speed)
        title = f"Find when it reaches {quantity(speed, 'm/s')}"
        line = self.motion.stages[0].lines[0]
        if when is None or when > self.motion.stages[0].end or len(self.outcome.runs) > 1:
            self.add(title, ("It never has that speed in this motion.",), None, "motion")
            return
        place = self.motion.at(when).position[0]
        u, a = line.velocity, line.acceleration
        v = math.copysign(speed, a if abs(speed) >= abs(u) else u)
        lines = (
            f"t = {fraction('v − u', 'a')} = {fraction(f'{number(v)} − {number(u)}', number(a))} = "
            f"{quantity(when, 's')}",
            f"s = {fraction('v² − u²', '2 a')} = {quantity(abs(place), 'm')}",
        )
        self.later.append(Answer("t", "time taken", "t", final(when, "s"), when, "s"))
        self.later.append(
            Answer("s", "distance covered", "s", final(abs(place), "m"), abs(place), "m")
        )
        self.add(title, lines, None, "motion")

    def after_step(self) -> None:
        after = self.problem.after
        assert after is not None
        motion = self.motion
        if after.unit == "m/s":
            self.speed_step(after.amount)
            return
        metres = after.unit == "m"
        when = motion.when(after)
        moved = "it has moved " if metres else ""
        title = f"Look at the moment after {moved}{number(after.amount)} {after.unit}"
        first = motion.stages[0]
        lines = []
        turns = min(line.stops() for line in first.lines)
        late = when is not None and when > first.end * (1 + 1e-9)
        if metres and (when is None or (late and math.isfinite(turns))):
            furthest = max(abs(line.at(min(first.end, 1e6))[0]) for line in first.lines)
            lines.append(
                f"It never gets that far {self.ways(range(self.count), start_direction(self.problem) or 1)}: "
                f"it stops after {quantity(furthest, 'm')}."
            )
            self.add(title, lines, None, "motion")
            return
        if when is None or (motion.ending and when > motion.stages[-1].end * (1 + 1e-9)):
            self.add(title, ("The motion cannot be followed that far.",), None, "motion")
            return
        moment = motion.at(when)
        runs = first.analysis.outcome.runs
        for run in runs:
            line = first.lines[run.first]
            who = "" if len(runs) == 1 else f"{self.label_all(run.members)}: "
            v0, a = line.velocity, line.acceleration
            speed, place = moment.velocity[run.first], moment.position[run.first]
            if late and len(runs) == 1 and self._after_turning(when, lines):
                continue
            if late or line.omega or not run.direction:
                lines.append(
                    f"{who}At t = {quantity(when, 's')}: v = {quantity(speed, 'm/s')}, "
                    f"{quantity(place, 'm')} from its starting point."
                )
                continue
            u, shown = number(v0), _bracketed(a, "")
            if metres:
                begin = f"{_bracketed(v0, '')}² + " if v0 else ""
                lines.append(
                    f"{who}v² = {'u² + ' if v0 else ''}2 a s = {begin}2 × {shown} × "
                    f"{_bracketed(place, '')}, so v = {quantity(abs(speed), 'm/s')}"
                )
                lines.append(
                    f"{who}t = {fraction(f'{number(speed)} − {u}' if v0 else number(speed), number(a))} = "
                    f"{quantity(when, 's')}"
                    if a
                    else f"{who}t = {quantity(when, 's')}"
                )
            else:
                t = number(when)
                lines.append(
                    f"{who}v = {'u + ' if v0 else ''}a t = {f'{u} + ' if v0 else ''}{shown} × {t} = "
                    f"{quantity(speed, 'm/s')}"
                )
                lines.append(
                    f"{who}s = {'u t + ' if v0 else ''}½ a t² = {f'{u} × {t} + ' if v0 else ''}½ × {shown} "
                    f"× {t}² = {quantity(place, 'm')}"
                )
        signed = any("= −" in line for line in lines)
        if signed or len(runs) > 1 and any(p < 0 for p in moment.position):
            lines.append(f"Positive means {self.ways(range(self.count), 1)}.")
        speed, place = moment.velocity[0], moment.position[0]
        if len(runs) == 1:
            self.later.append(
                Answer(
                    "v",
                    "speed at that moment",
                    "v",
                    final(abs(speed), "m/s"),
                    abs(speed),
                    "m/s",
                    self.ways(range(self.count), speed) if speed else "",
                )
            )
            if not metres:
                path = self._path(when)
                turned = path is not None and path > abs(place) * (1 + 1e-9) + 1e-9
                if turned and path is not None:
                    self.later.append(
                        Answer("s", "whole distance travelled", "s", final(path, "m"), path, "m")
                    )
                self.later.append(
                    Answer(
                        "s",
                        "distance from the start"
                        if not turned
                        else "distance from its starting point",
                        "s",
                        final(abs(place), "m"),
                        abs(place),
                        "m",
                        self.ways(range(self.count), place) if turned and abs(place) > 1e-9 else "",
                    )
                )
            else:
                self.later.append(Answer("t", "time taken", "t", final(when, "s"), when, "s"))
        self.add(title, lines, None, "motion")

    def _path(self, when: float) -> float | None:
        """How far the first block goes altogether, there and back. None while it swings."""
        total = 0.0
        for stage in self.motion.stages:
            line = stage.lines[0]
            if line.omega:
                return None
            if when <= stage.start:
                break
            total += abs(line.at(min(when, stage.end) - stage.start)[0] - line.at(0.0)[0])
        return total

    def _after_turning(self, when: float, lines: list[str]) -> bool:
        """The working for a moment after it stopped and set off again."""
        stages = self.motion.stages
        if len(stages) < 2 or when > stages[1].end * (1 + 1e-9) or not stages[0].lines[0].velocity:
            return False
        there, back = stages[0].lines[0], stages[1].lines[0]
        if there.omega or back.omega or back.velocity or stages[1].analysis.landed:
            return False
        far = abs(there.at(stages[0].end)[0])
        turn = quantity(stages[0].end, "s")
        if not back.acceleration:
            lines.append(
                f"It stopped at t = {turn}, {quantity(far, 'm')} from its starting point, and stays there: "
                "v = 0."
            )
            return True
        rest = when - stages[0].end
        a = abs(back.acceleration)
        gone = a * rest**2 / 2
        lines += [
            f"It turns round at t = {turn}, {quantity(far, 'm')} from its starting point. That leaves "
            f"{number(when)} − {number(stages[0].end)} = {quantity(rest, 's')}.",
            f"From rest: v = a t = {number(a)} × {number(rest)} = {quantity(a * rest, 'm/s')} "
            f"{self.ways(range(self.count), back.acceleration)}",
            f"and it comes back s = ½ a t² = ½ × {number(a)} × {number(rest)}² = {quantity(gone, 'm')}",
            f"So it is {number(far)} − {number(gone)} = {quantity(far - gone, 'm')} from its starting point"
            if gone <= far
            else f"So it is {number(gone)} − {number(far)} = {quantity(gone - far, 'm')} beyond its starting "
            "point",
            f"and has travelled {number(far)} + {number(gone)} = {quantity(far + gone, 'm')} altogether.",
        ]
        return True

    # ----- Answers ----------------------------------------------------------------------------

    def answers(self) -> list[Answer]:
        found = []
        runs = self.outcome.runs
        for run in runs:
            who = "" if len(runs) == 1 else f" of {self.label_all(run.members)}"
            a = abs(run.acceleration)
            detail = "it stays at rest" if len(run.members) == 1 else "everything stays at rest"
            if self.direction and not a:
                detail = "constant speed"
            elif run.direction:
                detail = self.ways(list(run.members), run.acceleration or run.direction)
            found.append(
                Answer(
                    "a", f"acceleration{who}", "a", final(a, ACCELERATION), a, ACCELERATION, detail
                )
            )
        for link in range(self.count + 1):
            tie = self.problem.tie
            at_wall = link in (0, self.count)
            if at_wall and (
                tie is None or tie.is_spring or (link == 0) != (self.problem.start is not None)
            ):
                continue
            name = rope_symbol(self.problem, link)
            size = self.outcome.tension[link]
            low, high = self.outcome.tension_range[link]
            wide = _wide((low, high), self.chain.tolerance)
            text = self.link_value(link) if wide else final(abs(size), "N")
            pushes = self.pushes(link)
            what = "contact force" if pushes else "tension"
            if not at_wall and self.problem.joints[link - 1] == "rod":
                what = "force in the rod"
            where = "" if self.count <= 2 and not at_wall else f" in the {self.link_name(link)}"
            detail = (
                "Newton's laws allow this range"
                if wide
                else ("the rod pushes" if size < 0 and not pushes else "")
            )
            found.append(
                Answer(
                    "C" if pushes else "T",
                    f"{what}{where}",
                    name,
                    text,
                    None if wide else abs(size),
                    "N",
                    detail,
                )
            )
        for index, block in enumerate(self.problem.blocks):
            on = "" if self.count == 1 else f" on {block.name}"
            if block.place is not Place.HANGING:
                normal = self.analysis.normal[index]
                found.append(
                    Answer(
                        "N",
                        f"normal force{on}",
                        symbol(self.problem, "N", index),
                        final(normal, "N"),
                        normal,
                        "N",
                    )
                )
            if len(block.drags) > 1 and self.outcome.run_of(index).direction:
                # Each has a size of its own, as in the equations.
                way = direction_name(self.problem, index, self.outcome.friction[index])
                for n, drag in enumerate(block.drags):
                    size = float(drag.size)
                    title = {"braking": "braking force"}.get(drag.kind, drag.kind)
                    sign = drag_symbol(self.problem, index, n)
                    found.append(
                        Answer("f", f"{title}{on}", sign, final(size, "N"), size, "N", way)
                    )
                if not block.static:
                    continue
            if self.chain.grip[index]:
                wide = _wide(self.outcome.friction_range[index], self.chain.tolerance)
                size = abs(self.outcome.friction[index])
                if block.static and block.drags and self.outcome.run_of(index).direction:
                    # Sliding, each has its own size; the resistance was given in the question.
                    size = float(block.kinetic) * self.analysis.normal[index]
                text = self.friction_value(index) if wide else final(size, "N")
                detail = ""
                if not wide and size > self.chain.tolerance:
                    detail = direction_name(self.problem, index, self.outcome.friction[index])
                kinds = {drag.kind for drag in block.drags}
                name, letter = "friction", "f"
                if not block.static and "friction" not in kinds:
                    name, letter = (
                        ("braking force", "B") if kinds == {"braking"} else ("resistance", "R")
                    )
                    if len(kinds) > 1:
                        name, letter = "resistance and braking together", "f"
                found.append(
                    Answer(
                        "f",
                        f"{name}{on}",
                        symbol(self.problem, letter, index),
                        text,
                        None if wide else size,
                        "N",
                        detail,
                    )
                )
        tie = self.problem.tie
        if tie is not None and tie.is_spring:
            stretch = self.analysis.stretch or 0.0
            word = "squashed" if stretch < 0 else "stretched"
            found.append(
                Answer("x", f"spring {word} by", "x", final(abs(stretch), "m"), abs(stretch), "m")
            )
            if tie.natural is not None:
                whole = tie.natural + stretch
                found.append(
                    Answer("length", "length of the spring", "l", final(whole, "m"), whole, "m")
                )
        for block in self.problem.blocks:
            for force in block.forces:
                if force.spring:
                    pulled = float(force.size) / force.spring
                    found.append(
                        Answer(
                            "x",
                            "stretch of the pulling spring",
                            "x",
                            final(pulled, "m"),
                            pulled,
                            "m",
                        )
                    )
        return found + self.later

    def link_value(self, link: int) -> str:
        size, allowed = self.outcome.tension[link], self.outcome.tension_range[link]
        if self.pushes(link):
            size, allowed = -size, (-allowed[1], -allowed[0])
        return _ranged(size, allowed, self.chain.tolerance)

    def friction_value(self, index: int) -> str:
        block = self.problem.blocks[index]
        if block.place is Place.HANGING and not block.drags:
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
            moves = direction_name(self.problem, index, run.direction or 1)
            if not run.direction:
                moves = "stays at rest"
            elif self.direction:
                pace = "slowing down" if a * run.direction < 0 else "speeding up"
                moves += f", {pace if a else 'constant speed'}"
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
            if link in (0, self.count):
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
            loose = "0 N (apart)" if self.pushes(link) else "0 N (slack)"
            rows.append(
                LinkRow(
                    f"{capital(self.link_name(link))}, {rope_symbol(self.problem, link)}",
                    self.link_value(link) if self.outcome.tight[link] else loose,
                )
            )
        return tuple(rows)

    def headline(self) -> str:
        runs = self.outcome.runs
        period = next((a for a in self.later if a.key == "period"), None)
        if period is not None and "period" in self.problem.find:
            return f"It swings with a period of {period.text}"
        stretch = self.analysis.stretch
        asked = "x" in self.problem.find or not self.problem.find and self.count == 1
        if self.analysis.at_rest and stretch and asked:
            word = "squashed" if stretch < 0 else "stretched"
            return f"The spring is {word} by {final(abs(stretch), 'm')}"
        if self.analysis.at_rest:
            return "It stays at rest" if self.count == 1 else "Everything stays at rest"
        parts = []
        for run in runs:
            members = list(run.members)
            if not run.direction:
                parts.append(f"{self.label_all(members)} stays at rest")
                continue
            a = final(abs(run.acceleration), ACCELERATION)
            way = (
                self.moves(members, run.direction)
                if self.count == 1
                else self.ways(members, run.direction)
            )
            if self.direction and run.acceleration * run.direction < 0:
                parts.append(f"{way}, slowing down at {a}")
            elif not run.acceleration:
                parts.append(f"{way} at a constant speed")
            else:
                parts.append(f"{way}, a = {a}")
        return capital("; ".join(parts))


# ----- Small helpers ------------------------------------------------------------------------


def _plain(total: Sum) -> str:
    from .algebra import _plain_sum

    return _plain_sum(total) if total else "0"


def _numbers(total: Sum, eq: Equations) -> str:
    from .algebra import with_numbers

    return with_numbers(total, eq.values)


def _added(values: Sequence[float]) -> str:
    text = ""
    for value in values:
        if text:
            text += " − " if value < 0 else " + "
        elif value < 0:
            text = "−"
        text += number(abs(value))
    return text or "0"


def _bracketed(value: float, of: str = ACCELERATION) -> str:
    text = quantity(value, of)
    return f"({text})" if value < 0 else text


def _tidy(value: float, tolerance: float) -> float:
    return 0.0 if abs(value) <= tolerance else value


def _wide(allowed: tuple[float, float], tolerance: float) -> bool:
    return allowed[1] - allowed[0] > 10 * tolerance


def _ranged(value: float, allowed: tuple[float, float], tolerance: float) -> str:
    if _wide(allowed, tolerance):
        return f"{number(allowed[0])} to {newtons(allowed[1])}"
    return newtons(value)


__all__ = ["Letter", "Words", "analyse", "bodies", "is_letter", "ratio", "solve", "solve_by_hand"]
