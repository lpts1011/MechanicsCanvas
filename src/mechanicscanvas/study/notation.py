"""Type a problem instead of building it, and write a built one back as text.

    5 kg on slope 30°, μ = 0.2 — rope over pulley — 3 kg hanging

Dashes separate the things in the row, commas separate what is said about one of them.
Reading is forgiving (incline, ramp, string, mu, deg); writing always gives one form.
"""

from __future__ import annotations

import re
from dataclasses import replace

from mechanicscanvas.domain.problem import (
    DEFAULT_G,
    FORCE_DIRECTIONS,
    HEADINGS,
    After,
    Block,
    Force,
    Place,
    Problem,
    ProblemError,
    Tie,
    check,
    names,
)
from mechanicscanvas.formatting import exact

EXAMPLE = "5 kg on slope 30°, μ = 0.2 — rope over pulley — 3 kg hanging"

_NUMBER = r"(\d+(?:\.\d*)?(?:e[+-]?\d+)?|\.\d+(?:e[+-]?\d+)?)"
_NAME = r"[A-Za-z][A-Za-z0-9]{0,3}"
_MASS = {"kg": 1.0, "g": 1e-3, "t": 1e3}
_FORCE = {"n": 1.0, "kn": 1e3, "mn": 1e-3}
_LENGTH = {"m": 1.0, "cm": 1e-2, "mm": 1e-3, "km": 1e3}
_STIFF = {"n/m": 1.0, "n/cm": 1e2, "n/mm": 1e3, "kn/m": 1e3}
_SPEED = {"m/s": 1.0, "cm/s": 1e-2, "km/h": 1 / 3.6}
_TIME = {"s": 1.0, "ms": 1e-3, "min": 60.0, "h": 3600.0}

_FLOOR_WORDS = (
    r"(?:floor|table|ground|surface|desk|flat|level|horizontal(?: surface| table| floor)?)"
)
_SLOPE_WORDS = r"(?:slope|incline|inclined plane|ramp|plane|hill)"
_SMOOTH = r"(?:smooth|frictionless|no friction)"
_DEGREES = r"(?:°|deg(?:ree)?s?)?"


def _clean(text: str) -> str:
    for old, new in {
        "，": ",",
        "；": ";",
        "：": ":",
        "（": "(",
        "）": ")",
        "＝": "=",
        "µ": "μ",
        "º": "°",
        "\u00a0": " ",
        "\n": " ",
    }.items():
        text = text.replace(old, new)
    text = re.sub(r"\b(?:mu|friction coefficient|coefficient of friction)\b", "μ", text, flags=re.I)
    text = re.sub(r"\bmu_?(?=[sk]\b)", "μ", text, flags=re.I)
    text = re.sub(r"μ_(?=[sk])", "μ", text)
    return text.strip()


def _scaled(amount: str, unit: str, units: dict[str, float], what: str) -> float:
    try:
        # Divide where the unit is smaller, so 10 cm is exactly 0.1 m.
        factor = units[unit.lower()]
        return (
            float(amount) / round(1 / factor)
            if factor < 1 and _whole(1 / factor)
            else (float(amount) * factor)
        )
    except KeyError:
        known = ", ".join(units)
        raise ProblemError(f"“{amount} {unit}” is not a {what}. Units: {known}.") from None


def _whole(value: float) -> bool:
    return abs(value - round(value)) < 1e-9


def parse_problem(text: str) -> Problem:
    """Read a whole problem, or raise ProblemError with a message that says what to change."""
    cleaned = _clean(text)
    if not cleaned:
        raise ProblemError(f"Type a problem, such as: {EXAMPLE}")
    settings: dict[str, object] = {}
    parts: list[list[str]] = []
    for piece in re.split(r"\s*(?:—|–|--+|\s-\s)\s*", cleaned):
        clauses = []
        for clause in re.split(r"[,;]", piece):
            clause = clause.strip().rstrip(".")
            if clause and not _setting(clause, settings):
                clauses.append(clause)
        parts.append(clauses)
    while parts and not parts[-1]:
        parts.pop()
    return _build(parts, settings)


def _setting(clause: str, settings: dict[str, object]) -> bool:
    """``g = 10`` and ``after 3 s`` belong to the whole problem, wherever they are written."""
    match = re.fullmatch(rf"g\s*=\s*{_NUMBER}\s*(?:m/s(?:\^?2|²)|N/kg)?", clause)
    if match:
        settings["g"] = float(match[1])
        return True
    match = re.fullmatch(rf"after\s+{_NUMBER}\s*([a-z]+)", clause, re.I)
    if match:
        unit = match[2].lower()
        if unit in _TIME:
            settings["after"] = After(_scaled(match[1], unit, _TIME, "time"), "s")
        else:
            settings["after"] = After(_scaled(match[1], unit, _LENGTH, "time or distance"), "m")
        return True
    return False


def _build(parts: list[list[str]], settings: dict[str, object]) -> Problem:
    blocks: list[tuple[str | None, Block]] = []
    pulleys: list[bool] = []
    start: Tie | None = None
    end: Tie | None = None
    wall = False
    #: What was read since the last block or wall: a rope (over a pulley or not) or a spring.
    link: bool | Tie | None = None
    for number, clauses in enumerate(parts):
        if not clauses:
            raise ProblemError("There is nothing between two of the dashes.")
        head = clauses[0]
        joint = _link(clauses)
        if joint is not None:
            if link is not None:
                raise ProblemError(
                    "A rope and a spring cannot be joined to each other here: put a block "
                    "between them."
                    if isinstance(link, Tie) or isinstance(joint, Tie)
                    else "There are two ropes with no block between them."
                )
            if number == 0 and not isinstance(joint, Tie):
                raise ProblemError("Start with a block or a wall, not with a rope.")
            link = joint
            continue
        if re.fullmatch(r"(?:a |the )?(?:wall|ceiling|support|hook)", head, re.I):
            if len(clauses) > 1:
                raise ProblemError(f"“{clauses[1]}” does not fit a wall.")
            if number == 0:
                wall = True
                continue
            if number != len(parts) - 1 or not blocks:
                raise ProblemError("A wall can only be at an end of the row.")
            if link is None:
                raise ProblemError(
                    "Say what joins the last block to the wall: — rope — or — spring"
                )
            end = _tie(link)
            link = None
            continue
        name, block = _block(clauses)
        if not blocks:
            if wall and link is None:
                raise ProblemError("Say what joins the wall to the block: — rope — or — spring")
            start = None if link is None else _tie(link)
        elif link is None:
            raise ProblemError("Say how the blocks are joined: — rope — or — rope over pulley —")
        elif isinstance(link, Tie):
            raise ProblemError(
                "A spring can only join a block to a wall. Two blocks need a rope between them."
            )
        else:
            pulleys.append(link)
        blocks.append((name, block))
        link = None
    if isinstance(link, Tie):
        end = link
    elif link is not None:
        raise ProblemError("The last rope leads nowhere: add a block or a wall after it.")
    after = settings.get("after")
    g = settings.get("g", DEFAULT_G)
    assert isinstance(g, float) and (after is None or isinstance(after, After))
    return check(Problem(_named(blocks), tuple(pulleys), start, end, g, after))


def _named(blocks: list[tuple[str | None, Block]]) -> tuple[Block, ...]:
    """Blocks without a name take the letter of their place in the row, if it is free."""
    taken = {name for name, _ in blocks if name}
    spare = [letter for letter in names() if letter not in taken]
    letters = list(names())
    result = []
    for index, (name, block) in enumerate(blocks):
        if name is None:
            name = letters[index] if letters[index] in spare else spare[0]
            spare.remove(name)
        result.append(replace(block, name=name))
    return tuple(result)


def _tie(link: bool | Tie) -> Tie:
    if isinstance(link, Tie):
        return link
    if link:
        raise ProblemError("A rope tied to a wall needs no pulley here. Write: — rope —")
    return Tie()


def _link(clauses: list[str]) -> bool | Tie | None:
    """A rope (True when it goes over a pulley) or a spring; None if this is neither."""
    head = clauses[0]
    if re.fullmatch(
        r"(?:a |the )?(?:light |massless )?(?:(?:rope|string|cord|cable|thread)s?\s*)?"
        r"(?:(?:goes |passing |passes )?over\s+)?(?:a |the )?"
        r"(?:smooth |frictionless |light )?pulley",
        head,
        re.I,
    ):
        _only(clauses, "a pulley")
        return True
    if re.fullmatch(r"(?:a |the )?(?:light )?(?:rope|string|cord|cable|thread)", head, re.I):
        _only(clauses, "a rope")
        return False
    match = re.fullmatch(
        rf"(?:a |the )?spring(?:\s*[,:]?\s*(?:k\s*=?\s*)?{_NUMBER}\s*([a-z/]+))?", head, re.I
    )
    if not match:
        return None
    stiffness = _scaled(match[1], match[2], _STIFF, "stiffness") if match[1] else None
    stretch: float | None = None
    for clause in clauses[1:]:
        found = re.fullmatch(rf"k\s*=\s*{_NUMBER}\s*([a-z/]+)", clause, re.I)
        if found:
            stiffness = _scaled(found[1], found[2], _STIFF, "stiffness")
            continue
        found = re.fullmatch(
            rf"(stretched|extended|extension|compressed|squashed|compression)\s*(?:by|=)?\s*"
            rf"{_NUMBER}\s*([a-z]+)",
            clause,
            re.I,
        )
        if not found:
            raise ProblemError(
                f"“{clause}” does not fit a spring. Write: spring k = 200 N/m, stretched 10 cm"
            )
        stretch = _scaled(found[2], found[3], _LENGTH, "length")
        if found[1].lower() in ("compressed", "squashed", "compression"):
            stretch = -stretch
    if stiffness is None:
        raise ProblemError("Give the spring its stiffness: spring k = 200 N/m")
    return Tie(stiffness, stretch)


def _only(clauses: list[str], what: str) -> None:
    if len(clauses) > 1:
        raise ProblemError(f"“{clauses[1]}” does not fit {what}. Put it with a block instead.")


def _block(clauses: list[str]) -> tuple[str | None, Block]:
    match = re.fullmatch(
        rf"(?:({_NAME})\s*[:=]\s*)?(?:a |an )?{_NUMBER}\s*(kg|g|t)\b\s*"
        r"(?:block|box|mass|crate|body|object|weight)?\s*(.*)",
        clauses[0],
        re.I,
    )
    if not match:
        raise ProblemError(
            f"“{clauses[0]}” is not a block, a rope, a pulley, a spring or a wall. "
            "A block starts with its mass: 5 kg on floor"
        )
    name = match[1]
    label = name or "the block"
    block = Block("", _scaled(match[2], match[3], _MASS, "mass"), Place.FLOOR)
    placed = False
    rough = False
    static: float | None = None
    kinetic: float | None = None
    rest = match[4].strip()
    for clause in ([rest] if rest else []) + clauses[1:]:
        place = _place(clause)
        if place is not None:
            if placed:
                raise ProblemError(f"“{clause}”: it was already said where {label} is.")
            placed = True
            block = replace(block, place=place[0], angle=place[1])
            rough = place[2] == "rough"
            continue
        found = re.fullmatch(rf"μ\s*([sk])?\s*=?\s*{_NUMBER}", clause, re.I)
        if found:
            value = float(found[2])
            kind = (found[1] or "").lower()
            static = value if kind != "k" else static
            kinetic = value if kind != "s" else kinetic
            continue
        if re.fullmatch(_SMOOTH, clause, re.I):
            static = kinetic = 0.0
            continue
        speed = re.fullmatch(
            rf"(?:v|speed|moving|sliding)\s*=?\s*(?:at\s+)?{_NUMBER}\s*([a-z/]+)\s*(.*)",
            clause,
            re.I,
        ) or re.fullmatch(rf"moving\s+(?P<way>.+?)\s+at\s+{_NUMBER}\s*([a-z/]+)", clause, re.I)
        if speed:
            groups = speed.groups()
            amount, unit, way = (
                (groups[1], groups[2], groups[0]) if "way" in speed.groupdict() else groups
            )
            value = _scaled(amount, unit, _SPEED, "speed")
            if value:
                block = replace(block, speed=value, heading=_way(way, clause))
            continue
        force = _force(clause)
        if force is None:
            raise ProblemError(
                f"“{clause}” is not clear. A block can have: μ = 0.2, F = 20 N right at 30°, "
                "v = 3 m/s right."
            )
        block = replace(block, forces=(*block.forces, force))
    if not placed:
        raise ProblemError(f"Say where {label} is: on floor, on slope 30°, or hanging.")
    if rough and static is None and kinetic is None:
        raise ProblemError(f"Give {label} its friction, such as μ = 0.2.")
    static = kinetic if static is None else static
    kinetic = static if kinetic is None else kinetic
    block = replace(block, static=static or 0.0, kinetic=kinetic or 0.0)
    return name, _with_directions(block, label)


def _place(clause: str) -> tuple[Place, float, str] | None:
    if re.fullmatch(
        r"(?:is )?(?:hanging|hangs|hung|suspended)(?: freely| down| vertically)?", clause, re.I
    ):
        return Place.HANGING, 0.0, ""
    texture = r"(rough |smooth |frictionless )?"
    if match := re.fullmatch(
        rf"(?:rests |sits |lies )?(?:on|at) (?:a |an |the )?{texture}{_FLOOR_WORDS}", clause, re.I
    ):
        return Place.FLOOR, 0.0, (match[1] or "").strip().lower()
    match = re.fullmatch(
        rf"(?:rests |sits |lies )?(?:on|at) (?:a |an |the )?{texture}{_SLOPE_WORDS}"
        rf"\s*(?:of|at|with|=)?\s*{_NUMBER}\s*{_DEGREES}",
        clause,
        re.I,
    )
    if match:
        return Place.SLOPE, float(match[2]), (match[1] or "").strip().lower()
    match = re.fullmatch(
        rf"(?:rests |sits |lies )?(?:on|at) (?:a |an |the )?{texture}{_NUMBER}\s*{_DEGREES}\s*"
        rf"{texture}{_SLOPE_WORDS}",
        clause,
        re.I,
    )
    if match:
        return Place.SLOPE, float(match[2]), (match[1] or match[3] or "").strip().lower()
    if re.search(rf"\b{_SLOPE_WORDS}\b", clause, re.I) and re.match(r"(?:on|at)\b", clause, re.I):
        raise ProblemError("Give the slope its angle: on slope 30°")
    return None


_WAYS = {
    "right": "right",
    "to the right": "right",
    "rightwards": "right",
    "left": "left",
    "to the left": "left",
    "leftwards": "left",
    "up": "up",
    "upwards": "up",
    "down": "down",
    "downwards": "down",
    "horizontal": "horizontal",
    "horizontally": "horizontal",
    "": "",
}


def _way(text: str, clause: str) -> str:
    """A direction word; “up the slope” is the same as “up”. Empty when none was given."""
    word = re.sub(rf"\s*(?:along )?(?:the )?{_SLOPE_WORDS}$", "", text.strip().lower()).strip()
    word = re.sub(r"^(?:to the|along the)\s+(?=up|down)", "", word)
    if word not in _WAYS:
        raise ProblemError(
            f"“{clause}”: “{text.strip()}” is not a direction. "
            "Use right, left, up, down or horizontal."
        )
    return _WAYS[word]


def _force(clause: str) -> Force | None:
    match = re.fullmatch(
        rf"(F\d*\s*=|force(?:\s*=|\s+of)?|pull(?:ed)?(?:\s+by|\s+with|\s*=)?|"
        rf"push(?:ed)?(?:\s+by|\s+with|\s*=)?)\s*{_NUMBER}\s*([a-z]+)\s*(.*)",
        clause,
        re.I,
    )
    if not match:
        return None
    pushing = match[1].lower().startswith("push")
    size = _scaled(match[2], match[3], _FORCE, "force")
    rest = match[4].strip()
    angle = 0.0
    tilt = re.search(
        rf"(?:\bat\s+)?{_NUMBER}\s*(?:°|deg(?:ree)?s?)\s*"
        r"(above|below|up|down|upwards|downwards)?"
        r"(?:\s*(?:to|from)?\s*(?:the\s+)?(?:horizontal|surface|slope|floor|table|incline))?",
        rest,
        re.I,
    )
    if tilt:
        angle = float(tilt[1])
        side = (tilt[2] or ("below" if pushing else "above")).lower()
        if side in ("below", "down", "downwards"):
            angle = -angle
        rest = (rest[: tilt.start()] + rest[tilt.end() :]).strip()
    return Force(size, _way(rest, clause), angle)


def _with_directions(block: Block, label: str) -> Block:
    """Fill in the obvious direction where none was given, or ask when none is obvious."""
    usual = {Place.FLOOR: "right", Place.SLOPE: "up", Place.HANGING: ""}[block.place]
    forces = []
    for force in block.forces:
        direction = force.direction or usual
        if not direction:
            raise ProblemError(f"Say whether the force on {label} points up or down.")
        if direction == "horizontal" and block.place is Place.FLOOR:
            direction = "right"
        if direction not in FORCE_DIRECTIONS[block.place]:
            allowed = ", ".join(FORCE_DIRECTIONS[block.place])
            raise ProblemError(f"A force on {label} can point: {allowed}.")
        forces.append(replace(force, direction=direction))
    heading = block.heading
    if block.speed:
        heading = heading or usual
        if heading not in HEADINGS[block.place]:
            raise ProblemError(
                f"Say which way {label} moves: {' or '.join(HEADINGS[block.place])}."
            )
    return replace(block, forces=tuple(forces), heading=heading if block.speed else "")


# ----- Writing --------------------------------------------------------------------------


def _write_block(block: Block, usual_name: str) -> str:
    where = {
        Place.FLOOR: "on floor",
        Place.SLOPE: f"on slope {exact(block.angle)}°",
        Place.HANGING: "hanging",
    }[block.place]
    text = "" if block.name == usual_name else f"{block.name} = "
    text += f"{exact(block.mass)} kg {where}"
    if block.static or block.kinetic:
        if block.static == block.kinetic:
            text += f", μ = {exact(block.static)}"
        else:
            text += f", μs = {exact(block.static)}, μk = {exact(block.kinetic)}"
    for force in block.forces:
        text += f", F = {exact(force.size)} N {force.direction}"
        if force.angle:
            side = "above" if force.angle > 0 else "below"
            text += f" at {exact(abs(force.angle))}° {side}"
    if block.speed:
        text += f", v = {exact(block.speed)} m/s {block.heading}"
    return text


def _write_tie(tie: Tie) -> str:
    if tie.stiffness is None:
        return "rope"
    text = f"spring k = {exact(tie.stiffness)} N/m"
    if tie.stretch is not None:
        word = "compressed" if tie.stretch < 0 else "stretched"
        centimetres = float(f"{abs(tie.stretch) * 100:.13g}")
        text += f", {word} {exact(centimetres)} cm"
    return text


def write_problem(problem: Problem) -> str:
    """The problem as text that ``parse_problem`` reads back unchanged."""
    parts: list[str] = []
    top = "ceiling" if problem.blocks[0].place is Place.HANGING else "wall"
    if problem.start is not None:
        parts += [top, _write_tie(problem.start)]
    letters = list(names())
    for index, block in enumerate(problem.blocks):
        if index:
            parts.append("rope over pulley" if problem.pulleys[index - 1] else "rope")
        parts.append(_write_block(block, letters[index]))
    if problem.end is not None:
        top = "ceiling" if problem.blocks[-1].place is Place.HANGING else "wall"
        parts += [_write_tie(problem.end), top]
    text = " — ".join(parts)
    if problem.g != DEFAULT_G:
        text += f"; g = {exact(problem.g)}"
    if problem.after is not None:
        text += f"; after {exact(problem.after.amount)} {problem.after.unit}"
    return text


# ----- Single values, for the boxes in the panel ------------------------------------------

_AMOUNTS: dict[str, tuple[dict[str, float], str]] = {
    "mass": (_MASS, "kg"),
    "force": (_FORCE, "n"),
    "length": (_LENGTH, "m"),
    "stiffness": (_STIFF, "n/m"),
    "speed": (_SPEED, "m/s"),
    "time": (_TIME, "s"),
    "acceleration": ({"m/s²": 1.0, "m/s^2": 1.0, "m/s2": 1.0}, "m/s²"),
    "angle": ({"°": 1.0, "deg": 1.0, "degrees": 1.0}, "°"),
    "number": ({"": 1.0}, ""),
}


def parse_amount(text: str, what: str) -> float:
    """Read ``500 g`` as 0.5 (kilograms). Without a unit, the usual one is meant."""
    units, usual = _AMOUNTS[what]
    match = re.fullmatch(rf"([-−+]?)\s*{_NUMBER}\s*(\S*)", _clean(text), re.I)
    if not match:
        raise ProblemError(f"“{text.strip()}” is not a number.")
    value = _scaled(match[2], match[3] or usual, units, what)
    return -value if match[1] in ("-", "−") else value
