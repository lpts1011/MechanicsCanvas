"""Changing a problem one piece at a time, keeping it one that can be solved.

Adding or moving a block often means a rope must now go over a pulley, or need not any
more. These functions work that out, so nobody has to repair the row by hand.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import replace
from itertools import product

from .problem import (
    FORCE_DIRECTIONS,
    HEADINGS,
    MAX_BLOCKS,
    PULLEY,
    ROPE,
    Block,
    Force,
    Place,
    Problem,
    ProblemError,
    Tie,
    check,
    forward_sign,
    group,
    names,
)

NEW_MASS = 2.0
NEW_ANGLE = 30.0


def _fits(problem: Problem) -> Problem | None:
    try:
        return check(problem)
    except ProblemError:
        return None


def _with_joints(problem: Problem, wished: tuple[str, ...]) -> Problem:
    """The problem with pulleys where they are needed, as close to ``wished`` as possible."""
    options = [(joint, ROPE if joint == PULLEY else PULLEY) for joint in wished]
    choices = sorted(
        product(*options),
        key=lambda joints: sum(a != b for a, b in zip(joints, wished, strict=True)),
    )
    for joints in choices:
        fitted = _fits(replace(problem, joints=joints))
        if fitted is not None:
            return fitted
    return check(replace(problem, joints=wished))  # raises, and says what is wrong


def _spare_name(problem: Problem) -> str:
    taken = {block.name for block in problem.blocks}
    return next(name for name in names() if name not in taken)


def _shifted(problem: Problem, by: Callable[[int], int | None]) -> Problem:
    """Move everything that points at a block by its place; drop what pointed at a lost one."""
    unknown, given, journey, ground = (
        problem.unknown,
        problem.given,
        problem.journey,
        problem.ground,
    )
    if unknown is not None:
        there = by(unknown.block)
        unknown = None if there is None else replace(unknown, block=there)
    if given is not None:
        there = by(given.block)
        given = None if there is None else replace(given, block=there)
    if journey is not None:
        there = by(journey.block)
        journey = None if there is None else replace(journey, block=there)
    if ground is not None:
        there = by(ground[0])
        ground = None if there is None else (there, ground[1])
    return replace(problem, unknown=unknown, given=given, journey=journey, ground=ground)


def _pull(problem: Problem) -> float:
    """How hard the forces pull the row forwards (negative: backwards), without the weights."""
    return sum(
        float(force.size)
        * math.cos(math.radians(force.angle))
        * forward_sign(problem, index, force.direction)
        for index, block in enumerate(problem.blocks)
        for force in block.forces
        if force.direction in (*HEADINGS[block.place], "horizontal")
    )


def add_block(problem: Problem, place: Place) -> tuple[Problem, int]:
    """Join a new block to the row, where it fits. Returns the problem and the block's index.

    It goes behind a pull if it can, so that the rope between them is tight.
    """
    if len(problem.blocks) >= MAX_BLOCKS:
        raise ProblemError(f"{MAX_BLOCKS} blocks is the most.")
    angle = 0.0
    if place is Place.SLOPE:
        slopes = [block.angle for block in problem.blocks if block.place is Place.SLOPE]
        angle = slopes[-1] if slopes else NEW_ANGLE
    block = Block(_spare_name(problem), NEW_MASS, place, angle)
    blocks, count = problem.blocks, len(problem.blocks)
    # Something hanging next to a table or a slope goes over its edge; two alike share a rope.
    over_first = (PULLEY, ROPE) if place is Place.HANGING else (ROPE, PULLEY)
    at_end = replace(problem, blocks=(*blocks, block))
    at_start = replace(_shifted(problem, lambda n: n + 1), blocks=(block, *blocks))
    for joint in over_first:
        ends = [
            (problem.end, replace(at_end, joints=(*problem.joints, joint)), count),
            (problem.start, replace(at_start, joints=(joint, *problem.joints)), 0),
        ]
        for tie, longer, index in reversed(ends) if _pull(problem) > 0 else ends:
            made = _fits(longer) if tie is None else None
            if made is not None:
                return made, index
    where = {
        Place.FLOOR: "on the floor",
        Place.SLOPE: "on a slope",
        Place.HANGING: "that hangs",
        Place.WALL: "against a wall",
    }[place]
    raise ProblemError(
        f"There is no end of the row where another block {where} fits. Remove a block or the "
        "wall first, or start a new problem."
    )


def remove_block(problem: Problem, index: int) -> Problem:
    if len(problem.blocks) == 1:
        raise ProblemError("A problem needs at least one block.")
    blocks = (*problem.blocks[:index], *problem.blocks[index + 1 :])
    joints = list(problem.joints)
    if index == 0:
        joints.pop(0)
    elif index == len(problem.blocks) - 1:
        joints.pop()
    else:
        after = joints.pop(index)
        joints[index - 1] = PULLEY if PULLEY in (joints[index - 1], after) else joints[index - 1]
    problem = _shifted(problem, lambda n: None if n == index else n - (n > index))
    return _with_joints(replace(problem, blocks=blocks, joints=tuple(joints)), tuple(joints))


def _replace_block(problem: Problem, index: int, block: Block) -> tuple[Block, ...]:
    return (*problem.blocks[:index], block, *problem.blocks[index + 1 :])


def change_block(problem: Problem, index: int, block: Block) -> Problem:
    """Put ``block`` in place of the one at ``index``."""
    old = problem.blocks[index]
    blocks = _replace_block(problem, index, block)
    if block.speed != old.speed or block.heading != old.heading:
        # Ropes give the row one speed, so the newest one counts.
        blocks = tuple(
            other if n == index else replace(other, speed=0.0, heading="")
            for n, other in enumerate(blocks)
        )
    if block.place is old.place and block.angle != old.angle:
        # Blocks joined on the same slope stay on one slope.
        blocks = tuple(
            replace(other, angle=block.angle)
            if other.place is Place.SLOPE and group(problem, n) == group(problem, index)
            else other
            for n, other in enumerate(blocks)
        )
    changed = replace(problem, blocks=blocks)
    if block.place is old.place:
        return check(changed)
    return _with_joints(changed, problem.joints)


def _carry_over(force: Force, old: Place, new: Place) -> Force | None:
    """The same force somewhere else, if it still means something there."""
    if force.direction in FORCE_DIRECTIONS[new] and new is not Place.HANGING:
        return force
    if new is Place.HANGING:
        return Force(force.size, force.direction) if force.direction in ("up", "down") else None
    along = {"right": "up", "left": "down", "up": "right", "down": "left"}
    if old in (Place.FLOOR, Place.SLOPE) and force.direction in along:
        turned = along[force.direction]
        if turned in HEADINGS[new]:
            return Force(force.size, turned, force.angle)
    return None


def move_block(problem: Problem, index: int, place: Place, angle: float = NEW_ANGLE) -> Problem:
    """Put a block somewhere else. Forces and speeds that make no sense there are dropped."""
    block = problem.blocks[index]
    forces = tuple(_carry_over(force, block.place, place) for force in block.forces)
    moved = Block(
        block.name,
        block.mass,
        place,
        angle if place is Place.SLOPE else 0.0,
        0.0 if place is Place.HANGING else block.static,
        0.0 if place is Place.HANGING else block.kinetic,
        tuple(force for force in forces if force is not None),
        drags=block.drags,
    )
    return change_block(problem, index, moved)


def set_tie(problem: Problem, index: int, tie: Tie | None) -> Problem:
    """Tie the end nearest to block ``index`` to a wall, or (with None) untie it."""
    if tie is None:
        return check(replace(problem, start=None, end=None))
    at_end = problem.end is not None or (
        problem.start is None and index == len(problem.blocks) - 1 and index > 0
    )
    blocks = problem.blocks
    if not tie.is_spring:
        blocks = tuple(replace(block, speed=0.0, heading="") for block in blocks)
    return check(
        replace(
            problem,
            blocks=blocks,
            start=None if at_end else tie,
            end=tie if at_end else None,
        )
    )
