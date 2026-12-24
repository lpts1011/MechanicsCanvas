"""Every number of a problem in a box of its own, so that a set-up can be filled in.

The boxes are found in the exact notation, which always writes a problem in the same way. That
covers every kind of problem, also those that are not blocks in a row.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from mechanicscanvas.domain.problem import ProblemError
from mechanicscanvas.formatting import exact

from .notation import Case, parse, parse_amount

_NUMBER = r"-?\d+(?:\.\d+)?"
_BOX = re.compile(
    rf"(?:(?P<name>[A-Za-zμθ][\w₀-₉]*|speed) = )?(?<![\w.])(?P<value>{_NUMBER})"
    r"(?:(?P<degrees>°)| (?P<unit>N/m|m/s²|m/s|kg|cm|N|m|s)(?![\w/²]))?"
)
_KINDS = {
    "kg": "mass",
    "N": "force",
    "N/m": "stiffness",
    "m/s²": "acceleration",
    "m/s": "speed",
    "cm": "length",
    "m": "length",
    "s": "time",
    "°": "angle",
    "": "number",
}
_NAMES = {
    "a": "acceleration",
    "u": "start speed",
    "s": "distance",
    "t": "time",
    "μ": "friction μ",
    "μs": "static friction μs",
    "μk": "sliding friction μk",
    "k": "spring k",
    "N": "scale reading N",
    "T": "tension T",
    "period": "period",
    "resistance": "resistance",
    "braking": "braking force",
    "friction": "friction force",
}


@dataclass(frozen=True, slots=True)
class Box:
    label: str
    value: str
    unit: str
    kind: str
    #: Where the number stands in the text.
    start: int
    end: int


def boxes(text: str) -> list[Box]:
    """The numbers of a problem in the exact notation, in the order they are written."""
    end = len(text.split("; find ")[0])
    found = []
    for match in _BOX.finditer(text[:end]):
        name, unit = match["name"] or "", match["degrees"] or match["unit"] or ""
        if name == "g":
            continue
        found.append(
            Box(
                _label(text, match, name, unit),
                match["value"],
                unit,
                _KINDS[unit],
                match.start("value"),
                match.end("value"),
            )
        )
    return found


def _label(text: str, match: re.Match[str], name: str, unit: str) -> str:
    before, after = text[: match.start()], text[match.end() :]
    if name in ("v", "speed"):
        return "end speed" if "goes " in before else "start speed"
    if name:
        label = _NAMES.get(name, f"force {name}")
        # Friction may be said of two pairs of surfaces.
        where = re.match(r" (between|with floor)", after)
        return f"{label} {where[1]}".replace("with floor", "with the floor") if where else label
    if unit == "kg":
        if after.startswith(" on movable pulley"):
            return "mass of the load"
        if "movable pulley" in before:
            return "mass of A"
        if re.search(r"\blift $", before):
            return "mass of the lift"
        if re.search(r"\bon top of $", before):
            return "mass below"
        return "mass on top" if after.startswith(" on top of") else "mass"
    if unit == "°":
        if re.search(r"\bslope $", before):
            return "slope"
        rope = re.search(r"\brope $", before)
        side = re.match(r" (left|right)", after)
        if rope:
            return f"angle of the {side[1]} rope" if side else "angle of the rope"
        force = re.findall(r"([A-Z][\w₀-₉]*) = [^,]*$", before)
        return f"angle of {force[-1]}" if force else "angle"
    if re.search(r"\bafter $", before):
        return {"s": "time", "m": "distance"}.get(unit, "speed reached")
    if re.search(r"\bstretched $", before):
        return "stretch"
    if re.search(r"\bcompressed $", before):
        return "squashed by"
    if re.search(r"\bbrakes from $", before):
        return "speed when it brakes"
    if after.startswith(" above ground"):
        return "height above the ground"
    return {"m/s": "speed", "m": "length", "cm": "length"}.get(unit, "value")


#: What a row of blocks can say about its motion. Its other numbers belong to a block each.
ABOUT_MOTION = (
    "start speed",
    "end speed",
    "distance",
    "time",
    "acceleration",
    "speed reached",
    "height above the ground",
    "period",
)


def filled(text: str, number: int, typed: str) -> Case:
    """The problem with another value in one box. A unit may be typed with it: ``500 g``."""
    box = boxes(text)[number]
    value = parse_amount(typed, box.kind)
    if box.unit == "cm" and re.search(r"[A-Za-z]", typed):
        value *= 100
    if value < 0 and box.kind != "acceleration":
        raise ProblemError(f"The {box.label} cannot be negative.")
    return parse(f"{text[: box.start]}{exact(value)}{text[box.end :]}")
