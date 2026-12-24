"""The short exact way of writing a problem, read and written without loss.

    5 kg on slope 30°, μ = 0.2 — rope over pulley — 3 kg hanging

Dashes separate the things in the row, commas separate what is said about one of them, and
semicolons what is said about the whole problem. ``?`` marks what is not known, and letters
(``m``, ``2m``, ``θ``) can stand for numbers. Ordinary homework sentences are turned into this
form by ``question.py``. Reading is forgiving; writing always gives one form.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from fractions import Fraction

from mechanicscanvas.domain.problem import (
    DEFAULT_G,
    FORCE_DIRECTIONS,
    HEADINGS,
    MAX_BLOCKS,
    PULLEY,
    ROD,
    ROPE,
    TOUCH,
    After,
    Block,
    Drag,
    Force,
    Given,
    Journey,
    Place,
    Problem,
    ProblemError,
    Slot,
    Tie,
    check,
    names,
)
from mechanicscanvas.domain.special import (
    Carried,
    Knot,
    Lift,
    Movable,
    Pull,
    Special,
    Stack,
    check_special,
)
from mechanicscanvas.domain.values import Letter
from mechanicscanvas.formatting import exact

type Case = Problem | Special

EXAMPLE = "5 kg on slope 30°, μ = 0.2 — rope over pulley — 3 kg hanging"

_DIGITS = r"(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?"
_NUMBER = rf"{_DIGITS}(?:\s*/\s*{_DIGITS})?"
_GREEK = "θαβφ"
_LETTER = rf"\d*(?:[{_GREEK}]|μ[sk]?|[A-Za-z])[₀-₉]*(?:/\d+)?"
_MASS_LETTER = r"\d*[mM][₀-₉]*(?:/\d+)?"
_VALUE = rf"(\?|{_NUMBER}|{_LETTER})"
_NAME = r"[A-Za-z][A-Za-z0-9₀-₉]{0,3}"
_FRICTION = rf"μ\s*([sk])?\s*(?:=|of|is)?\s*{_VALUE}"
_MASS = {"kg": 1.0, "g": 1e-3, "t": 1e3, "tonnes": 1e3, "tonne": 1e3}
_FORCE = {"N": 1.0, "kN": 1e3, "MN": 1e6, "mN": 1e-3, "n": 1.0, "kn": 1e3}
_LENGTH = {"m": 1.0, "cm": 1e-2, "mm": 1e-3, "km": 1e3}
_STIFF = {"N/m": 1.0, "N/cm": 1e2, "N/mm": 1e3, "kN/m": 1e3}
_SPEED = {"m/s": 1.0, "cm/s": 1e-2, "km/h": 1 / 3.6}
_TIME = {
    "s": 1.0,
    "sec": 1.0,
    "second": 1.0,
    "seconds": 1.0,
    "ms": 1e-3,
    "min": 60.0,
    "minutes": 60.0,
    "h": 3600.0,
}
_METRES = _LENGTH | {"metre": 1.0, "metres": 1.0, "meter": 1.0, "meters": 1.0}
_ACC = r"m\s*/\s*s(?:\^?2|²)"

_FLOOR_WORDS = (
    r"(?:floor|table|ground|surface|desk|road|track|ice|flat|level"
    r"|horizontal(?: surface| table| floor| plane| road)?)"
)
_SLOPE_WORDS = r"(?:slope|incline|inclined plane|ramp|plane|hill)"
_SMOOTH = r"(?:smooth|frictionless|no friction)"
_DEGREES = r"(?:°|deg(?:ree)?s?)?"
_ARTICLE = r"(?:a |an |the )?"

#: Sample values for letters. Only their order matters: they decide which case is drawn.
_SAMPLES = {
    "m": 2.0,
    "M": 5.0,
    "m₁": 2.0,
    "m₂": 3.0,
    "m₃": 4.0,
    "M₁": 2.0,
    "M₂": 3.0,
    "θ": 30.0,
    "α": 30.0,
    "β": 45.0,
    "φ": 40.0,
    "μ": 0.2,
    "μs": 0.3,
    "μk": 0.2,
    "k": 200.0,
    "g": DEFAULT_G,
    "v": 3.0,
    "u": 3.0,
    "a": 2.0,
}
_SUBSCRIPTS = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")


@dataclass(slots=True)
class _Reading:
    """What has been read so far that is not part of one block."""

    notes: list[str] = field(default_factory=list)
    settings: dict[str, object] = field(default_factory=dict)
    find: list[str] = field(default_factory=list)
    unknown: Slot | None = None
    given: Given | None = None
    journey: Journey | None = None
    ground: tuple[int, float] | None = None

    def ask(self, slot: Slot) -> None:
        if self.unknown is not None:
            raise ProblemError("Only one value can be “?” at a time. Give a number for the other.")
        self.unknown = slot


def clean(text: str) -> str:
    """Bring the many ways of typing a sign down to one."""
    for old, new in {
        "，": ",",
        "；": ";",
        "：": ":",
        "（": "(",
        "）": ")",
        "＝": "=",
        "µ": "μ",
        "º": "°",
        "˚": "°",
        "Θ": "θ",
        "ϑ": "θ",
        "−": "-",
        "×": "x",
        "\u00a0": " ",
        "\u202f": " ",
        "\u2009": " ",
        "\t": " ",
        "\n": " ",
        "’": "'",
        "“": '"',
        "”": '"',
    }.items():
        text = text.replace(old, new)
    text = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", text)  # 1,200 kg
    text = re.sub(r"(?<=\d),(?=\d)", ".", text)  # 0,2
    text = re.sub(
        r"\b(?:mu|(?:friction coefficient|coefficient of) (?P<kind>static |kinetic |dynamic |"
        r"sliding )?friction(?: coefficient)?|friction coefficient)\b(?=\s*(?:=|of|is|\d|\.))",
        lambda m: "μ" + {"static": "s"}.get((m["kind"] or "").strip(), "k" if m["kind"] else ""),
        text,
        flags=re.I,
    )
    text = re.sub(r"\b(?:mu|u)_?(?=[sk]\b)", "μ", text, flags=re.I)
    text = re.sub(r"μ_(?=[sk])", "μ", text)
    text = re.sub(r"\bmu\b", "μ", text, flags=re.I)
    text = re.sub(r"\btheta\b", "θ", text, flags=re.I)
    text = re.sub(r"\balpha\b", "α", text, flags=re.I)
    text = re.sub(r"\bbeta\b", "β", text, flags=re.I)
    # m_1, m1 and M2 as letters, but never the unit in "3 m 1".
    text = re.sub(
        r"(?<![\w.])([mM])_?(\d)(?!\w)", lambda m: m[1] + m[2].translate(_SUBSCRIPTS), text
    )
    return re.sub(r" +", " ", text).strip()


def _scaled(amount: float, unit: str, units: dict[str, float], what: str) -> float:
    factor = units.get(unit, units.get(unit.lower()))
    if factor is None:
        known = ", ".join(list(units)[:4])
        raise ProblemError(f"“{exact(amount)} {unit}” is not a {what}. Units: {known}.")
    # Divide where the unit is smaller, so 10 cm is exactly 0.1 m.
    if factor < 1 and abs(1 / factor - round(1 / factor)) < 1e-9:
        return amount / round(1 / factor)
    return amount * factor


def _number(text: str) -> float:
    if "/" in text:
        above, below = (float(part) for part in text.split("/"))
        if not below:
            raise ProblemError(f"“{text}” divides by zero.")
        # Ten figures: exact for any purpose here, and still readable when written back.
        return float(f"{above / below:.10g}")
    return float(text)


def _letter(text: str, what: str) -> Letter:
    match = re.fullmatch(r"(\d*)(.+?)(?:/(\d+))?", text)
    assert match
    name = match[2]
    factor = Fraction(int(match[1] or 1), int(match[3] or 1))
    usual = {"force": 20.0, "mass": 4.0, "angle": 35.0, "number": 0.2, "stiffness": 200.0}
    return Letter(name, _SAMPLES.get(name, usual.get(what, 2.0)), factor)


def _value(text: str, unit: str, units: dict[str, float], usual: str, what: str) -> float | None:
    """A number with its unit, a letter, or None for ``?``."""
    text = text.replace(" ", "")
    if text == "?":
        return None
    if re.fullmatch(_NUMBER, text, re.I):
        return _scaled(_number(text), unit or usual, units, what)
    if unit and unit not in units:
        raise ProblemError(f"“{text} {unit}” is not a {what}.")
    return _letter(text, what)


# ----- Reading: the whole text -------------------------------------------------------------


class WordsError(ProblemError):
    """The text is a question in words, which this app does not read."""


def in_words(text: str) -> bool:
    """Whether this looks like sentences rather than the short form."""
    prose = re.findall(
        r"\b(?:the|is|are|by|that|which|its|it|what|how|calculate|determine|find the|has|have|"
        r"rests|placed|pulled|pushed|connected|acts|an|and|to|a(?!\s*[=:])|stands|slides|hangs from|moves|"
        r"moving|over a|accelerat(?:es|ing)|with)\b",
        text,
        re.I,
    )
    # The end of a sentence, or a request at the start of one.
    sentences = re.search(
        r"[a-z°²\d][.?] +[A-Z]|\?\s*$|(?:^|[.] )(?:find|calculate|what|how)\b", text
    )
    return (
        len(prose) >= 2
        or bool(prose and sentences)
        or len(text.split()) > 5
        and not re.search(r"\d|[?=]|—|--", text)
    )


def parse(text: str) -> Case:
    """Read a problem of any kind, or raise ProblemError with what to change."""
    return parse_with_notes(text)[0]


def parse_problem(text: str) -> Problem:
    """Read a problem that must be blocks in a row."""
    case = parse(text)
    if not isinstance(case, Problem):
        raise ProblemError("That is not a row of blocks.")
    return case


def parse_with_notes(text: str) -> tuple[Case, tuple[str, ...]]:
    """Also return what had to be assumed or converted, for the reader to confirm."""
    try:
        return _parsed(text)
    except ProblemError as error:
        if in_words(text):
            raise WordsError(
                "Questions in words are not read. Start from the example that looks most like yours "
                "and change its numbers."
            ) from error
        raise


def _parsed(text: str) -> tuple[Case, tuple[str, ...]]:
    cleaned = clean(text)
    if not cleaned:
        raise ProblemError(f"Type a problem, such as: {EXAMPLE}")
    reading = _Reading()
    parts: list[list[str]] = []
    #: Friction after a semicolon: about the whole problem, not about the last block.
    loose: list[str] = []
    for piece in re.split(r"\s*(?:—|–|--+|→|->|\s-\s)\s*", cleaned):
        clauses = []
        loose = []
        for mark, clause in re.findall(r"([,;]|^)([^,;]*)", piece):
            clause = clause.strip().rstrip(".")
            if clause and not _setting(clause, reading):
                clauses.append(clause)
                # "; μs = 0.3, μk = 0.2" is one remark.
                follows = bool(loose) and clauses[-2:-1] == loose[-1:]
                if (mark == ";" or follows) and re.fullmatch(_FRICTION, clause):
                    loose.append(clause)
        parts.append(clauses)
    while parts and not parts[-1]:
        parts.pop()
    if not parts:
        raise ProblemError(f"Type a problem, such as: {EXAMPLE}")
    special = _special(parts, reading)
    case = special if special is not None else _row(_sorted_out(parts, loose, reading), reading)
    return case, tuple(reading.notes)


def _once(reading: _Reading, name: str, value: object, words: str) -> None:
    if reading.settings.get(name, value) != value:
        raise ProblemError(f"{words} is given twice, with different values.")
    reading.settings[name] = value


_FIND = {
    "a": "a",
    "acceleration": "a",
    "t": "T",
    "tension": "T",
    "n": "N",
    "f": "f",
    "friction": "f",
    "v": "v",
    "speed": "v",
    "s": "s",
    "d": "s",
    "distance": "s",
    "time": "t",
    "c": "C",
    "contact": "C",
    "r": "R",
    "x": "x",
    "period": "period",
    "back": "back",
    "height": "height",
    "range": "range",
    "between": "between",
    "w": "W",
    "work": "W",
    "stops": "stops",
    "length": "length",
}


def _setting(clause: str, reading: _Reading) -> bool:
    """``g = 10`` and ``after 3 s`` belong to the whole problem, wherever they are written."""
    match = re.fullmatch(rf"g\s*=\s*({_NUMBER})\s*(?:{_ACC}|N/kg|ms-2)?", clause)
    if match:
        _once(reading, "g", _number(match[1]), "g")
        return True
    match = re.fullmatch(rf"after\s+({_NUMBER})\s*([a-z]+)", clause, re.I)
    if match:
        unit = match[2].lower()
        if unit in _TIME:
            after = After(_scaled(_number(match[1]), unit, _TIME, "time"), "s")
        elif unit in _METRES:
            after = After(_scaled(_number(match[1]), unit, _METRES, "distance"), "m")
        else:
            raise ProblemError(f"“{clause}”: use seconds or metres, as in after 3 s or after 2 m.")
        _once(reading, "after", after, "The moment to look at")
        return True
    match = re.fullmatch(rf"(?:after|at|until)\s+v\s*=\s*({_NUMBER})\s*([a-z/]+)", clause, re.I)
    if match:
        speed = After(_scaled(_number(match[1]), match[2], _SPEED, "speed"), "m/s")
        _once(reading, "after", speed, "The moment to look at")
        return True
    match = re.fullmatch(r"(?:find|want)\s+(.+)", clause, re.I)
    if match:
        for word in re.split(r"[\s&]+|\band\b", match[1]):
            if not word:
                continue
            key = "t" if word == "t" else _FIND.get(word.lower())
            if word in ("μ", "μs", "μk", "m", "F", "P", "θ", "k", "M"):
                key = word
            if key is None:
                raise ProblemError(f"“{word}” is not something to find: a, T, N, f, v, s or t.")
            if key not in reading.find:
                reading.find.append(key)
        return True
    match = re.fullmatch(r"([aTNvs])\s*=\s*\?(?:\s*\S+)?", clause)
    if match:
        if match[1] not in reading.find:
            reading.find.append(match[1])
        return True
    return False


def _g(reading: _Reading) -> float:
    g = reading.settings.get("g", DEFAULT_G)
    assert isinstance(g, float)
    return g


# ----- Reading: blocks in a row -------------------------------------------------------------


def _is_link(clause: str) -> bool:
    try:
        return _link([clause], _Reading()) is not None
    except ProblemError:
        return re.match(r"spring\b", clause, re.I) is not None


def _begins_block(clause: str) -> bool:
    return (
        re.match(
            rf"(?:{_NAME}\s*[:=]\s*)?{_ARTICLE}(?:\?|{_NUMBER})\s*(?:kg|g|t|tonnes?)\b|"
            rf"(?:{_NAME}\s*[:=]\s*)?{_MASS_LETTER}\s+\S",
            clause,
        )
        is not None
    )


def _with_dashes(clauses: list[str]) -> list[list[str]]:
    """``5 kg on slope 30°, rope over pulley, 3 kg hanging``: commas where dashes belong."""
    if not any(_is_link(clause) for clause in clauses[1:]):
        return [clauses]
    found: list[list[str]] = []
    after_link = False
    for clause in clauses:
        link = _is_link(clause)
        begins = _begins_block(clause) or re.fullmatch(r"wall|ceiling", clause) is not None
        if not found or link or after_link and begins:
            found.append([])
            after_link = link
        found[-1].append(clause)
    return found


def _place_of(clauses: list[str]) -> tuple[Place, bool] | None:
    """Where the block of this part is, and whether friction may still be put on it."""
    for clause in clauses:
        # After the mass, if the clause starts with one: "5 kg on floor", "2m on slope θ".
        behind = re.sub(rf"^(?:.*?\b(?:kg|g|t|tonnes?)\b|{_MASS_LETTER}(?=\s))\s*", "", clause)
        for words in (clause, re.sub(rf"^{_THINGS}\s*", "", behind)):
            try:
                place = _place(words)
            except ProblemError:
                return None
            if place is not None:
                has = any(re.fullmatch(_FRICTION, other) for other in clauses)
                smooth = place[2] in ("smooth", "frictionless")
                return place[0], place[0] is not Place.HANGING and not has and not smooth
    return None


def _sorted_out(parts: list[list[str]], loose: list[str], reading: _Reading) -> list[list[str]]:
    """Put friction on the block that can have it, wherever in the row it was typed.

    Friction after a semicolon is meant for every block on a surface. Friction after something
    that hangs can only be meant for another block; if several could have it, the reader has to
    say which.
    """
    if len(parts) == 1:
        parts = _with_dashes(parts[0])
    blocks = [n for n, part in enumerate(parts) if part and _begins_block(part[0])]
    if len(blocks) < 2:
        return parts
    before = parts
    letters = dict(zip(blocks, names(), strict=False))
    parts = [list(part) for part in parts]
    if loose and blocks[-1] == len(parts) - 1:
        parts[-1] = [clause for clause in parts[-1] if clause not in loose]
        takers = [n for n in blocks if (place := _place_of(parts[n])) and place[1]]
        if not takers:
            return before
        _give(parts, loose, takers, letters, reading)
    for n in blocks:
        place = _place_of(parts[n])
        rubs = [clause for clause in parts[n] if re.fullmatch(_FRICTION, clause)]
        if not rubs or place is None or place[0] is not Place.HANGING:
            continue
        takers = [m for m in blocks if (other := _place_of(parts[m])) and other[1]]
        if len(takers) > 1:
            raise ProblemError(
                f"Block {letters[n]} hangs, so {rubs[0]} belongs to another one, but several lie on a "
                "surface. Write μ right after its own block: 5 kg on slope 30°, μ = 0.2"
            )
        if not takers:
            raise ProblemError(f"Block {letters[n]} hangs in the air, so it has no friction.")
        parts[n] = [clause for clause in parts[n] if clause not in rubs]
        _give(parts, rubs, takers, letters, reading)
    return parts


def _give(
    parts: list[list[str]],
    rubs: list[str],
    takers: list[int],
    letters: dict[int, str],
    reading: _Reading,
) -> None:
    for n in takers:
        parts[n] += rubs
    who = " and ".join(letters.get(n, "the block") for n in takers)
    why = "the only block it can belong to" if len(takers) == 1 else "the blocks on a surface"
    shown = " and ".join(re.sub(r"^(μ[sk]?)\s*(?:=|of|is)?\s*", r"\1 = ", rub) for rub in rubs)
    reading.notes.append(f"The friction, {shown}, was put on {who}, {why}.")


def _row(parts: list[list[str]], reading: _Reading) -> Problem:
    blocks: list[tuple[str | None, Block]] = []
    joints: list[str] = []
    start: Tie | None = None
    end: Tie | None = None
    wall = False
    #: What was read since the last block or wall.
    link: str | Tie | None = None
    for number, clauses in enumerate(parts):
        if not clauses:
            raise ProblemError("There is nothing between two of the dashes.")
        head = clauses[0]
        joint = _link(clauses, reading)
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
        if re.fullmatch(rf"{_ARTICLE}(?:wall|ceiling|support|hook)", head, re.I):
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
        name, block = _block(clauses, len(blocks), reading)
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
            joints.append(link)
        blocks.append((name, block))
        link = None
    if isinstance(link, Tie):
        end = link
    elif link is not None:
        raise ProblemError("The last rope leads nowhere: add a block or a wall after it.")
    after = reading.settings.get("after")
    assert after is None or isinstance(after, After)
    problem = Problem(
        _named(blocks),
        tuple(joints),
        start,
        end,
        _g(reading),
        after,
        reading.unknown,
        reading.given,
        reading.journey,
        reading.ground,
        tuple(reading.find),
    )
    return check(problem)


def _named(blocks: list[tuple[str | None, Block]]) -> tuple[Block, ...]:
    """Blocks without a name take the letter of their place in the row, if it is free."""
    if len(blocks) > MAX_BLOCKS:
        raise ProblemError(f"That is {len(blocks)} blocks; {MAX_BLOCKS} is the most.")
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


def _tie(link: str | Tie) -> Tie:
    if isinstance(link, Tie):
        return link
    if link == PULLEY:
        raise ProblemError("A rope tied to a wall needs no pulley here. Write: — rope —")
    if link == TOUCH:
        raise ProblemError("A block cannot be tied to a wall by touching it. Write: — rope —")
    return Tie()


_ROPES = r"(?:rope|string|cord|cable|thread|chain)"


def _link(clauses: list[str], reading: _Reading) -> str | Tie | None:
    """What joins two things: a rope, pulley, rod, contact or spring. None if it is neither."""
    head = clauses[0]
    if re.fullmatch(
        rf"{_ARTICLE}(?:light |massless )?(?:{_ROPES}s?\s*)?"
        rf"(?:(?:goes |passing |passes )?over\s+)?{_ARTICLE}"
        r"(?:smooth |frictionless |light |fixed )?pulley",
        head,
        re.I,
    ):
        _only(clauses, "a pulley")
        return PULLEY
    if re.fullmatch(rf"{_ARTICLE}(?:light )?{_ROPES}", head, re.I):
        _only(clauses, "a rope")
        return ROPE
    if re.fullmatch(
        rf"{_ARTICLE}(?:light )?(?:rigid )?(?:rod|tow-?bar|bar|coupling|tow bar)", head, re.I
    ):
        _only(clauses, "a rod")
        return ROD
    if re.fullmatch(
        r"(?:touching|touches|in contact(?: with)?|contact|pushes|against)", head, re.I
    ):
        _only(clauses, "a contact")
        return TOUCH
    match = re.fullmatch(
        rf"{_ARTICLE}spring(?:\s*[,:]?\s*(?:k\s*=?\s*)?{_VALUE}\s*([a-zA-Z/]+)?)?", head, re.I
    )
    if not match:
        return None
    stiffness: float | None = None
    said = False
    if match[1]:
        stiffness, said = _value(match[1], match[2] or "", _STIFF, "N/m", "stiffness"), True
    stretch: float | None = None
    natural: float | None = None
    for clause in clauses[1:]:
        found = re.fullmatch(rf"k\s*=\s*{_VALUE}\s*([a-zA-Z/]+)?", clause)
        if found:
            stiffness, said = _value(found[1], found[2] or "", _STIFF, "N/m", "stiffness"), True
            continue
        found = re.fullmatch(rf"natural length\s*=?\s*({_NUMBER})\s*([a-z]+)", clause, re.I)
        if found:
            natural = _scaled(_number(found[1]), found[2], _LENGTH, "length")
            continue
        found = re.fullmatch(
            rf"(stretched|extended|extension|stretch|compressed|squashed|compression)"
            rf"\s*(?:by|=)?\s*({_NUMBER})\s*([a-z]+)",
            clause,
            re.I,
        )
        if not found:
            raise ProblemError(
                f"“{clause}” does not fit a spring. Write: spring k = 200 N/m, stretched 10 cm"
            )
        stretch = _scaled(_number(found[2]), found[3], _LENGTH, "length")
        if found[1].lower() in ("compressed", "squashed", "compression"):
            stretch = -stretch
    if not said:
        raise ProblemError("Give the spring its stiffness: spring k = 200 N/m")
    if stiffness is None:
        reading.ask(Slot("stiffness"))
        stiffness = 100.0
    return Tie(stiffness, stretch, natural)


def _only(clauses: list[str], what: str) -> None:
    if len(clauses) > 1:
        raise ProblemError(f"“{clauses[1]}” does not fit {what}. Put it with a block instead.")


_THINGS = r"(?:block|box|mass|crate|body|object|weight|car|trailer|particle|sledge|sled)"


def _block(clauses: list[str], index: int, reading: _Reading) -> tuple[str | None, Block]:
    match = re.fullmatch(
        rf"(?:({_NAME})\s*[:=]\s*)?{_ARTICLE}(?:{_THINGS} of (?:mass )?)?"
        rf"(?:(\?|{_NUMBER})\s*(kg|g|t|tonnes?)\b|({_MASS_LETTER})(?:\s*kg)?(?=\s|$))\s*"
        rf"{_THINGS}?\s*(.*)",
        clauses[0],
    )
    if not match:
        raise ProblemError(_not_a_part(clauses[0]))
    name = match[1]
    label = name or "the block"
    if match[4]:
        mass: float | None = _letter(match[4], "mass")
    else:
        mass = _value(match[2], match[3], _MASS, "kg", "mass")
    if mass is None:
        reading.ask(Slot("mass", index))
        mass = 1.0
    block = Block("", mass, Place.FLOOR)
    seen: dict[str, object] = {}
    rest = match[5].strip()
    for clause in ([rest] if rest else []) + clauses[1:]:
        block = _describe(clause, block, index, label, seen, reading)
    if "place" not in seen:
        raise ProblemError(f"Say where {label} is: on floor, on slope 30°, or hanging.")
    return name, _finish(block, index, label, seen, reading)


def _not_a_part(text: str) -> str:
    """Say what kind of thing was not understood, without quoting a whole paragraph back."""
    short = text if len(text) <= 60 else f"{text[:57].rstrip()}…"
    if re.search(r"\b(?:lbs?|pounds?|ft|feet|inch(?:es)?)\b", text, re.I):
        return f"“{short}”: use kilograms, metres and newtons."
    return (
        f"“{short}” is not a block, a rope, a pulley, a spring or a wall. "
        "A block starts with its mass: 5 kg on floor"
    )


def _describe(
    clause: str,
    block: Block,
    index: int,
    label: str,
    seen: dict[str, object],
    reading: _Reading,
) -> Block:
    """Read one thing said about a block."""

    def note(key: str, value: object, words: str) -> None:
        if key in seen and seen[key] != value:
            raise ProblemError(f"{words} of {label} is given twice, with different values.")
        seen[key] = value

    place = _place(clause)
    if place is not None:
        if "place" in seen:
            raise ProblemError(f"“{clause}”: it was already said where {label} is.")
        seen["place"], seen["texture"] = place[0], place[2]
        angle = place[1]
        if place[0] is Place.SLOPE and angle is None:
            reading.ask(Slot("angle", index))
            angle = 20.0
        return replace(block, place=place[0], angle=angle or 0.0)
    found = re.fullmatch(_FRICTION, clause)
    if found:
        value = _value(found[2], "", {"": 1.0}, "", "number")
        if value is None:
            reading.ask(Slot("friction", index))
            value = 0.1
        for kind in found[1] or "sk":
            note(kind, value, "The friction")
        return block
    if re.fullmatch(_SMOOTH, clause, re.I):
        note("s", 0.0, "The friction")
        note("k", 0.0, "The friction")
        return block
    found = re.fullmatch(
        rf"(R|B|f|resistance|resistive force|air resistance|drag|braking(?: force)?|brakes?|"
        rf"friction(?: force)?)\s*(?:=|of|is)?\s*{_VALUE}\s*([a-zA-Z]+)?",
        clause,
    ) or re.fullmatch(
        rf"(resistance|air resistance|braking(?: force)?|friction(?: force)?)\s*(?:=|of|is)?\s*"
        rf"{_VALUE}\s*([a-zA-Z]+)?",
        clause,
        re.I,
    )
    if found:
        if re.fullmatch(r"friction", found[1], re.I) and not found[3] and found[2] != "?":
            raise ProblemError(
                f"“{clause}”: is that a coefficient (μ = {found[2]}) or a force "
                f"(friction = {found[2]} N)?"
            )
        kind = {"b": "braking", "f": "friction"}.get(found[1][0].lower(), "resistance")
        size = _value(found[2], found[3] or "", _FORCE, "N", "force")
        if size is None:
            reading.ask(Slot("drag", index, len(block.drags)))
            size = 1.0
        return replace(block, drags=(*block.drags, Drag(size, kind)))
    if _about_motion(clause, block, index, label, seen, reading):
        return replace(block, speed=_as_float(seen.get("speed")), heading=str(seen.get("way", "")))
    force = _force(clause, block, index, label, reading)
    if force is None:
        raise ProblemError(_not_clear(clause, label))
    return replace(block, forces=(*block.forces, force))


def _as_float(value: object) -> float:
    return value if isinstance(value, float) else 0.0


def _not_clear(clause: str, label: str) -> str:
    short = clause if len(clause) <= 60 else f"{clause[:57].rstrip()}…"
    number = re.search(_DIGITS, clause)
    if re.search(r"friction|coeff|rough", clause, re.I) and number:
        return f"“{short}” is not clear. For friction write: μ = {number[0]}"
    if re.search(r"force|push|pull|newton", clause, re.I) and number:
        return f"“{short}” is not clear. For a force write: F = {number[0]} N right"
    if re.search(r"speed|velocity|moving", clause, re.I) and number:
        return f"“{short}” is not clear. For a speed write: v = {number[0]} m/s right"
    if re.search(r"accelerat", clause, re.I) and number:
        return f"“{short}” is not clear. For an acceleration write: a = {number[0]} m/s² right"
    return (
        f"“{short}” is not clear. {label[0].upper()}{label[1:]} can have: μ = 0.2, "
        "F = 20 N right at 30°, v = 3 m/s right, a = 2 m/s² right."
    )


def _about_motion(
    clause: str,
    block: Block,
    index: int,
    label: str,
    seen: dict[str, object],
    reading: _Reading,
) -> bool:
    """Speeds, given accelerations, the point of slipping, journeys and the ground."""

    def give(kind: str, way: str, value: float = 0.0) -> None:
        if reading.given is not None:
            raise ProblemError("The motion is described twice. Keep one of the descriptions.")
        reading.given = Given(kind, index, way, value)

    way = r"(?:\s+(?:to the )?(.+?))?"
    found = re.fullmatch(
        rf"(?:(?:moving |sliding |goes )?(?:at |with )?{_ARTICLE})?(?:constant|steady|uniform) "
        rf"(?:speed|velocity){way}",
        clause,
        re.I,
    )
    if found:
        give("steady", _way(found[1] or "", clause))
        return True
    found = re.fullmatch(
        r"(?:just )?(?:about to|on the point of|on the verge of|just) "
        rf"(?:slip|slid|mov)(?:e|es|ping|ing|s)?{way}",
        clause,
        re.I,
    )
    if found:
        give("slipping", _way(found[1] or "", clause))
        return True
    if re.fullmatch(
        r"(?:stays |remains |held |is )?at rest|stays still|in equilibrium", clause, re.I
    ):
        give("rest", "")
        return True
    found = re.fullmatch(
        rf"(?:swings with )?period\s*(?:=|of)?\s*({_NUMBER})\s*([a-z]+)", clause, re.I
    )
    if found:
        give("period", "", _scaled(_number(found[1]), found[2], _TIME, "time"))
        return True
    found = re.fullmatch(
        rf"(?:a|acceleration|accelerates(?: at)?)\s*=?\s*({_NUMBER}|g(?:\s*/\s*\d+)?|\d*a)\s*"
        rf"(?:{_ACC}|ms-2)?{way}",
        clause,
        re.I,
    )
    if found:
        text = found[1].replace(" ", "")
        if text.startswith("g"):
            value = _g(reading) / float(text[2:] or 1)
        elif text.endswith("a"):
            value = _letter(text, "acceleration")
        else:
            value = _number(text)
        if value:
            give("acceleration", _way(found[2] or "", clause), value)
        else:
            give("steady", _way(found[2] or "", clause))
        return True
    found = re.fullmatch(
        rf"(?:v|u|speed|initial speed|moving|sliding)\s*=?\s*(?:at\s+)?({_NUMBER}|[vu][₀₁]?)\s*"
        rf"((?!right|left|up|down)[a-z/]+)?{way}",
        clause,
        re.I,
    ) or re.fullmatch(rf"moving\s+(?P<way>.+?)\s+at\s+({_NUMBER})\s*([a-z/]+)", clause, re.I)
    if found:
        groups = found.groups()
        if "way" in found.groupdict():
            groups = (groups[1], groups[2], groups[0])
        speed = _value(groups[0], groups[1] or "", _SPEED, "m/s", "speed")
        heading = _way(groups[2] or "", clause)
        if seen.get("speed", speed) != speed or seen.get("way", heading) != heading:
            raise ProblemError(f"The speed of {label} is given twice, with different values.")
        if speed:
            seen["speed"], seen["way"] = speed, heading
        return True
    found = re.fullmatch(r"goes\s*(right|left|up|down)?\s*(?:with|:)?\s*((?:[uvst]\s*=.*))", clause)
    if found:
        reading.journey = _journey(found[2], index, found[1] or "")
        return True
    found = re.fullmatch(
        rf"({_NUMBER})\s*([a-z]+)\s+above\s+{_ARTICLE}(?:ground|floor)", clause, re.I
    )
    if found:
        height = _scaled(_number(found[1]), found[2], _METRES, "length")
        if reading.ground is not None:
            raise ProblemError("The ground is given twice.")
        reading.ground = (index, height)
        return True
    return False


def _journey(text: str, index: int, heading: str) -> Journey:
    values: dict[str, float] = {}
    units = {"u": _SPEED, "v": _SPEED, "s": _METRES, "t": _TIME}
    what = {"u": "speed", "v": "speed", "s": "distance", "t": "time"}
    left = text
    for found in re.finditer(rf"([uvst])\s*=\s*({_NUMBER})\s*([a-z/]+)", text):
        letter = found[1]
        if letter in values:
            raise ProblemError(f"{letter} is given twice in “{text}”.")
        values[letter] = _scaled(_number(found[2]), found[3], units[letter], what[letter])
        left = left.replace(found[0], "", 1)
    if left.strip() or len(values) < 3:
        raise ProblemError(
            f"“{text}”: give three of u, v, s and t, such as goes right with u = 0 m/s "
            "v = 20 m/s t = 8 s"
        )
    return Journey(
        index, heading, values.get("u"), values.get("v"), values.get("s"), values.get("t")
    )


def _finish(
    block: Block, index: int, label: str, seen: dict[str, object], reading: _Reading
) -> Block:
    static, kinetic = seen.get("s"), seen.get("k")
    texture = str(seen["texture"])
    if texture in ("smooth", "frictionless"):
        if static or kinetic:
            raise ProblemError(
                f"{label[0].upper()}{label[1:]} is on a smooth surface, so it has no μ."
            )
    elif texture == "rough" and static is None and kinetic is None and not block.drags:
        raise ProblemError(f"Give {label} its friction, such as μ = 0.2.")
    static = kinetic if static is None else static
    kinetic = static if kinetic is None else kinetic
    block = replace(block, static=_as_float(static), kinetic=_as_float(kinetic))
    if block.place is Place.HANGING and (static or kinetic):
        raise ProblemError(
            f"{label[0].upper()}{label[1:]} hangs in the air, so it has no friction."
        )
    # Fill in the obvious direction where none was given, or ask when none is obvious.
    usual = {Place.FLOOR: "right", Place.SLOPE: "up", Place.HANGING: "", Place.WALL: "into"}
    forces = []
    for force in block.forces:
        direction = force.direction or usual[block.place]
        if not direction:
            raise ProblemError(f"Say whether the force on {label} points up or down.")
        if direction == "horizontal" and block.place is Place.FLOOR:
            direction = "right"
        if direction in ("horizontal", "right", "left") and block.place is Place.WALL:
            direction = "into"
        if direction not in FORCE_DIRECTIONS[block.place]:
            allowed = ", ".join(FORCE_DIRECTIONS[block.place])
            raise ProblemError(f"A force on {label} can point: {allowed}.")
        if not force.direction:
            reading.notes.append(
                f"No direction was given for the force on {label}, so it points "
                + {"right": "to the right.", "up": "up the slope.", "into": "into the wall."}[
                    direction
                ]
            )
        forces.append(replace(force, direction=direction))
    heading = block.heading
    way = {Place.FLOOR: "right", Place.SLOPE: "up", Place.HANGING: "", Place.WALL: "down"}
    if block.speed:
        heading = heading or way[block.place]
        if heading not in HEADINGS[block.place]:
            raise ProblemError(
                f"Say which way {label} moves: {' or '.join(HEADINGS[block.place])}."
            )
    given = reading.given
    if (
        given is not None
        and given.block == index
        and given.kind not in ("rest", "period")
        and not given.heading
    ):
        reading.given = replace(given, heading=_likely_heading(block, way[block.place]))
        if not reading.given.heading:
            raise ProblemError(
                f"Say which way {label} moves: {' or '.join(HEADINGS[block.place])}."
            )
    journey = reading.journey
    if journey is not None and journey.block == index and not journey.heading:
        reading.journey = replace(journey, heading=_likely_heading(block, way[block.place]))
    return replace(block, forces=tuple(forces), heading=heading if block.speed else "")


def _likely_heading(block: Block, usual: str) -> str:
    """Without a word about it, a block moves the way it is pulled; on a slope, else down."""
    if block.speed:
        return block.heading or usual
    for force in block.forces:
        if force.direction in HEADINGS[block.place]:
            return force.direction
    return "down" if block.place is Place.SLOPE else usual


def _place(clause: str) -> tuple[Place, float | None, str] | None:
    if re.fullmatch(
        r"(?:is )?(?:hanging|hangs|hung|suspended|in the air)(?: freely| down| vertically)?",
        clause,
        re.I,
    ):
        return Place.HANGING, 0.0, ""
    texture = r"(rough |smooth |frictionless )?"
    before = r"(?:rests |sits |lies |is )?(?:on|at|up|down|along|against) "
    if match := re.fullmatch(
        rf"(?:pressed |held )?{before}{_ARTICLE}{texture}(?:vertical )?wall", clause, re.I
    ):
        return Place.WALL, 0.0, (match[1] or "").strip().lower()
    if match := re.fullmatch(rf"{before}{_ARTICLE}{texture}{_FLOOR_WORDS}", clause, re.I):
        return Place.FLOOR, 0.0, (match[1] or "").strip().lower()
    match = re.fullmatch(
        rf"(?:{before})?{_ARTICLE}{texture}{_SLOPE_WORDS}\s*(?:of|at|with|=)?\s*"
        rf"(tan|sin|cos)?\s*(?:θ\s*=\s*)?\(?\s*{_VALUE}\)?\s*{_DEGREES}",
        clause,
        re.I,
    )
    if match:
        return Place.SLOPE, _angle(match[3], match[2]), (match[1] or "").strip().lower()
    match = re.fullmatch(
        rf"(?:{before})?{_ARTICLE}{texture}({_NUMBER})\s*{_DEGREES}\s*{texture}{_SLOPE_WORDS}",
        clause,
        re.I,
    )
    if match:
        return Place.SLOPE, _number(match[2]), (match[1] or match[3] or "").strip().lower()
    if re.search(rf"\b{_SLOPE_WORDS}\b", clause, re.I) and re.match(r"(?:on|at)\b", clause, re.I):
        raise ProblemError("Give the slope its angle: on slope 30°")
    return None


def _angle(text: str, function: str | None) -> float | None:
    """An angle in degrees, or from its tangent or sine (``tan 3/4``)."""
    if text == "?":
        return None
    if not re.fullmatch(_NUMBER, text, re.I):
        return _letter(text, "angle")
    value = _number(text)
    if not function:
        return value
    if function.lower() != "tan" and value > 1:
        raise ProblemError(f"{function} cannot be more than 1.")
    inverse = {"tan": math.atan, "sin": math.asin, "cos": math.acos}[function.lower()]
    return float(f"{math.degrees(inverse(value)):.10g}")


_WAYS = {
    "right": "right",
    "to the right": "right",
    "rightwards": "right",
    "left": "left",
    "to the left": "left",
    "leftwards": "left",
    "up": "up",
    "upwards": "up",
    "upward": "up",
    "down": "down",
    "downwards": "down",
    "downward": "down",
    "horizontal": "horizontal",
    "horizontally": "horizontal",
    "into": "into",
    "into the wall": "into",
    "towards the wall": "into",
    "": "",
}


def _way(text: str, clause: str) -> str:
    """A direction word; “up the slope” is the same as “up”. Empty when none was given."""
    word = text.strip().lower()
    word = re.sub(rf"\s*(?:along )?(?:the )?{_SLOPE_WORDS}$", "", word).strip()
    word = re.sub(r"\s*the wall$", "", word).strip() if word.startswith(("up", "down")) else word
    word = re.sub(r"^(?:to the|along the)\s+(?=up|down)", "", word)
    if word not in _WAYS:
        raise ProblemError(
            f"“{clause}”: “{text.strip()}” is not a direction. "
            "Use right, left, up, down or horizontal."
        )
    return _WAYS[word]


def _force(clause: str, block: Block, index: int, label: str, reading: _Reading) -> Force | None:
    match = re.fullmatch(
        rf"((?:[FPXQ]\d*|[Ff]orce|[Pp]ull(?:ed)?|[Pp]ush(?:ed)?|[Tt]hrust|[Tt]ension)"
        rf"(?:\s*=|\s+of|\s+by|\s+with)?)\s*{_VALUE}\s*(N|kN|MN|mN|n|newtons?)?\b\s*(.*)",
        clause,
    ) or re.fullmatch(rf"()({_NUMBER})\s*(N|kN|MN)\b\s*(.*)", clause)
    if not match:
        return None
    pushing = match[1].lower().startswith("push")
    unit = "N" if (match[3] or "").startswith("newton") else match[3] or ""
    size = _value(match[2], unit, _FORCE, "N", "force")
    if size is None:
        reading.ask(Slot("force", index, len(block.forces)))
        size = 1.0
    rest = match[4].strip()
    through = re.search(
        rf"\s*\b(?:by|through) (?:a )?spring (?:k = )?({_NUMBER})\s*(N/m|N/cm|kN/m)$", rest
    )
    stiffness = 0.0
    if through:
        stiffness = _scaled(_number(through[1]), through[2], _STIFF, "stiffness")
        rest = rest[: through.start()]
    if not match[3] and re.match(r"(?:lbs?|lbf|kgf?|dyn|g)\b", rest, re.I):
        raise ProblemError(
            f"“{match[2]} {rest}” is not a force this app reads. Use newtons: F = 5 N"
        )
    angle: float | None = 0.0
    reference = side = ""
    tilt = re.search(
        rf"(?:\bat\s+)?(?:an\s+)?(?:angle\s+)?(?:of\s+)?(?<!\S)(\?|{_NUMBER}|[{_GREEK}])\s*"
        r"(?:°|deg(?:ree)?s?)?\s*"
        r"(above|below|upwards|downwards)?\s*"
        r"((?:to|from|with)?\s*(?:the\s+)?(?:horizontal|vertical|surface|slope|floor|table|"
        r"incline|plane|ramp))?(?=\s|$)",
        rest,
        re.I,
    )
    if tilt:
        angle = _angle(tilt[1], None)
        side = (tilt[2] or "").lower()
        reference = (tilt[3] or "").lower()
        rest = (rest[: tilt.start()] + " " + rest[tilt.end() :]).strip()
    way = _way(rest, clause)
    if angle is None:
        reading.ask(Slot("tilt", index, len(block.forces)))
        angle = 20.0
    if tilt:
        angle = _from_surface(angle, side, reference, way, pushing, block, label, reading)
    letter = re.match(r"[PXQ]\d*", match[1])
    return Force(size, way, angle, letter[0] if letter else "", stiffness)


def _from_surface(
    angle: float,
    side: str,
    reference: str,
    way: str,
    pushing: bool,
    block: Block,
    label: str,
    reading: _Reading,
) -> float:
    """Turn the angle as it was written into one measured from the surface."""
    below = side in ("below", "downwards") or (not side and pushing)
    if isinstance(angle, Letter):
        if below:
            raise ProblemError("Write a downward push with a number, not a letter, for its angle.")
        return angle
    if "vertical" in reference:
        angle = 90.0 - angle
    value = -angle if below else angle
    if block.place is not Place.SLOPE:
        return value
    if "horizontal" in reference or "vertical" in reference:
        # From the horizontal to the slope: pointing uphill the slope already rises.
        slope = float(block.angle)
        turned = value + slope if way == "down" else value - slope
        side_word = "above" if turned >= 0 else "into"
        reading.notes.append(
            f"{exact(abs(value))}° to the horizontal is {exact(round(abs(turned), 10))}° "
            f"{side_word} the slope for the force on {label}."
        )
        return round(turned, 10)
    if not reference and side not in ("above", "below"):
        reading.notes.append(f"The angle of the force on {label} is taken from the slope.")
    return value


# ----- Reading: special situations ----------------------------------------------------------


def _special(parts: list[list[str]], reading: _Reading) -> Special | None:
    head = " ".join(parts[0][:1])
    special: Special | None = None
    if re.search(r"\bin(?: a| an| the)? (?:lift|elevator)\b", head, re.I):
        special = _lift(parts, reading)
    elif re.search(r"\bon(?: a| an| the)? movable pulley\b", head, re.I):
        special = _movable(parts, reading)
    elif re.search(r"\bon top of\b", head, re.I):
        special = _stack(parts, reading)
    elif re.search(
        r"\bon (?:the )?front of\b|\bon(?: a| an| the)? (?:lorry|truck|cart)\b", head, re.I
    ):
        special = _carried(parts, reading)
    elif re.search(r"\bheld\b|^point\b|\bpushed$", head, re.I) and not re.search(
        r"\bwall\b", head, re.I
    ):
        special = _knot(parts, reading)
    if special is None:
        return None
    if reading.unknown is not None or reading.given is not None:
        raise ProblemError("Leave out what is not known in this kind of problem.")
    return check_special(special)


def _one_part(parts: list[list[str]], what: str) -> list[str]:
    if len(parts) > 1:
        raise ProblemError(f"{what} stands on its own, without ropes to other blocks.")
    return parts[0][1:]


def _head_mass(text: str, what: str) -> float | None:
    """The mass at the start of a special problem; None when it is ``?`` or not given."""
    match = re.match(rf"(?:{_NAME}\s*[:=]\s*)?(\?|{_NUMBER})\s*(kg|g|t)\b", text)
    if not match:
        if re.match(r"(?:box|block|point|knot|m|person)\b", text):
            return None
        raise ProblemError(f"Start with {what}, such as 5 kg.")
    return _value(match[1], match[2], _MASS, "kg", "mass")


def _unclear(clause: str, example: str) -> ProblemError:
    return ProblemError(f"“{clause[:60]}” does not fit here. Write, for example: {example}")


def _take_acceleration(clause: str) -> tuple[bool, float | None]:
    """Whether the clause is about acceleration, and its value (up is positive)."""
    if re.fullmatch(
        r"(?:at )?(?:constant|steady) (?:speed|velocity)(?: up| down)?|at rest", clause, re.I
    ):
        return True, 0.0
    match = re.fullmatch(
        rf"a\s*=\s*(\?|-?\s*{_NUMBER})\s*(?:{_ACC})?\s*(up|down|upwards|downwards|forwards?)?",
        clause,
        re.I,
    )
    if not match:
        return False, None
    if match[1] == "?":
        return True, None
    value = float(_number(match[1].replace(" ", "").lstrip("-")))
    down = match[1].startswith("-") or (match[2] or "").lower().startswith("down")
    return True, -value if down else value


def _take_force(clause: str, letters: str) -> tuple[str, float | None, str] | None:
    """``N = 800 N`` as its letter, size (None for ``?``) and whatever follows."""
    match = re.fullmatch(
        rf"([{letters}]\d*)\s*=\s*(\?|{_NUMBER})\s*(N|kN|MN|mN)?\b\s*(.*)|"
        rf"([{letters}]\d*)\s*=\s*(\?)\s*(N)?\s*(.*)",
        clause,
    )
    if not match:
        return None
    letter, size, unit, rest = match.groups()[:4] if match[1] else match.groups()[4:]
    return letter, _value(size, unit or "", _FORCE, "N", "force"), rest.strip()


def _lift(parts: list[list[str]], reading: _Reading) -> Lift:
    example = "70 kg in lift, a = 1.5 m/s² up"
    case = Lift(
        _head_mass(parts[0][0], "the mass in the lift"), g=_g(reading), find=tuple(reading.find)
    )
    for clause in _one_part(parts, "A lift"):
        about, value = _take_acceleration(clause)
        if about:
            case = replace(case, acceleration=value)
            continue
        found = re.fullmatch(rf"lift\s*(?:of|=)?\s*({_NUMBER})\s*(kg|t)", clause, re.I)
        if found:
            case = replace(case, lift_mass=_scaled(_number(found[1]), found[2], _MASS, "mass"))
            continue
        force = _take_force(clause, "NT")
        if force is None:
            raise _unclear(clause, example)
        case = (
            replace(case, normal=force[1]) if force[0] == "N" else replace(case, tension=force[1])
        )
    return case


def _friction_clause(clause: str) -> tuple[str, float | None, str] | None:
    match = re.fullmatch(
        rf"μ\s*([sk])?\s*=\s*(\?|{_NUMBER})\s*(between(?: them| the blocks)?|with (?:the )?floor|"
        r"below|on (?:the )?floor)?",
        clause,
    )
    if not match:
        return None
    where = "floor" if match[3] and not match[3].startswith("between") else "between"
    return match[1] or "", _value(match[2], "", {"": 1.0}, "", "number"), where


def _carried(parts: list[list[str]], reading: _Reading) -> Carried:
    head = parts[0][0]
    place = "front" if re.search(r"\bfront of\b", head, re.I) else "bed"
    static: float | None = None
    kinetic: float | None = None
    acceleration: float | None = None
    speed: float | None = None
    for clause in _one_part(parts, "A box on a lorry"):
        about, value = _take_acceleration(clause)
        friction = _friction_clause(clause)
        brakes = re.fullmatch(rf"(?:brakes from |v\s*=\s*)({_NUMBER})\s*([a-z/]+)", clause, re.I)
        if about:
            acceleration = None if value is None else abs(value)
        elif brakes:
            speed = _scaled(_number(brakes[1]), brakes[2], _SPEED, "speed")
        elif friction is not None:
            static = friction[1] if friction[0] != "k" else static
            kinetic = friction[1] if friction[0] != "s" else kinetic
        else:
            raise _unclear(clause, "5 kg on lorry, μ = 0.35, a = 2 m/s²")
    static = kinetic if static is None else static
    return Carried(
        _head_mass(head, "the mass of the box"),
        place,
        static,
        kinetic,
        acceleration,
        speed,
        _g(reading),
        tuple(reading.find),
    )


def _stack(parts: list[list[str]], reading: _Reading) -> Stack:
    example = "2 kg on top of 6 kg, μ = 0.4 between, F = 20 N on bottom"
    match = re.fullmatch(
        rf"({_NUMBER})\s*(kg|g|t)\s*(?:block )?on top of\s*({_NUMBER})\s*(kg|g|t)"
        r"(?: (?:block|slab))?(?: on (?:a |the )?(?:smooth )?(?:floor|table))?",
        parts[0][0],
        re.I,
    )
    if not match:
        raise _unclear(parts[0][0], example)
    values: dict[tuple[str, str], float | None] = {}
    case = Stack(
        _scaled(_number(match[1]), match[2], _MASS, "mass"),
        _scaled(_number(match[3]), match[4], _MASS, "mass"),
        None,
        None,
        g=_g(reading),
        find=tuple(reading.find),
    )
    for clause in _one_part(parts, "A stack"):
        friction = _friction_clause(clause)
        if friction is not None:
            for kind in friction[0] or "sk":
                values[friction[2], kind] = friction[1]
            continue
        if re.fullmatch(r"(?:top )?tied(?: to (?:a |the )?wall)?", clause, re.I):
            case = replace(case, tied=True)
            continue
        if re.fullmatch(r"(?:at )?(?:constant|steady) (?:speed|velocity)", clause, re.I):
            case = replace(case, steady=True)
            continue
        force = _take_force(clause, "FP")
        where = re.fullmatch(r"(?:right )?on (?:the )?(top|bottom)", force[2]) if force else None
        if force is None or where is None:
            raise _unclear(clause, example)
        case = replace(case, force=force[1], on=where[1])
    between = values.get(("between", "s"), values.get(("between", "k")))
    floor = values.get(("floor", "s"), values.get(("floor", "k"))) or 0.0
    return replace(
        case,
        static=between,
        kinetic=values.get(("between", "k"), between),
        floor_static=floor,
        floor_kinetic=values.get(("floor", "k"), floor) or 0.0,
    )


def _knot(parts: list[list[str]], reading: _Reading) -> Knot:
    example = "15 kg held, rope 37° left, rope 53° right"
    head = parts[0][0]
    mass = _head_mass(head, "the mass")
    asked_mass = head.lstrip().startswith("?")
    pulls: list[Pull] = []
    clauses = _one_part(parts, "Something held at a point")
    tail = re.search(r"\bheld(?: by)?\s+(.+)$", head, re.I)
    if tail:
        clauses = [tail[1], *clauses]
    for clause in clauses:
        found = re.fullmatch(
            rf"(?:([A-Z]\w{{0,3}})\s*[:=]\s*)?{_ROPES}\s*(level|straight up|\?|{_NUMBER})\s*{_DEGREES}\s*"
            rf"(below )?(left|right)?(?:\s*=\s*({_NUMBER})\s*(N|kN))?",
            clause,
            re.I,
        )
        if found:
            pulls.append(_rope_pull(found, len(pulls)))
            continue
        force = _take_force(clause, "FPQXTW")
        if force is None:
            raise _unclear(clause, example)
        letter, size, rest = force
        pulls.append(Pull(letter, "force", size, _direction(rest, clause)))
    ropes = [n for n, pull in enumerate(pulls) if pull.kind == "rope"]
    named = [
        replace(pull, name="T" if len(ropes) == 1 else f"T{ropes.index(n) + 1}")
        if pull.kind == "rope" and not pull.name
        else pull
        for n, pull in enumerate(pulls)
    ]
    if len({pull.name for pull in named}) < len(named):
        counts: dict[str, int] = {}
        for n, pull in enumerate(named):
            counts[pull.name] = counts.get(pull.name, 0) + 1
            named[n] = replace(pull, name=f"{pull.name}{counts[pull.name]}")
    if asked_mass:
        # An unknown weight is an unknown force straight down.
        named.append(Pull("W", "force", None, 270.0))
    return Knot(
        None if asked_mass else mass,
        tuple(named),
        re.search(r"\bpushed$", head) is not None,
        _g(reading),
        tuple(reading.find),
    )


def _rope_pull(found: re.Match[str], _number_of: int) -> Pull:
    text = found[2].lower()
    size = _scaled(_number(found[5]), found[6], _FORCE, "force") if found[5] else None
    if text == "straight up":
        return Pull(found[1] or "", "rope", size, 90.0)
    if text == "?":
        return Pull(found[1] or "", "rope", size, None)
    angle = 0.0 if text == "level" else _number(text)
    if not found[4] and angle != 90.0:
        raise ProblemError("Say which side each rope goes to: rope 40° left, rope 40° right.")
    angle = -angle if found[3] else angle
    return Pull(found[1] or "", "rope", size, 180.0 - angle if found[4] == "left" else angle)


def _direction(text: str, clause: str) -> float | None:
    """A direction in the plane, in degrees anticlockwise from the right."""
    fixed = {"right": 0.0, "up": 90.0, "left": 180.0, "down": 270.0, "horizontal": 0.0}
    text = text.strip().lower()
    if text in ("at ?", "at ?°", "?"):
        return None
    if text in fixed:
        return fixed[text]
    match = re.fullmatch(rf"at\s+({_NUMBER})\s*{_DEGREES}", text)
    if match:
        return _number(match[1]) % 360.0
    match = re.fullmatch(rf"(right|left)\s+at\s+({_NUMBER})\s*{_DEGREES}\s*(above|below)?", text)
    if match:
        angle = -_number(match[2]) if match[3] == "below" else _number(match[2])
        return (180.0 - angle if match[1] == "left" else angle) % 360.0
    raise ProblemError(
        f"“{clause}”: say where the force points: right, left, up, down, or at 40° "
        "(anticlockwise from the right)."
    )


def _movable(parts: list[list[str]], reading: _Reading) -> Movable:
    example = "12 kg on movable pulley, F = 80 N"
    load = _head_mass(parts[0][0], "the load")
    if load is None:
        raise ProblemError("Give the load on the movable pulley a mass.")
    case = Movable(load, g=_g(reading), find=tuple(reading.find))
    for clause in parts[0][1:]:
        about, value = _take_acceleration(clause)
        if about:
            case = replace(case, acceleration=value)
            continue
        force = _take_force(clause, "FPT")
        if force is None:
            raise _unclear(clause, example)
        case = replace(case, force=force[1])
    rest = [part for part in parts[1:] if _link(part, reading) is None]
    if not rest:
        return case
    if len(rest) > 1 or case.force is not None:
        raise ProblemError("The free end of the rope is either pulled or tied to one block.")
    name, block = _block(rest[0], 0, reading)
    if block.forces or block.drags or block.speed:
        raise ProblemError("Here the other block can only have a mass, a place and friction.")
    return replace(case, other=replace(block, name=name or "A"))


# ----- Writing --------------------------------------------------------------------------


def _shown(value: float) -> str:
    return value.text if isinstance(value, Letter) else exact(value)


def _with_unit(value: float, unit: str) -> str:
    return value.text if isinstance(value, Letter) else f"{exact(value)} {unit}"


def write(case: Case) -> str:
    """The problem as text that ``parse`` reads back unchanged."""
    if isinstance(case, Problem):
        return write_problem(case)
    writers: dict[type, Callable[..., str]] = {
        Lift: _write_lift,
        Carried: _write_carried,
        Stack: _write_stack,
        Knot: _write_knot,
        Movable: _write_movable,
    }
    return writers[type(case)](case) + _write_ending(case.g, None, case.find)


def _write_ending(g: float, after: After | None, find: tuple[str, ...]) -> str:
    text = ""
    if g != DEFAULT_G:
        text += f"; g = {exact(g)}"
    if after is not None:
        shown = f"{exact(after.amount)} {after.unit}"
        text += f"; after v = {shown}" if after.unit == "m/s" else f"; after {shown}"
    if find:
        text += f"; find {' '.join(find)}"
    return text


def _write_block(problem: Problem | None, block: Block, index: int, usual_name: str) -> str:
    unknown = problem.unknown if problem is not None else None

    def hidden(kind: str, number: int = 0) -> bool:
        return unknown == Slot(kind, index, number)

    angle = "?°" if hidden("angle") else _shown(block.angle)
    if angle != "?°" and not isinstance(block.angle, Letter):
        angle += "°"
    where = {
        Place.FLOOR: "on floor",
        Place.SLOPE: f"on slope {angle}",
        Place.HANGING: "hanging",
        Place.WALL: "on wall",
    }[block.place]
    text = "" if block.name == usual_name else f"{block.name} = "
    text += f"{'? kg' if hidden('mass') else _with_unit(block.mass, 'kg')} {where}"
    if hidden("friction"):
        text += ", μ = ?"
    elif block.static or block.kinetic:
        if block.static == block.kinetic:
            text += f", μ = {_shown(block.static)}"
        else:
            text += f", μs = {_shown(block.static)}, μk = {_shown(block.kinetic)}"
    for number, force in enumerate(block.forces):
        size = "? N" if hidden("force", number) else _with_unit(force.size, "N")
        text += f", {force.name or 'F'} = {size} {force.direction}"
        if hidden("tilt", number):
            text += " at ?° above"
        elif force.angle:
            side = "above" if force.angle > 0 else "below"
            tilt = (
                _shown(force.angle)
                if isinstance(force.angle, Letter)
                else exact(abs(force.angle)) + "°"
            )
            text += f" at {tilt} {side}"
            if block.place is Place.SLOPE:
                text += " the slope"
        if force.spring:
            text += f" by spring {exact(force.spring)} N/m"
    for number, drag in enumerate(block.drags):
        size = "? N" if hidden("drag", number) else _with_unit(drag.size, "N")
        text += f", {drag.kind} = {size}"
    if block.speed:
        text += f", v = {_with_unit(block.speed, 'm/s')} {block.heading}"
    if problem is not None:
        text += _write_motion(problem, index)
    return text


def _write_motion(problem: Problem, index: int) -> str:
    text = ""
    given = problem.given
    if given is not None and given.block == index:
        text += {
            "acceleration": f", a = {_with_unit(given.value, 'm/s²')} {given.heading}",
            "steady": f", constant speed {given.heading}",
            "slipping": f", about to slip {given.heading}",
            "rest": ", at rest",
            "period": f", period = {_with_unit(given.value, 's')}",
        }[given.kind]
    journey = problem.journey
    if journey is not None and journey.block == index:
        values = (
            ("u", journey.start, "m/s"),
            ("v", journey.end, "m/s"),
            ("s", journey.distance, "m"),
            ("t", journey.time, "s"),
        )
        listed = " ".join(f"{k} = {exact(v)} {unit}" for k, v, unit in values if v is not None)
        text += f", goes {journey.heading} with {listed}"
    if problem.ground is not None and problem.ground[0] == index:
        text += f", {exact(problem.ground[1])} m above ground"
    return text


def _write_tie(tie: Tie, unknown: Slot | None) -> str:
    if tie.stiffness is None:
        return "rope"
    k = "? N/m" if unknown == Slot("stiffness") else _with_unit(tie.stiffness, "N/m")
    text = f"spring k = {k}"
    if tie.stretch is not None:
        word = "compressed" if tie.stretch < 0 else "stretched"
        centimetres = float(f"{abs(tie.stretch) * 100:.13g}")
        text += f", {word} {exact(centimetres)} cm"
    if tie.natural is not None:
        text += f", natural length {exact(float(f'{tie.natural * 100:.13g}'))} cm"
    return text


_JOINT_TEXT = {ROPE: "rope", PULLEY: "rope over pulley", TOUCH: "touching", ROD: "rod"}


def write_problem(problem: Problem) -> str:
    """A row of blocks as text that ``parse`` reads back unchanged."""
    parts: list[str] = []
    top = "ceiling" if problem.blocks[0].place is Place.HANGING else "wall"
    if problem.start is not None:
        parts += [top, _write_tie(problem.start, problem.unknown)]
    letters = list(names())
    for index, block in enumerate(problem.blocks):
        if index:
            parts.append(_JOINT_TEXT[problem.joints[index - 1]])
        parts.append(_write_block(problem, block, index, letters[index]))
    if problem.end is not None:
        top = "ceiling" if problem.blocks[-1].place is Place.HANGING else "wall"
        parts += [_write_tie(problem.end, problem.unknown), top]
    return " — ".join(parts) + _write_ending(problem.g, problem.after, problem.find)


def _signed_acceleration(value: float) -> str:
    if not value:
        return "constant speed"
    return f"a = {exact(abs(value))} m/s² {'up' if value > 0 else 'down'}"


def _write_lift(case: Lift) -> str:
    text = f"{'?' if case.mass is None else exact(case.mass)} kg in lift"
    if case.lift_mass is not None:
        text += f", lift {exact(case.lift_mass)} kg"
    if case.acceleration is not None:
        text += f", {_signed_acceleration(case.acceleration)}"
    if case.normal is not None:
        text += f", N = {exact(case.normal)} N"
    if case.tension is not None:
        text += f", T = {exact(case.tension)} N"
    return text


def _write_friction(static: float | None, kinetic: float | None, where: str = "") -> str:
    if static is None:
        return ""
    if kinetic is None or static == kinetic:
        return f", μ = {exact(static)}{where}"
    return f", μs = {exact(static)}{where}, μk = {exact(kinetic)}{where}"


def _write_carried(case: Carried) -> str:
    text = "box" if case.mass is None else f"{exact(case.mass)} kg"
    text += " on front of cart" if case.place == "front" else " on lorry"
    text += _write_friction(case.static, case.kinetic)
    if case.acceleration is not None:
        text += f", a = {exact(case.acceleration)} m/s²"
    if case.speed is not None:
        text += f", brakes from {exact(case.speed)} m/s"
    return text


def _write_stack(case: Stack) -> str:
    text = f"{exact(case.top)} kg on top of {exact(case.bottom)} kg"
    text += _write_friction(case.static, case.kinetic, " between")
    if case.floor_static:
        text += _write_friction(case.floor_static, case.floor_kinetic, " with floor")
    if case.tied:
        text += ", tied to wall"
    if case.steady:
        text += ", constant speed"
    if not case.steady or case.on == "top":
        size = "?" if case.force is None else exact(case.force)
        text += f", F = {size} N on {case.on}"
    return text


def _write_pull(pull: Pull) -> str:
    size = "" if pull.size is None else f" = {exact(pull.size)} N"
    if pull.kind == "rope":
        if pull.angle is None:
            return f"rope ?{size}"
        if pull.angle == 90.0:
            return f"rope straight up{size}"
        left = 90.0 < pull.angle < 270.0
        angle = 180.0 - pull.angle if left else (pull.angle + 180.0) % 360.0 - 180.0
        side = "left" if left else "right"
        if not angle:
            return f"rope level {side}{size}"
        return f"rope {exact(round(abs(angle), 10))}° {'below ' if angle < 0 else ''}{side}{size}"
    words = {0.0: "right", 90.0: "up", 180.0: "left", 270.0: "down"}
    where = "at ?" if pull.angle is None else words.get(pull.angle, f"at {exact(pull.angle)}°")
    return f"{pull.name} = {'?' if pull.size is None else exact(pull.size)} N {where}"


def _write_knot(case: Knot) -> str:
    pulls = [p for p in case.pulls if not (p.name == "W" and p.size is None)]
    if len(pulls) < len(case.pulls):
        head = "? kg held"
    else:
        held = "pushed" if case.free else "held"
        head = f"point {held}" if case.mass is None else f"{exact(case.mass)} kg {held}"
    return ", ".join([head, *(_write_pull(pull) for pull in pulls)])


def _write_movable(case: Movable) -> str:
    text = f"{exact(case.load)} kg on movable pulley"
    if case.acceleration is not None:
        text += f", {_signed_acceleration(case.acceleration)}"
    if case.other is not None:
        return f"{text} — rope over pulley — {_write_block(None, case.other, 0, 'A')}"
    return f"{text}, F = {'?' if case.force is None else exact(case.force)} N"


# ----- Single values, for the boxes in the panel ------------------------------------------

_AMOUNTS: dict[str, tuple[dict[str, float], str]] = {
    "mass": (_MASS, "kg"),
    "force": (_FORCE, "N"),
    "length": (_LENGTH, "m"),
    "stiffness": (_STIFF, "N/m"),
    "speed": (_SPEED, "m/s"),
    "time": (_TIME, "s"),
    "acceleration": ({"m/s²": 1.0, "m/s^2": 1.0, "m/s2": 1.0}, "m/s²"),
    "angle": ({"°": 1.0, "deg": 1.0, "degrees": 1.0}, "°"),
    "number": ({"": 1.0}, ""),
}


def parse_amount(text: str, what: str) -> float:
    """Read ``500 g`` as 0.5 (kilograms). Without a unit, the usual one is meant."""
    units, usual = _AMOUNTS[what]
    match = re.fullmatch(rf"([-+]?)\s*({_NUMBER})\s*(\S*)", clean(text), re.I)
    if not match:
        raise ProblemError(f"“{text.strip()}” is not a number.")
    value = _scaled(_number(match[2]), match[3] or usual, units, what)
    return -value if match[1] == "-" else value
