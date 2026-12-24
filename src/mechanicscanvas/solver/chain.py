"""Which blocks move, which way, and what every rope carries.

A chain is a row of blocks that can each move along one line. Block ``i`` obeys

    m a = drive + friction + tension[i + 1] − tension[i]

with forwards positive. Link 0 ties the first block to a wall and the last link ties the
last block to one; the links between join neighbours. Three rules make this more than algebra:

* friction never starts a motion: it only answers, up to a limit;
* a rope can pull but not push: where it would have to push, it goes slack; and
* touching blocks can push but not pull: where they would have to pull, they part.

A rod does both. A push is written as a negative tension.

So the solver first asks whether everything can stay at rest. Only if it cannot does it
look for a motion whose directions, friction and tensions all agree with one another.
"""

from __future__ import annotations

import math
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from itertools import combinations, product

type Range = tuple[float, float]

FREE, ROPE, RIGID, TOUCH, ROD = "free", "rope", "rigid", "touch", "rod"
_ANY: Range = (-math.inf, math.inf)
_PULL: Range = (0.0, math.inf)
_PUSH: Range = (-math.inf, 0.0)
_NONE: Range = (0.0, 0.0)


class NoSolution(ArithmeticError):
    """No state of rest or motion fits the rules."""


@dataclass(frozen=True, slots=True)
class Chain:
    mass: tuple[float, ...]
    #: Forward force on each block, leaving out friction and the links.
    drive: tuple[float, ...]
    #: The most friction each block can have at rest, and its friction when sliding.
    grip: tuple[float, ...]
    drag: tuple[float, ...]
    #: "free", "rope", or "rigid" for a spring whose stretch adjusts until it holds.
    start: str = FREE
    end: str = FREE
    #: What joins each block to the next: "rope" (the default), "touch" or "rod".
    joints: tuple[str, ...] = ()

    @property
    def count(self) -> int:
        return len(self.mass)

    @property
    def tolerance(self) -> float:
        """Smallest force that counts, so rounding never decides whether something slips."""
        return 1e-9 * (1.0 + sum(map(abs, self.drive)) + sum(self.grip))

    def tie(self, link: int) -> str:
        if link == 0:
            return self.start
        if link == self.count:
            return self.end
        return self.joints[link - 1] if self.joints else ROPE

    def carries(self, link: int) -> Range:
        """The tensions a tight link can have."""
        return {FREE: _NONE, ROPE: _PULL, TOUCH: _PUSH}.get(self.tie(link), _ANY)


@dataclass(frozen=True, slots=True)
class Run:
    """Neighbouring blocks whose ropes are tight, so they move as one."""

    first: int
    last: int
    #: −1, 0 or +1: which way it moves (or starts to move).
    direction: int
    acceleration: float
    #: Tied to a wall by a tight link.
    held: bool

    @property
    def members(self) -> range:
        return range(self.first, self.last + 1)


@dataclass(frozen=True, slots=True)
class Outcome:
    runs: tuple[Run, ...]
    tight: tuple[bool, ...]
    #: Forward friction on each block and the pull in each link.
    friction: tuple[float, ...]
    tension: tuple[float, ...]
    #: At rest Newton's laws may allow a range instead of one value.
    friction_range: tuple[Range, ...]
    tension_range: tuple[Range, ...]

    @property
    def acceleration(self) -> tuple[float, ...]:
        return tuple(run.acceleration for run in self.runs for _ in run.members)

    @property
    def direction(self) -> tuple[int, ...]:
        return tuple(run.direction for run in self.runs for _ in run.members)

    def run_of(self, block: int) -> Run:
        return next(run for run in self.runs if block in run.members)


@dataclass(frozen=True, slots=True)
class Rest:
    """Every way a run of blocks can stay still."""

    tension: tuple[float, ...]
    friction: tuple[float, ...]
    tension_range: tuple[Range, ...]
    friction_range: tuple[Range, ...]


def _clamp(value: float, allowed: Range) -> float:
    return min(max(value, allowed[0]), allowed[1])


def _meet(one: Range, two: Range, tolerance: float) -> Range | None:
    low, high = max(one[0], two[0]), min(one[1], two[1])
    if low > high + tolerance:
        return None
    return (low, high) if low <= high else (high, high)


def rest(chain: Chain, first: int, last: int, left: Range, right: Range) -> Rest | None:
    """Can these blocks stay still, given what the links at both ends can carry?

    Tensions are passed along the row as ranges, once from each end. In a row this gives
    the exact set of possible values, not just an estimate.
    """
    tolerance = chain.tolerance
    members = range(first, last + 1)
    limits = [left, *(chain.carries(link) for link in range(first + 1, last + 1)), right]
    forward: list[Range] = [limits[0]]
    for place, block in enumerate(members, start=1):
        low, high = forward[-1]
        reach = (
            low - chain.drive[block] - chain.grip[block],
            high - chain.drive[block] + chain.grip[block],
        )
        met = _meet(reach, limits[place], tolerance)
        if met is None:
            return None
        forward.append(met)
    backward: list[Range] = [limits[-1]]
    for place, block in reversed(list(enumerate(members))):
        low, high = backward[0]
        reach = (
            low + chain.drive[block] - chain.grip[block],
            high + chain.drive[block] + chain.grip[block],
        )
        met = _meet(reach, limits[place], tolerance)
        if met is None:
            return None
        backward.insert(0, met)
    ranges = []
    for one, two in zip(forward, backward, strict=True):
        met = _meet(one, two, tolerance)
        if met is None:
            return None
        ranges.append(met)
    friction_ranges = []
    for place, block in enumerate(members):
        grip = chain.grip[block]
        low = forward[place][0] - chain.drive[block] - backward[place + 1][1]
        high = forward[place][1] - chain.drive[block] - backward[place + 1][0]
        friction_ranges.append((_clamp(low, (-grip, grip)), _clamp(high, (-grip, grip))))
    tension, friction = _one_way_to_rest(chain, members, ranges)
    if all(abs(chain.drive[block]) <= tolerance for block in members) and (
        not any(tension) and _ANY not in (left, right)
    ):
        # Nothing pulls on any of them, so nothing needs to pull back.
        nothing = (_NONE,) * len(ranges)
        return Rest(tension, friction, nothing, nothing[1:])
    return Rest(tension, friction, tuple(ranges), tuple(friction_ranges))


def _one_way_to_rest(
    chain: Chain, members: range, ranges: Sequence[Range]
) -> tuple[tuple[float, ...], tuple[float, ...]]:
    """One set of forces to draw: friction shared in proportion to what each block can give.

    A rope to the wall carries only what friction cannot; a spring is drawn where it would
    rest without friction.
    """
    drive = sum(chain.drive[block] for block in members)
    grip = sum(chain.grip[block] for block in members)
    start = _clamp(drive if chain.start == RIGID else 0.0, ranges[0])
    end = _clamp(-drive if chain.end == RIGID else 0.0, ranges[-1])
    needed = start - end - drive  # forward friction, all blocks together
    tension, friction = [start], []
    for place, block in enumerate(members, start=1):
        share = needed * chain.grip[block] / grip if grip else 0.0
        limit = chain.grip[block]
        target = tension[-1] - chain.drive[block] - share
        reach = (
            tension[-1] - chain.drive[block] - limit,
            tension[-1] - chain.drive[block] + limit,
        )
        value = _clamp(_clamp(target, reach), ranges[place])
        friction.append(_clamp(tension[-1] - chain.drive[block] - value, (-limit, limit)))
        tension.append(value)
    return tuple(tension), tuple(friction)


def run_forces(
    chain: Chain, first: int, last: int, direction: int
) -> tuple[float, tuple[float, ...], tuple[float, ...]]:
    """Acceleration, friction and the pull after each block, for blocks sliding as one."""
    members = range(first, last + 1)
    friction = tuple(-direction * chain.drag[block] for block in members)
    total = sum(chain.drive[block] for block in members) + sum(friction)
    if abs(total) <= chain.tolerance:
        total = 0.0  # Rounding must not turn a steady speed into a tiny acceleration.
    acceleration = total / sum(chain.mass[block] for block in members)
    tension, pulls = 0.0, []
    for block, rub in zip(members, friction, strict=True):
        tension += chain.mass[block] * acceleration - chain.drive[block] - rub
        pulls.append(tension)
    return acceleration, friction, tuple(pulls)


def total_drive(chain: Chain, first: int, last: int) -> float:
    return sum(chain.drive[first : last + 1])


def total_grip(chain: Chain, first: int, last: int) -> float:
    return sum(chain.grip[first : last + 1])


@dataclass(frozen=True, slots=True)
class _Try:
    run: Run
    friction: tuple[float, ...]
    friction_range: tuple[Range, ...]
    #: Links from the one before the run to the one after it.
    tension: tuple[float, ...]
    tension_range: tuple[Range, ...]


def _still(chain: Chain, first: int, last: int, tight: Sequence[bool]) -> _Try | None:
    def limit(link: int) -> Range:
        if link not in (0, chain.count) or not tight[link]:
            return _NONE
        return chain.carries(link)

    found = rest(chain, first, last, limit(first), limit(last + 1))
    if found is None:
        return None
    held = (first == 0 and tight[0]) or (last == chain.count - 1 and tight[-1])
    return _Try(
        Run(first, last, 0, 0.0, held),
        found.friction,
        found.friction_range,
        found.tension,
        found.tension_range,
    )


def _sliding(chain: Chain, first: int, last: int, direction: int) -> _Try | None:
    acceleration, friction, pulls = run_forces(chain, first, last, direction)
    inner = []
    for link, pull in enumerate(pulls[:-1], start=first + 1):
        allowed = chain.carries(link)
        if not allowed[0] - chain.tolerance <= pull <= allowed[1] + chain.tolerance:
            return None
        inner.append(_clamp(pull, allowed))
    tension = (0.0, *inner, 0.0)
    return _Try(
        Run(first, last, direction, acceleration, False),
        friction,
        tuple((value, value) for value in friction),
        tension,
        tuple((value, value) for value in tension),
    )


def _options(
    chain: Chain, first: int, last: int, tight: Sequence[bool], moving: int, jerked: bool
) -> list[_Try]:
    held = (first == 0 and tight[0]) or (last == chain.count - 1 and tight[-1])
    if moving:
        slide = None if held else _sliding(chain, first, last, moving)
        return [slide] if slide else []
    still = _still(chain, first, last, tight)
    if held:
        return [still] if still else []
    options = [still] if still else []
    drive = total_drive(chain, first, last)
    if jerked:
        directions = [1, -1]
    elif abs(drive) > total_grip(chain, first, last) + chain.tolerance:
        directions = [1 if drive > 0 else -1]
    else:
        directions = []
    for direction in directions:
        slide = _sliding(chain, first, last, direction)
        if slide and slide.run.acceleration * direction > 0:
            options.append(slide)
    return options


def _runs(tight: Sequence[bool]) -> Iterator[tuple[int, int]]:
    first = 0
    for link in range(1, len(tight)):
        if link == len(tight) - 1 or not tight[link]:
            yield first, link - 1
            first = link


def _slack_links_agree(
    chain: Chain, tight: Sequence[bool], loose: frozenset[int], accelerations: Sequence[float]
) -> bool:
    """A slack rope must not be getting longer than it is, nor parted blocks overlap."""
    slightly = chain.tolerance / min(chain.mass)
    for link, is_tight in enumerate(tight):
        if is_tight or link in loose or chain.tie(link) not in (ROPE, TOUCH):
            continue
        behind = accelerations[link - 1] if link else 0.0
        ahead = accelerations[link] if link < chain.count else 0.0
        stretching = ahead - behind if chain.tie(link) == ROPE else behind - ahead
        if stretching > slightly:
            return False
    return True


def solve(
    chain: Chain,
    moving: Sequence[int] | None = None,
    loose: frozenset[int] = frozenset(),
) -> Outcome:
    """What happens at one moment.

    ``moving`` gives the direction in which each block is already moving (0 at rest), and
    ``loose`` the ropes that are slack and so cannot pull at all just now.
    """
    moving = tuple(moving) if moving is not None else (0,) * chain.count
    links = range(chain.count + 1)
    # Blocks closing in on each other, or on the wall, have a slack rope between them.
    closing = {
        link
        for link in links
        if (moving[link - 1] if link else 0) != (moving[link] if link < chain.count else 0)
    }
    loose = loose | closing
    never_tight = {link for link in links if chain.tie(link) == FREE} | loose
    choices = [
        link for link in links if chain.tie(link) in (ROPE, TOUCH) and link not in never_tight
    ]
    # Prefer tight ropes, and prefer the plain rules: only if nothing else fits may a rope
    # jerk a block loose that friction alone could have held.
    for jerked in (False, True):
        for slackened in range(len(choices) + 1):
            for chosen in combinations(choices, slackened):
                tight = [link not in never_tight and link not in chosen for link in links]
                options = [
                    _options(chain, first, last, tight, moving[first], jerked)
                    for first, last in _runs(tight)
                ]
                for tries in product(*options):
                    speeds = [t.run.acceleration for t in tries for _ in t.run.members]
                    if _slack_links_agree(chain, tight, loose, speeds):
                        return _outcome(chain, tight, tries)
    raise NoSolution("No state of rest or motion fits these forces.")


def _outcome(chain: Chain, tight: Sequence[bool], tries: Sequence[_Try]) -> Outcome:
    tension = [0.0] * (chain.count + 1)
    ranges: list[Range] = [_NONE] * (chain.count + 1)
    for found in tries:
        for link, (value, allowed) in enumerate(
            zip(found.tension, found.tension_range, strict=True), start=found.run.first
        ):
            if tight[link]:
                tension[link], ranges[link] = value, allowed
    return Outcome(
        tuple(found.run for found in tries),
        tuple(tight),
        tuple(value for found in tries for value in found.friction),
        tuple(tension),
        tuple(value for found in tries for value in found.friction_range),
        tuple(ranges),
    )
