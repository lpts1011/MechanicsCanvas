"""What the other results are when a whole stretch of values keeps everything at rest.

With "? kg hanging, at rest" the mass may be anything between two limits, and then so may the
tension and the friction. The picture has to use one value, but no answer may rest on it.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import replace

from mechanicscanvas.domain.problem import Problem, ProblemError
from mechanicscanvas.formatting import final, number, quantity

from .goal import current, unit, with_value
from .settle import slot_symbol
from .solution import Answer, Step

type Limits = tuple[float | None, float | None]


def spread_out(
    problem: Problem, limits: Limits, drawn: Problem, answers: Sequence[Answer]
) -> tuple[list[Answer], list[Step], bool]:
    """The answers as stretches, the working for them, and whether anything really varies."""
    slot = problem.unknown
    assert slot is not None
    name, of = slot_symbol(problem, slot), unit(slot)
    low, high = limits
    ends: list[tuple[float, list[Answer]]] = []
    # Just inside each limit friction is as large as it can be. Without an upper limit, two large
    # values show whether something keeps growing.
    places = [
        low * (1 + 1e-9) if low is not None else (high or 1.0) * 1e-7,
        high * (1 - 1e-9) if high is not None else (low or 1.0) * 1e3,
    ]
    for value in places:
        found = _answers_at(problem, value)
        if found is None:
            return [a for a in answers if a.key == "a"], [], True
        ends.append((value, found))
    new, lines, varies = [], [], False
    if low is None and high is None:
        # Whatever the value, it rests: only what never changes is worth saying.
        ends = [(value, _answers_at(problem, value) or []) for value in (1.0, 50.0)]
    for answer in answers:
        first, last = (_same(answer, found) for _, found in ends)
        now = answer.value
        if first is None or last is None or now is None:
            varies = varies or answer.key != "a"
            continue
        one, two = _signed(first), _signed(last)
        steady = math.isclose(one, two, rel_tol=1e-6, abs_tol=1e-6)
        if steady and math.isclose(now, abs(one), rel_tol=1e-6, abs_tol=1e-6):
            new.append(answer)
            continue
        varies = True
        if low is None and high is None:
            continue
        text, detail = _stretch(first, last, open_above=high is None)
        new.append(replace(answer, text=text, value=None, detail=detail))
        shown = [
            f"for {name} = {_shown(limit, of)}, {answer.symbol} = {quantity(at.value or 0.0, at.unit)}"
            + (f" {at.detail}" if at.detail else "")
            for limit, at in ((low, first), (high, last))
            if limit is not None
        ]
        lines.append("; ".join(shown)[:1].upper() + "; ".join(shown)[1:] + ".")
    if not varies:
        return new, [], False
    lines.append(
        f"The pictures are drawn for {example_of(problem, drawn)}, "
        + ("as an example." if (low is None) == (high is None) else "the limit itself.")
    )
    step = Step(
        "See what else depends on it",
        tuple(lines),
        tuple(range(len(problem.blocks))),
        "What are the other forces at each limit?",
        "tension",
    )
    return new, [step], True


def _shown(value: float, of: str) -> str:
    return f"{number(value)}°" if of == "°" else quantity(value, of)


def example_of(problem: Problem, drawn: Problem) -> str:
    """The unknown with its value in the problem that is drawn: ``m_B = 1.72 kg``."""
    slot = problem.unknown
    assert slot is not None
    return f"{slot_symbol(problem, slot)} = {_shown(float(current(drawn, slot)), unit(slot))}"


def _answers_at(problem: Problem, value: float) -> list[Answer] | None:
    from mechanicscanvas.solver.motion import simulate

    from .worked import _Writer

    assert problem.unknown is not None
    try:
        filled = with_value(replace(problem, unknown=None, given=None), problem.unknown, value)
        writer = _Writer(simulate(filled))
        return writer.answers() if writer.analysis.at_rest else None
    except (ProblemError, ArithmeticError):
        return None


def _same(answer: Answer, among: Sequence[Answer]) -> Answer | None:
    found = [a for a in among if (a.key, a.symbol) == (answer.key, answer.symbol)]
    return found[0] if len(found) == 1 and found[0].value is not None else None


_BACK = ("down", "left")


def _signed(answer: Answer) -> float:
    """Its size, negative if it points down or to the left."""
    size = answer.value or 0.0
    return -size if any(word in answer.detail for word in _BACK) else size


def _stretch(first: Answer, last: Answer, *, open_above: bool) -> tuple[str, str]:
    one, two = first.value or 0.0, last.value or 0.0
    of = first.unit
    if first.detail != last.detail and one > 1e-6 and two > 1e-6 and not open_above:
        return f"{final(one, of)} {first.detail} to {final(two, of)} {last.detail}", ""
    detail = first.detail or last.detail
    if open_above:
        return f"{'at least' if two > one else 'at most'} {final(one, of)}", detail
    low, high = sorted((one, two))
    if low < 1e-5 * high:
        return f"up to {final(high, of)}", detail
    return f"{final(low, of)} to {final(high, of)}", detail
