"""Changing a problem whose question is about one of its values."""

from __future__ import annotations

from dataclasses import replace

from mechanicscanvas.domain.problem import Place, Problem
from mechanicscanvas.domain.special import Knot, Lift
from mechanicscanvas.domain.values import Letter, is_letter
from mechanicscanvas.study import goal
from mechanicscanvas.study.solution import Solution

#: The direction a new force gets.
USUAL_WAY = {
    Place.FLOOR: "right",
    Place.SLOPE: "up",
    Place.HANGING: "down",
    Place.WALL: "into",
}


def without_question(problem: Problem) -> Problem:
    """The same blocks, with nothing left unknown."""
    return replace(problem, unknown=None, given=None, journey=None, find=())


def filled_in(problem: Problem, solution: Solution | None) -> Problem:
    """The problem to start from when blocks or forces come and go.

    A question such as "find μ of A at constant speed" loses its meaning then, so the value
    that was found takes the place of the "?".
    """
    slot = problem.unknown
    if slot is None:
        return problem if problem.given is None else without_question(problem)
    solved = solution.solved if solution is not None else problem
    base = without_question(solved if isinstance(solved, Problem) else problem)
    value = goal.current(base, slot)
    if is_letter(value):
        return base
    return goal.with_value(base, slot, float(f"{value:.4g}"))


def still_asked(solution: Solution) -> Solution:
    """The solution to draw while the student is trying: "?" where the found value would be."""
    case, solved = solution.case, solution.solved
    if isinstance(case, (Lift, Knot)) and case.mass is None:
        return replace(
            solution, bodies=(replace(solution.bodies[0], caption="?"), *solution.bodies[1:])
        )
    if not isinstance(case, Problem) or case.unknown is None or not isinstance(solved, Problem):
        return solution
    slot = case.unknown
    value = goal.current(solved, slot)
    if is_letter(value) or not value:
        return solution
    bodies = list(solution.bodies)
    if slot.kind == "mass":
        bodies[slot.block] = replace(bodies[slot.block], caption="?")
    # A letter is a number with a name, so the picture keeps its shape and shows the "?".
    unknown = goal.with_value(solved, slot, Letter("?", value))
    return replace(solution, solved=unknown, bodies=tuple(bodies))
