"""Everything an interface needs, as plain dictionaries (used by the web page).

Every function takes and returns values that JSON can hold. A problem is always passed as its
text in the exact notation, so nothing has to be kept between calls except the last picture,
which is kept only to draw its next frames quickly.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import replace
from functools import lru_cache
from typing import Any

from .domain.problem import Problem, ProblemError, Slot
from .domain.values import Letter
from .drawing.arrows import shown, way_of
from .drawing.canvas import FORCE_COLOURS
from .drawing.free_body import along_surface, free_body
from .drawing.picture import Look, Picture
from .examples import EXAMPLES
from .formatting import STYLE, exact, plain
from .solver.forces import Arrow
from .study import goal
from .study.boxes import ABOUT_MOTION, Box, boxes, filled
from .study.describe import describe
from .study.marking import mark_answer, mark_diagram
from .study.notation import WordsError, parse, parse_amount, parse_with_notes, write
from .study.practice import another
from .study.solution import Answer, Body, Solution, Step
from .study.worked import solve

type Json = dict[str, Any]

_WHAT = {
    "mass": "mass",
    "angle": "angle",
    "friction": "number",
    "force": "force",
    "tilt": "angle",
    "drag": "force",
    "stiffness": "stiffness",
    "stretch": "length",
    "speed": "speed",
}


def style(settings: Mapping[str, Any]) -> Json:
    """Set how answers are written: ``figures`` (2 to 5), ``normal``, ``friction``, ``weight``."""
    if "figures" in settings:
        STYLE.figures = max(2, min(5, int(settings["figures"])))
    for name in ("normal", "friction", "weight"):
        if settings.get(name):
            setattr(STYLE, name, str(settings[name]))
    _solution.cache_clear()
    _picture.cache_clear()
    return {
        "figures": STYLE.figures,
        "normal": STYLE.normal,
        "friction": STYLE.friction,
        "weight": STYLE.weight,
    }


def _error(error: ProblemError) -> Json:
    #: ``words``: it was a question in words, so the page can say what to do with one.
    return {"ok": False, "error": str(error), "words": isinstance(error, WordsError)}


def read(text: str, g: float | None = None) -> Json:
    """Understand the short form. ``g`` is used unless the text gives its own."""
    try:
        case, notes = parse_with_notes(text)
    except ProblemError as error:
        return _error(error)
    if g and not re.search(r"[;,]\s*g\s*=", text):
        case = replace(case, g=g)
    return {"ok": True, "text": write(case), "notes": list(notes)}


@lru_cache(maxsize=24)
def _solution(text: str) -> Solution:
    return solve(parse(text))


@lru_cache(maxsize=8)
def _picture(text: str) -> Picture:
    return Picture(_solution(text))


def _answer(answer: Answer) -> Json:
    return {
        "key": answer.key,
        "name": answer.name,
        "symbol": answer.symbol,
        "text": answer.text,
        "unit": answer.unit,
        "detail": answer.detail,
        "asked": answer.asked,
        #: Whether a typed number can be marked against it.
        "number": answer.value is not None,
    }


def _step(step: Step) -> Json:
    return {
        "title": step.title,
        "lines": list(step.lines),
        "bodies": list(step.blocks),
        "hint": step.hint,
        "kind": step.kind,
    }


def _hidden(body: Body, index: int, solved: Solution) -> Body:
    """The body without its mass, when that is what the question asks for."""
    case = solved.case
    asked = (
        case.unknown == Slot("mass", index)
        if isinstance(case, Problem)
        else getattr(case, "mass", 0.0) is None and not solved.in_letters
    )
    return replace(body, caption="? kg") if asked else body


def _angle(body: Body, arrow: Arrow) -> float:
    x, up = way_of(arrow, along_surface(body))
    return math.degrees(math.atan2(-up, x)) % 360.0


def _body(body: Body, index: int, solution: Solution) -> Json:
    letters = solution.in_letters
    return {
        "index": index,
        "name": body.name,
        "caption": body.caption,
        "tilt": body.tilt,
        "shape": body.shape,
        "svg": free_body(body, letters=letters, index=index),
        "blank": free_body(
            _hidden(body, index, solution), letters=letters, forces=False, index=index
        ),
        "arrows": [
            {
                "kind": arrow.kind,
                "angle": _angle(body, arrow),
                "symbol": arrow.symbol,
            }
            for arrow in shown(body.arrows)
        ],
    }


def solution(text: str) -> Json:
    """Solve a problem and return everything the page shows at time 0."""
    try:
        solved = _solution(text)
        picture = _picture(text)
    except ProblemError as error:
        return _error(error)
    friction = solved.friction
    return {
        "ok": True,
        "text": text,
        "words": describe(solved.case),
        "headline": plain(solved.headline),
        "answers": [_answer(answer) for answer in solved.answers],
        "steps": [_step(step) for step in solved.steps],
        "bodies": [_body(body, n, solved) for n, body in enumerate(solved.bodies)],
        "friction": None
        if friction is None or solved.in_letters
        else {
            "needed": friction.needed,
            "available": friction.available,
            "holds": friction.holds,
        },
        "picture": picture.frame().svg,
        "duration": picture.duration,
        "letters": solved.in_letters,
        "fields": fields(text)["fields"],
        "canFind": isinstance(solved.case, Problem) and not solved.in_letters,
    }


def frame(
    text: str,
    time: float = 0.0,
    forces: bool = True,
    lit: Sequence[int] = (),
    hide: bool = False,
) -> str:
    """The picture at one moment, as SVG. ``hide`` shows "?" for what the question asks for."""
    return _picture(text).frame(time, Look(forces=forces, lit=tuple(lit), hide=hide)).svg


def moment(text: str, time: float) -> Json:
    """Speed, distance and acceleration of every block at one moment."""
    motion = _solution(text).motion
    if motion is None or not motion.moves:
        return {"time": 0.0, "blocks": []}
    now = motion.at(time)
    names = [block.name for block in motion.problem.blocks]
    return {
        "time": now.time,
        "blocks": [
            {"name": name, "x": x, "v": v, "a": a}
            for name, x, v, a in zip(
                names, now.position, now.velocity, now.acceleration, strict=True
            )
        ],
        "ending": motion.ending,
    }


def graph(text: str, points: int = 120) -> Json:
    """Distance and speed of every block over the time shown."""
    motion = _solution(text).motion
    if motion is None or not motion.moves:
        return {"times": [], "blocks": []}
    times = [motion.duration * n / points for n in range(points + 1)]
    moments = [motion.at(time) for time in times]
    return {
        "times": times,
        "blocks": [
            {
                "name": block.name,
                "x": [m.position[n] for m in moments],
                "v": [m.velocity[n] for m in moments],
            }
            for n, block in enumerate(motion.problem.blocks)
        ],
    }


# ----- Changing values ----------------------------------------------------------------------

_LABELS = {
    "mass": "mass",
    "angle": "slope",
    "friction": "friction μ",
    "force": "force",
    "tilt": "angle of the force",
    "drag": "resistance",
    "stiffness": "spring k",
    "stretch": "stretch",
}


def fields(text: str) -> Json:
    """The numbers of a problem, each in a box that can be changed."""
    case = parse(text)
    if not isinstance(case, Problem):
        return {"fields": [_box(n, box) for n, box in enumerate(boxes(write(case)))]}
    found = []
    for slot in goal.slots(case):
        value = goal.current(case, slot)
        unknown = slot == case.unknown
        name = case.blocks[slot.block].name
        label = _LABELS[slot.kind]
        if slot.kind == "drag":
            label = case.blocks[slot.block].drags[slot.number].kind
        if slot.kind == "force":
            label = f"force {case.blocks[slot.block].forces[slot.number].name or 'F'}"
        unit = goal.unit(slot)
        if slot.kind == "tilt" and not isinstance(value, Letter) and not unknown:
            # Written without a sign, as in "at 30° below".
            label = f"{label}, {'below' if value < 0 else 'above'}"
            value = abs(value)
        if slot.kind == "stretch" and not isinstance(value, Letter):
            value, unit = float(f"{100 * value:.12g}"), "cm"
        found.append(
            {
                "slot": [slot.kind, slot.block, slot.number],
                "label": label,
                "block": name
                if len(case.blocks) > 1 and slot.kind not in ("stiffness", "stretch")
                else "",
                "value": "?"
                if unknown
                else value.text
                if isinstance(value, Letter)
                else exact(value),
                "unit": unit,
                "unknown": unknown,
                "find": True,
            }
        )
    found += [_box(n, box) for n, box in enumerate(boxes(write(case))) if box.label in ABOUT_MOTION]
    return {"fields": found}


def _box(number: int, box: Box) -> Json:
    return {
        "slot": ["box", number, 0],
        "label": box.label,
        "block": "",
        "value": box.value,
        "unit": box.unit,
        "unknown": False,
        #: Whether "find a value" works for it.
        "find": False,
    }


def change(text: str, slot: Sequence[Any], value: str) -> Json:
    """Put a new value in one box. Returns the new problem text, or why it cannot be."""
    try:
        case = parse(text)
        if slot[0] == "box":
            return {"ok": True, "text": write(filled(write(case), int(slot[1]), value))}
        if not isinstance(case, Problem):
            raise ProblemError("Change this kind of problem in its text.")
        where = Slot(str(slot[0]), int(slot[1]), int(slot[2]))
        if case.unknown == where:
            case = replace(case, unknown=None, given=None, journey=None, find=())
        if where.kind == "stretch" and not re.search(r"[A-Za-z]", value):
            value += " cm"
        amount = parse_amount(value, _WHAT[where.kind])
        if where.kind == "tilt":
            amount = math.copysign(amount, goal.current(case, where)) if amount >= 0 else amount
        return {"ok": True, "text": write(goal.with_value(case, where, amount))}
    except ProblemError as error:
        return _error(error)


def wants(text: str) -> Json:
    """What can be asked of "find a value": the results, by name."""
    case = parse(text)
    if not isinstance(case, Problem):
        return {"wants": []}
    return {
        "wants": [
            {"quantity": w.quantity, "link": w.link, "name": goal.want_name(case, w)}
            for w in goal.wants(case)
        ]
    }


def find(text: str, slot: Sequence[Any], quantity: str, link: int = 0, target: str = "") -> Json:
    """Which value of ``slot`` gives the wanted result?"""
    kind = {"acceleration": "acceleration", "tension": "force", "stretch": "length"}.get(quantity)
    try:
        case = parse(text)
        if not isinstance(case, Problem):
            raise ProblemError("This works for blocks in a row.")
        where = Slot(str(slot[0]), int(slot[1]), int(slot[2]))
        amount = parse_amount(target, kind) if kind else 0.0
        found = goal.find_value(case, where, goal.Wanted(quantity, link), amount)
        plain_case = replace(case, unknown=None, given=None, journey=None, find=())
        return {
            "ok": True,
            "message": found.text,
            "values": [
                {
                    "value": f"{value.value:.4g} {goal.unit(where)}".strip(),
                    "detail": value.detail,
                    "text": write(goal.with_value(plain_case, where, float(f"{value.value:.6g}"))),
                }
                for value in found.values
            ],
        }
    except ProblemError as error:
        return _error(error)


# ----- Learning -----------------------------------------------------------------------------


def check_diagram(text: str, body: int, drawn: Sequence[Mapping[str, Any]]) -> Json:
    """Mark arrows drawn by the student: ``[{"kind": "weight", "angle": 270}, ...]``."""
    solved = _solution(text)
    marked = mark_diagram(
        solved, solved.bodies[body], [(str(a["kind"]), float(a["angle"])) for a in drawn]
    )
    return {
        "complete": marked.complete,
        "marks": [
            {"ok": m.ok, "text": m.text, "index": m.index, "kind": m.kind} for m in marked.marks
        ],
    }


def check_answer(text: str, number: int, typed: str) -> Json:
    """Mark a typed answer against ``answers[number]``."""
    solved = _solution(text)
    marked = mark_answer(solved.case, solved, solved.answers[number], typed)
    return {"ok": marked.ok, "text": marked.text}


def practise(text: str, seed: int) -> Json:
    """Another problem like this one, with its question in words."""
    try:
        case = another(parse(text), seed)
        if write(case) == text:
            raise ProblemError("This problem has only letters, so there are no numbers to change.")
        return {"ok": True, "text": write(case), "words": describe(case)}
    except ProblemError as error:
        return _error(error)


def as_text(text: str) -> str:
    """The whole solution as plain text, for pasting into a document."""
    solved = _solution(text)
    blocks = [describe(solved.case)]
    for n, step in enumerate(solved.steps, start=1):
        blocks.append("\n".join((f"{n}. {step.title}", *(f"   {plain(x)}" for x in step.lines))))
    asked = solved.asked or solved.answers[:1]
    symbols = [a.symbol for a in asked]
    blocks.append(
        "Answer: "
        + "; ".join(
            # Two answers with one symbol are told apart by their names.
            (f"{a.name}: " if symbols.count(a.symbol) > 1 else "")
            + f"{a.symbol} = {plain(a.text)} {a.detail}".strip()
            for a in asked
        )
    )
    return "\n\n".join(blocks) + "\n"


def examples() -> list[Json]:
    return [
        {"title": e.title, "text": e.text, "description": e.description, "group": e.group}
        for e in EXAMPLES
    ]


def colours() -> dict[str, str]:
    return dict(FORCE_COLOURS)


# ----- When a question cannot be read ----------------------------------------------------------

_TRANSLATE = """Translate the physics question below into one line of text for a program. Do NOT solve it and do not add anything that the question does not say.

Write what is in the row from left to right, with " — " between things and commas inside them:
- blocks: 5 kg on floor | 5 kg on slope 30° | 5 kg hanging | 5 kg on wall
- between blocks: rope | rope over pulley | rod | touching
- at an end: wall — rope — … | ceiling — spring k = 200 N/m, stretched 10 cm — …
- after a block: μ = 0.2 | μs = 0.3, μk = 0.2 | F = 20 N right at 30° above | F = 20 N horizontal (into a slope) | resistance = 40 N | v = 3 m/s up
- what is known about the motion: a = 2 m/s² up | constant speed right | about to slip down | at rest | goes right with u = 0 m/s v = 20 m/s t = 8 s
- ? for the one value to be found, such as F = ? N right or ? kg hanging
- letters instead of numbers are fine: m on slope θ, μ = μ
- at the end, if needed: ; g = 9.81 | ; after 3 s | ; after 2 m | ; find a T N f v s t
Other set-ups, each on its own:
- 70 kg in lift, a = 1.5 m/s² up
- 2 kg on top of 6 kg, μ = 0.4 between, F = 20 N on bottom
- 15 kg held, rope 37° left, rope 53° right (angles from the horizontal)
- 12 kg on movable pulley — rope over pulley — 4 kg on floor
- 5 kg on lorry, μ = 0.35, a = 2 m/s²

Example. Question: "A 5 kg block on a rough 30° incline (μ = 0.2) is joined by a string over a pulley to a hanging 3 kg mass. Find the tension." Answer: 5 kg on slope 30°, μ = 0.2 — rope over pulley — 3 kg hanging; find T

If the question does not fit any of these, answer only: DOES NOT FIT.

Question: """  # noqa: E501


def for_an_assistant(question: str) -> str:
    """Instructions a student can give to any AI chat, to have a question translated, not solved.

    The app itself sends nothing anywhere: the student copies this and pastes the answer back.
    """
    return _TRANSLATE + question.strip()
