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

from mechanicscanvas.domain.problem import Problem, start_velocity

from .chain import Chain
from .forces import Analysis, analyse, build_chain

MAX_STAGES = 60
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
    """The first time before ``end`` when a tight rope goes slack or a slack one pulls tight."""
    outcome = stage.analysis.outcome
    count = len(stage.lines)
    span = min(end, 1e4)

    def gap(link: int, time: float) -> float:
        behind = stage.lines[link - 1].at(time)[0] if link else 0.0
        ahead = stage.lines[link].at(time)[0] if link < count else 0.0
        return ahead - behind  # more than 0: the rope would have to stretch

    def push(link: int, time: float) -> float:
        """How hard the rope after block ``link - 1`` would have to push."""
        run = outcome.run_of(link - 1)
        position = tuple(line.at(time)[0] for line in stage.lines)
        chain = _chain_at(problem, position)
        acceleration = stage.lines[run.first].at(time)[2]
        pull = sum(
            chain.mass[i] * acceleration - chain.drive[i] + run.direction * chain.drag[i]
            for i in range(run.first, link)
        )
        return -pull - chain.tolerance * 10

    found = (math.inf, "")
    checks: list[tuple[str, Callable[[float], float]]] = []
    tie = problem.tie
    for link in range(count + 1):
        at_wall = link in (0, count)
        if at_wall and (tie is None or tie.is_spring or (link == 0) != (problem.start is not None)):
            continue
        if not outcome.tight[link]:
            checks.append(("tight", lambda time, link=link: gap(link, time) - 1e-9))  # type: ignore[misc]
        elif not at_wall and any(line.omega for line in stage.lines):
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


def _chain_at(problem: Problem, position: tuple[float, ...]) -> Chain:
    return build_chain(problem, _stretch(problem, position))


def simulate(problem: Problem) -> Motion:
    """Follow the problem from its start."""
    count = len(problem.blocks)
    position = (0.0,) * count
    velocity = (start_velocity(problem),) * count
    loose: frozenset[int] = frozenset()
    time = 0.0
    stages: list[Stage] = []
    ending = ""
    first = analyse(problem)
    limit = _limit(problem, first)
    while True:
        analysis = analyse(
            problem,
            stretch=_stretch(problem, position),
            moving=[(v > 0) - (v < 0) for v in velocity],
            loose=loose,
        )
        lines = _lines(problem, analysis, position, velocity)
        stops = min(line.stops() for line in lines)
        stage = Stage(time, math.inf, analysis, lines)
        changes, kind = _rope_event(problem, stage, stops)
        lasts = min(stops, changes)
        stages.append(replace(stage, end=time + lasts))
        if math.isinf(lasts):
            break
        time += lasts
        if changes < stops and kind == "tight":
            ending = (
                "A slack rope pulls tight here with a jerk. This app does not work out jerks, "
                "so it stops at this moment."
            )
            break
        states = [line.at(lasts) for line in lines]
        position = tuple(state[0] for state in states)
        velocity = tuple(
            0.0 if math.isclose(line.stops(), lasts, rel_tol=1e-9) else state[1]
            for line, state in zip(lines, states, strict=True)
        )
        loose = frozenset(
            link for link in range(1, count) if position[link - 1] - position[link] > 1e-9
        )
        if time > limit or len(stages) >= MAX_STAGES:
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
        when = after.amount if after.unit == "s" else motion.when_travelled(after.amount)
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
