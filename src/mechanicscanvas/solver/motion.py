"""What happens after the start: each block's position and speed, stage by stage.

Between events every run of blocks either has a constant acceleration or, on a spring,
swings about a middle point. Both have exact formulas, so nothing is stepped through
time. A new stage begins when a block stops (friction may then hold it or not) or when a
rope goes slack.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, replace

from mechanicscanvas.domain.problem import (
    After,
    Problem,
    forward_sign,
    start_direction,
    start_velocity,
)

from .chain import ROPE, TOUCH
from .forces import Analysis, analyse, build_chain

MAX_STAGES = 400
#: How far things travel in the time shown, when nothing else sets it (metres).
_TRAVEL = 2.0
_FOREVER = 1e6


@dataclass(frozen=True, slots=True)
class Line:
    """Motion of one block during a stage; ``time`` counts from the start of the stage."""

    position: float
    velocity: float
    acceleration: float
    #: Angular frequency on a spring, 0 for a constant acceleration.
    omega: float = 0.0

    def at(self, time: float) -> tuple[float, float, float]:
        """Position, velocity and acceleration."""
        x, v, a, w = self.position, self.velocity, self.acceleration, self.omega
        if not w:
            return x + v * time + a * time**2 / 2, v + a * time, a
        sin, cos = math.sin(w * time), math.cos(w * time)
        return (
            x + v / w * sin + a / w**2 * (1 - cos),
            v * cos + a / w * sin,
            a * cos - v * w * sin,
        )

    def stops(self) -> float:
        """The first later moment when it comes to rest."""
        v, a, w = self.velocity, self.acceleration, self.omega
        if w:
            if v == 0.0:
                return math.pi / w if a else math.inf
            angle = math.atan2(-v * w, a) if a else math.pi / 2
            angle %= math.pi
            return (angle if angle > 1e-9 else math.pi) / w
        return -v / a if v * a < 0 else math.inf


@dataclass(frozen=True, slots=True)
class Stage:
    start: float
    end: float
    analysis: Analysis
    lines: tuple[Line, ...]


@dataclass(frozen=True, slots=True)
class Moment:
    time: float
    position: tuple[float, ...]
    velocity: tuple[float, ...]
    acceleration: tuple[float, ...]
    analysis: Analysis


@dataclass(frozen=True, slots=True)
class Motion:
    problem: Problem
    stages: tuple[Stage, ...]
    #: The time worth showing.
    duration: float
    #: Why the motion is not followed any further, if something stops it.
    ending: str = ""

    @property
    def moves(self) -> bool:
        return any(
            line.velocity or line.acceleration for stage in self.stages for line in stage.lines
        )

    @property
    def comes_to_rest(self) -> float | None:
        last = self.stages[-1]
        if not math.isinf(last.end) or any(v.velocity or v.acceleration for v in last.lines):
            return None
        return last.start

    def stage_at(self, time: float) -> Stage:
        for stage in self.stages:
            if time < stage.end:
                return stage
        return self.stages[-1]

    def at(self, time: float) -> Moment:
        time = max(0.0, time)
        if self.ending:
            time = min(time, self.stages[-1].end)
        stage = self.stage_at(time)
        states = [line.at(time - stage.start) for line in stage.lines]
        position = tuple(state[0] for state in states)
        analysis = stage.analysis
        states = [
            (x, _still(v, line), a) for (x, v, a), line in zip(states, stage.lines, strict=True)
        ]
        if any(line.omega for line in stage.lines):
            # The spring's pull changes all the time, so its arrows do too.
            analysis = _forces_during(self.problem, stage, position)
        return Moment(
            time,
            position,
            tuple(state[1] for state in states),
            tuple(state[2] for state in states),
            analysis,
        )

    def when_as_fast(self, speed: float) -> float | None:
        """The first moment any block has this speed."""
        for stage in self.stages:
            end = min(stage.end, stage.start + _FOREVER)
            for line in stage.lines:
                if line.omega or not line.acceleration:
                    continue
                for wanted in (speed, -speed):
                    time = (wanted - line.velocity) / line.acceleration
                    if 0 <= time <= end - stage.start:
                        return stage.start + time
        return None

    def when(self, after: After) -> float | None:
        """The moment a question asks about."""
        if after.unit == "s":
            return after.amount
        return (
            self.when_travelled(after.amount)
            if after.unit == "m"
            else self.when_as_fast(after.amount)
        )

    def when_travelled(self, distance: float) -> float | None:
        """The first moment any block has moved this far from where it started."""
        for stage in self.stages:
            end = min(stage.end, stage.start + _FOREVER)
            best = math.inf
            for line in stage.lines:
                if not (line.velocity or line.acceleration):
                    continue
                # Speeds keep their sign during a stage, so the end is its furthest point.
                span = end - stage.start

                def beyond(time: float, line: Line = line) -> float:
                    return abs(line.at(time)[0]) - distance

                if beyond(0.0) < 0 <= beyond(span):
                    best = min(best, _crossing(beyond, 0.0, span))
            if best < math.inf:
                return stage.start + best
        return None


def _still(velocity: float, line: Line) -> float:
    """A turning point is a stop, not 1e-17 m/s of rounding."""
    fastest = abs(line.velocity) + abs(line.acceleration) * (1 / line.omega if line.omega else 1.0)
    return 0.0 if abs(velocity) < 1e-9 * fastest else velocity


def _crossing(value: Callable[[float], float], low: float, high: float) -> float:
    """Where ``value`` goes from negative to not negative, by halving."""
    for _ in range(200):
        middle = (low + high) / 2
        if middle in (low, high):
            break
        if value(middle) < 0:
            low = middle
        else:
            high = middle
    return high


def _stretch(problem: Problem, position: tuple[float, ...]) -> float | None:
    tie = problem.tie
    if tie is None or tie.stretch is None:
        return None
    return tie.stretch + (position[0] if problem.start is not None else -position[-1])


def _forces_during(problem: Problem, stage: Stage, position: tuple[float, ...]) -> Analysis:
    outcome = stage.analysis.outcome
    return analyse(
        problem,
        stretch=_stretch(problem, position),
        moving=outcome.direction,
        loose=frozenset(link for link in range(1, len(position)) if not outcome.tight[link]),
        landed=stage.analysis.landed,
    )


def _lines(
    problem: Problem, analysis: Analysis, position: tuple[float, ...], velocity: tuple[float, ...]
) -> tuple[Line, ...]:
    tie = problem.tie
    sprung = -1
    if tie is not None and tie.stretch is not None:
        sprung = 0 if problem.start is not None else len(position) - 1
    lines = []
    for run in analysis.outcome.runs:
        omega = 0.0
        if sprung in run.members and run.direction:
            assert tie is not None and tie.stiffness is not None
            omega = math.sqrt(tie.stiffness / sum(analysis.chain.mass[i] for i in run.members))
        for index in run.members:
            speed = velocity[index] if run.direction else 0.0
            lines.append(Line(position[index], speed, run.acceleration, omega))
    return tuple(lines)


def _rope_event(problem: Problem, stage: Stage, end: float) -> tuple[float, str]:
    """The first time before ``end`` when a tight link lets go or a loose one meets again."""
    outcome = stage.analysis.outcome
    count = len(stage.lines)
    span = min(end, 1e4)

    def gap(link: int, time: float) -> float:
        behind = stage.lines[link - 1].at(time)[0] if link else 0.0
        ahead = stage.lines[link].at(time)[0] if link < count else 0.0
        # More than 0: the rope would have to stretch, or the blocks would overlap.
        return behind - ahead if stage.analysis.chain.tie(link) == TOUCH else ahead - behind

    def push(link: int, time: float) -> float:
        """How hard the link after block ``link - 1`` would have to do what it cannot."""
        run = outcome.run_of(link - 1)
        position = tuple(line.at(time)[0] for line in stage.lines)
        chain = build_chain(problem, _stretch(problem, position), stage.analysis.landed)
        acceleration = stage.lines[run.first].at(time)[2]
        pull = sum(
            chain.mass[i] * acceleration - chain.drive[i] + run.direction * chain.drag[i]
            for i in range(run.first, link)
        )
        return (pull if chain.tie(link) == TOUCH else -pull) - chain.tolerance * 10

    found = (math.inf, "")
    checks: list[tuple[str, Callable[[float], float]]] = []
    tie = problem.tie
    for link in range(count + 1):
        at_wall = link in (0, count)
        if at_wall and (tie is None or tie.is_spring or (link == 0) != (problem.start is not None)):
            continue
        if not outcome.tight[link]:
            checks.append(("tight", lambda time, link=link: gap(link, time) - 1e-9))  # type: ignore[misc]
        elif (
            not at_wall
            and stage.lines[link].omega
            and stage.analysis.chain.tie(link) in (ROPE, TOUCH)
        ):
            checks.append(("slack", lambda time, link=link: push(link, time)))  # type: ignore[misc]
    for kind, value in checks:
        low = span * 1e-7
        steps = 240
        # Closing speeds can be tiny compared with the span, so look along a stretched scale too.
        times = sorted(
            {span * n / steps for n in range(1, steps + 1)}
            | {low * (span / low) ** (n / steps) for n in range(steps + 1)}
        )
        for time in times:
            if value(time) >= 0:
                if time < found[0]:
                    found = (_crossing(value, 0.0 if low == time else low, time), kind)
                break
            low = time
    return found


def _landing(problem: Problem, stage: Stage, end: float) -> float:
    """When the block that has ground below it gets there."""
    if problem.ground is None or problem.ground[0] in stage.analysis.landed:
        return math.inf
    index, height = problem.ground
    line = stage.lines[index]
    down = forward_sign(problem, index, "down")
    if not (line.velocity or line.acceleration):
        return math.inf
    span = min(end, _FOREVER)

    def below(time: float) -> float:
        return down * line.at(time)[0] - float(height)

    return _crossing(below, 0.0, span) if below(span) >= 0 else math.inf


_ENDINGS = {
    "tight": "A slack rope pulls tight here with a jerk. This app does not work out jerks, "
    "so it stops at this moment.",
    "touch": "The blocks bump into each other here. This app does not work out collisions, "
    "so it stops at this moment.",
    "stages": "The motion has too many separate stages to follow any further.",
}


def simulate(problem: Problem) -> Motion:
    """Follow the problem from its start."""
    count = len(problem.blocks)
    position = (0.0,) * count
    velocity = (start_velocity(problem),) * count
    loose: frozenset[int] = frozenset()
    landed: frozenset[int] = frozenset()
    time = 0.0
    stages: list[Stage] = []
    ending = ""
    first = analyse(problem)
    if start_direction(problem) and not any(velocity):
        # "At constant speed", with no speed given: the forces are known, the motion is not.
        still = tuple(Line(0.0, 0.0, 0.0) for _ in range(count))
        return Motion(problem, (Stage(0.0, math.inf, first, still),), 1.0)
    limit = _limit(problem, first)
    while True:
        analysis = analyse(
            problem,
            stretch=_stretch(problem, position),
            moving=[(v > 0) - (v < 0) for v in velocity],
            loose=loose,
            landed=landed,
        )
        lines = _lines(problem, analysis, position, velocity)
        stops = min(line.stops() for line in lines)
        stage = Stage(time, math.inf, analysis, lines)
        lands = _landing(problem, stage, stops)
        changes, kind = _rope_event(problem, stage, min(stops, lands))
        lasts = min(stops, changes, lands)
        if lasts > 0:
            stages.append(replace(stage, end=time + lasts))
        if math.isinf(lasts):
            break
        time += lasts
        if changes < min(stops, lands) and kind == "tight":
            touching = any(
                joint == "touch" and not tight
                for joint, tight in zip(
                    problem.joints, analysis.outcome.tight[1:count], strict=True
                )
            )
            ending = _ENDINGS["touch" if touching else "tight"]
            break
        states = [line.at(lasts) for line in lines]
        position = tuple(state[0] for state in states)
        velocity = tuple(
            0.0 if math.isclose(line.stops(), lasts, rel_tol=1e-9) else state[1]
            for line, state in zip(lines, states, strict=True)
        )
        if lands <= min(stops, changes):
            assert problem.ground is not None
            index = problem.ground[0]
            landed = landed | {index}
            velocity = tuple(0.0 if n == index else v for n, v in enumerate(velocity))
        loose = frozenset(
            link
            for link in range(1, count)
            if (position[link - 1] - position[link])
            * (-1 if problem.joints[link - 1] == "touch" else 1)
            > 1e-9
        )
        if time > limit:
            break
        if len(stages) >= MAX_STAGES:
            ending = _ENDINGS["stages"]
            break
    motion = Motion(problem, tuple(stages), 1.0, ending)
    return replace(motion, duration=_duration(motion, limit))


def _limit(problem: Problem, first: Analysis) -> float:
    """How long to keep looking for new stages. Only a spring can go on for ever."""
    wanted = 0.0
    if problem.after is not None:
        wanted = problem.after.amount if problem.after.unit == "s" else math.inf
    tie = problem.tie
    if tie is None or tie.stiffness is None:
        return math.inf
    period = 2 * math.pi * math.sqrt(sum(first.chain.mass) / tie.stiffness)
    rubs = any(first.chain.drag)
    return max(wanted if math.isfinite(wanted) else 0.0, period * (12 if rubs else 3))


def _duration(motion: Motion, limit: float) -> float:
    after = motion.problem.after
    last = motion.stages[-1]
    if motion.ending:
        return last.end
    if after is not None:
        when = motion.when(after)
        if when:
            return when
    if not motion.moves:
        return 1.0
    rests = motion.comes_to_rest
    if rests is not None:
        return _round_up(rests * 1.1)
    if math.isfinite(limit):
        return _round_up(limit)
    fastest = max(
        abs(line.velocity) / _TRAVEL + math.sqrt(abs(line.acceleration) / (2 * _TRAVEL))
        for line in last.lines
    )
    return _round_up(last.start + 1.0 / fastest)


def _round_up(value: float) -> float:
    """The next tidy number: 1.3 becomes 1.5, 0.0217 becomes 0.025."""
    power = 10.0 ** math.floor(math.log10(value))
    for step in (1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10):
        if step * power >= value * (1 - 1e-9):
            return float(f"{step * power:.6g}")
    return 10 * power
