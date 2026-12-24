"""A starting point for a question that was not read.

Every refusal shows the closest set-up in the exact notation, with the numbers of the question
in their places and usual values elsewhere, so that the student corrects a line instead of
starting again.
"""

from __future__ import annotations

from mechanicscanvas.domain.problem import ProblemError
from mechanicscanvas.formatting import exact

from .notation import parse
from .reading_requests import SLOPE, SURFACE, QuestionError
from .reading_scene import AT_REST, SLIP, STEADY, Row
from .reading_single import Situation
from .words import NUM, ROD_WORDS, STRING, Words, listed, swap

_USUAL_MASS = ("5 kg", "3 kg", "2 kg", "4 kg", "6 kg", "1 kg")
#: Pounds, feet and inches in kilograms and metres.
_CONVERTED = (
    (r"(?i:lbs?|pounds?)", 0.45359237, "kg"),
    (r"(?i:ft|feet|foot)", 0.3048, "m"),
    (r"(?i:inch(?:es)?|in\.)", 0.0254, "m"),
    (r"(?i:yards?|yd)", 0.9144, "m"),
    (r"(?i:miles?)", 1609.344, "m"),
    (r"(?i:ounces?|oz)", 0.0283495, "kg"),
    (r"(?i:slugs?)", 14.5939, "kg"),
)


def in_metric(text: str) -> str:
    """The question with pounds and feet turned into kilograms and metres."""
    for unit, size, name in _CONVERTED:
        text = swap(
            rf"(?<![\w.])({NUM})[ -]?{unit}(?:/s)?(?![A-Za-z])",
            lambda m, size=size, name=name: (  # type: ignore[misc]
                f"{exact(float(f'{_plain(m[1]) * size:.3g}'))} {name}"
                + ("/s" if m[0].endswith("/s") else "")
            ),
            text,
        )
    return text


def _plain(number: str) -> float:
    above, _, below = number.partition("/")
    return float(above) / float(below or 1)


def closest(words: Words, text: str, found: str = "", *, read: bool = False) -> str:
    """The set-up that comes closest to the text.

    ``found`` is what the reader itself suggests: its own reading (``read``) or a pattern.
    """
    given = [
        q.shown
        for q in words.quantities
        if q.kind in "MAKF" and q.value is not None and q.use != "same"
    ]
    numbers = listed(NUM, found)
    known = {number for shown in given for number in listed(NUM, shown)}
    own = bool(numbers) and all(number in known for number in numbers)
    if found and (read or own or all(shown in found for shown in given)) and _works(found) == 2:
        return found
    try:
        maker = _Closest(words, text, found)
        made = maker.candidates()
    except (ProblemError, IndexError, KeyError, ValueError):
        made = []
    candidates = [*made, found, "5 kg on floor, μ = 0.2, F = 20 N right"]
    for level in (2, 1):
        for candidate in candidates:
            if candidate and _works(candidate) >= level:
                return candidate
    return candidates[-1]


def _works(notation: str) -> int:
    """2 when it can be solved, 1 when it can only be read, 0 when not even that."""
    from .worked import solve

    try:
        case = parse(notation)
    except ProblemError:
        return 0
    try:
        solve(case)
    except ProblemError:
        return 1
    return 2


class _Closest:
    def __init__(self, words: Words, text: str, hint: str) -> None:
        self.words = words
        self.scene = Situation(words, text)
        self.hint = hint
        self.masses = [thing.mass.shown if thing.mass is not None else "" for thing in words.things]
        self.has = self.scene.has

    def candidates(self) -> list[str]:
        """The best guess first, then simpler ones."""
        kind = self._kind()
        return [
            text
            for text in (getattr(self, f"_{kind}")(), self._single(), self._single(bare=True))
            if text
        ]

    def _kind(self) -> str:
        hint, has = self.hint, self.has
        if "lorry" in hint or "front of cart" in hint:
            return "lorry"
        if "on top of" in hint:
            return "stack"
        if "movable pulley" in hint:
            return "movable"
        if has(r"\b(?:lift|elevator)\b(?! force)") and len(self.masses) < 2:
            return "lift"
        if "held" in hint:
            return "knot"
        if "spring" in hint or has(r"\bspring\b") and self.scene.marks("S"):
            return "spring"
        if "on wall" in hint:
            return "wall"
        if has(r"\bpulleys?\b") or "pulley" in hint and len(self.masses) > 1:
            return "pulley"
        return "row" if len(self.masses) > 1 else "single"

    # ----- The numbers of the question ---------------------------------------------------------

    def mass(self, index: int) -> str:
        own = self.masses[index] if index < len(self.masses) else ""
        if own:
            return own
        return next(usual for usual in _USUAL_MASS if usual not in self.masses)

    def first(self, kind: str, usual: str = "") -> str:
        marks = self.scene.numbered(kind)
        return self.scene.quantity(marks[0]).shown if marks else usual

    def friction(self) -> list[str]:
        marks = self.scene.numbered("K")
        sides = {self.scene.quantity(m).side: self.scene.quantity(m).shown for m in marks}
        if "s" in sides and "k" in sides:
            return [f"μs = {sides['s']}", f"μk = {sides['k']}"]
        if marks:
            return [f"μ = {next(iter(sides.values()))}"]
        smooth = self.has(
            r"\bsmooth\b|\bfrictionless\b|\bno friction\b|\bwithout friction|\b(?:ignore|neglect)\w* "
            r"(?:all |any )?friction"
        )
        rough = self.has(r"\brough\b|\bfriction\b(?!less)")
        return ["μ = 0.2"] if rough and not smooth and not self.drags() else []

    def slope(self) -> str:
        angles = [self.scene.quantity(a).shown for a in self.scene.slope_angles()]
        return angles[0] if angles else "30°"

    def drags(self) -> list[str]:
        roles = {m: self.scene.force_role(m) for m in self.scene.numbered("F")}
        return [
            f"{role} = {self.scene.quantity(m).shown}"
            for m, role in roles.items()
            if role in ("resistance", "friction", "braking")
        ]

    def pushes(self, way: str) -> list[str]:
        marks = [
            m
            for m in self.scene.numbered("F")
            if self.scene.force_role(m) in ("applied", "tension", "normal")
        ]
        tilts = [
            self.scene.quantity(a).shown
            for a in self.scene.numbered("A")
            if self.scene.angle_role(a).startswith("force")
            and 0 < (self.scene.quantity(a).value or 0) < 90
        ]
        tilt = f" at {tilts[0]} above" if tilts and way == "right" else ""
        return [f"F = {self.scene.quantity(m).shown} {way}{tilt}" for m in marks[:2]]

    def condition(self, way: str) -> str:
        if self.scene.numbered("C"):
            return f"a = {self.first('C')} {way}"
        if self.has(STEADY):
            return f"constant speed {way}"
        if self.has(SLIP):
            return f"about to slip {way}"
        return "at rest" if self.has(AT_REST) else f"a = 2 m/s² {way}"

    def moment(self) -> str:
        if self.scene.asked("v", "s", "t") is None:
            return ""
        for kind in "TL":
            if self.scene.numbered(kind):
                return f"; after {self.first(kind)}"
        return "; after 3 s"

    # ----- The situations ----------------------------------------------------------------------

    def _place(self) -> str:
        if self.scene.slope_angles() or self.has(
            rf"\b(?:up|down|on) (?:an? |the )(?:[a-z]+ ){{0,2}}{SLOPE}\b"
        ):
            return "slope"
        level = self.has(rf"\b{SURFACE}\b|\bhorizontal")
        return (
            "hanging"
            if not level and self.has(r"\bhang|\bsuspend|\bvertical|\brais|\blift|\blower|\bfall")
            else "floor"
        )

    def _single(self, *, bare: bool = False) -> str:
        place = self._place()
        way = {"floor": "right", "slope": "up", "hanging": "up"}[place]
        if place == "slope" and self.has(r"\bdown\b") and not self.has(r"\bup\b"):
            way = "down"
        where = (
            f"on slope {self.slope()}"
            if place == "slope"
            else "hanging"
            if place == "hanging"
            else "on floor"
        )
        asked = self.scene.asked
        rub = self.friction() if place != "hanging" else []
        pushes = self.pushes("up" if place != "floor" else "right")
        drags = self.drags()
        mass = self.mass(0)
        ending = ""
        if bare:
            pushes = pushes or (
                [] if place == "slope" else [f"F = 20 N {'up' if place == 'hanging' else 'right'}"]
            )
            return ", ".join([f"{mass} {where}", *rub, *pushes[:1]])
        if asked("μ") and place != "hanging":
            rub, ending = ["μ = ?"], self.condition(way)
        elif asked("m") and self.masses[:1] == [""]:
            mass, ending = "? kg", self.condition(way)
        elif asked("F", "T") and not pushes or place == "hanging" and not pushes:
            pushes = [f"F = ? N {'up' if place != 'floor' else 'right'}"]
            ending = self.condition(way)
        else:
            start = self.first("V")
            ending = f"v = {start} {way}" if start else ""
            if not (pushes or ending or place == "slope"):
                pushes = ["F = 20 N right"]
        said = ", ".join(
            part for part in (f"{mass} {where}", *rub, *pushes, *drags, ending) if part
        )
        return said + ("" if "?" in said else self.moment())

    def _blocks(self, *, pulley: bool) -> list[Row]:
        rows = [Row(n) for n in range(max(2, min(len(self.masses), 3)))]
        known = [row for row in rows if row.index < len(self.words.things)]
        for row in known:
            alone = [Row(row.index)]
            try:
                self.scene._places(alone)
                row.place, row.angle = alone[0].place, alone[0].angle
            except QuestionError:
                pass
        ground = self._place() if pulley or self._place() != "hanging" else "hanging"
        for n, row in enumerate(rows):
            if row.place:
                continue
            if pulley:
                last = n == len(rows) - 1 or ground == "hanging"
                row.place = "hanging" if last else ground
            else:
                row.place = ground
        if (
            pulley
            and all(row.place != "hanging" for row in rows)
            and len(self.scene.slope_angles()) < 2
        ):
            rows[-1].place = "hanging"
        return rows

    def _block(self, row: Row, angle: str) -> str:
        where = {"floor": "on floor", "slope": f"on slope {row.angle or angle}"}.get(
            row.place, "hanging"
        )
        name = self.words.things[row.index].name if row.index < len(self.words.things) else ""
        rub = self.friction() if row.place in ("floor", "slope") else []
        return ", ".join([f"{name + ' = ' if name else ''}{self.mass(row.index)} {where}", *rub])

    def _pulley(self) -> str:
        rows = self._blocks(pulley=True)
        angles = [self.scene.quantity(a).shown for a in self.scene.slope_angles()] or ["30°"]
        rows.sort(key=lambda row: row.place == "hanging")
        parts = [self._block(row, angles[min(n, len(angles) - 1)]) for n, row in enumerate(rows)]
        links = [
            " — rope — "
            if one.place == two.place != "hanging" and len(rows) > 2
            else " — rope over pulley — "
            for one, two in zip(rows, rows[1:], strict=False)
        ]
        if len(rows) == 3 and [row.place == "hanging" for row in rows] == [False, True, True]:
            parts = [parts[1], parts[0], parts[2]]
        return (
            parts[0]
            + "".join(link + part for link, part in zip(links, parts[1:], strict=True))
            + self.moment()
        )

    def _row(self) -> str:
        rows = self._blocks(pulley=False)
        link = (
            "touching"
            if self.has(r"\btouch|\bcontact|\bside by side|\bpushes")
            else (
                "rod"
                if self.has(rf"\b{ROD_WORDS}\b") and not self.has(rf"\b{STRING}\b")
                else "rope"
            )
        )
        place = rows[0].place
        for row in rows:
            row.place = place
        parts = [self._block(row, self.slope()) for row in rows]
        way = "right" if place == "floor" else "up"
        push = (
            self.pushes(way)
            or [f"F = 20 N {way}" if self.scene.asked("F") is None else f"F = ? N {way}"]
        )[0]
        end = 0 if link == "touching" else -1
        parts[end] += f", {push}"
        if "?" in push:
            parts[end] += f", {self.condition(way)}"
        return f" — {link} — ".join(parts) + ("" if "?" in push else self.moment())

    def _lift(self) -> str:
        reading = self.first("F")
        a = self.first("C", "" if reading else "1.5 m/s²")
        way = "down" if self.has(r"\bdown") and not self.has(r"\bup") else "up"
        steady = self.has(STEADY) and not self.scene.numbered("C")
        said = "constant speed" if steady else f"a = {a} {way}" if a else f"N = {reading}"
        return f"{self.mass(0) if self.masses else '70 kg'} in lift, {said}"

    def _lorry(self) -> str:
        rub = self.friction() or ["μ = 0.35"]
        a = self.first("C")
        front = self.hint.split(",")[0].endswith("cart")
        where = "front of cart" if front else "lorry"
        head = self.mass(0) if self.masses and self.masses[0] else "box"
        return ", ".join([f"{head} on {where}", *rub, *([f"a = {a}"] if a else [])])

    def _stack(self) -> str:
        pair = self.scene._on_top() or (0, 1)
        rub = [f"{one} between" for one in self.friction() or ["μ = 0.4"]]
        force = (self.pushes("") or ["F = ? N "])[0].strip().removesuffix(" at")
        return ", ".join(
            [f"{self.mass(pair[0])} on top of {self.mass(pair[1])}", *rub, f"{force} on bottom"]
        )

    def _movable(self) -> str:
        force = self.pushes("")
        return f"{self.mass(0)} on movable pulley, " + (
            force[0].strip() if force else "F = ? N, constant speed"
        )

    def _knot(self) -> str:
        if "point" in self.hint or not self.masses:
            marks = self.scene.numbered("F")
            aims = [(m, way) for m, way in self.scene._aims(marks) if way is not None]
            if len(aims) == len(marks) > 1:
                pulls = [
                    f"F{n} = {self.scene.quantity(m).shown} at {exact(round(way % 360, 6))}°"
                    for n, (m, way) in enumerate(aims, start=1)
                ]
                if self.scene.asked("a") and self.masses and self.masses[0]:
                    return ", ".join([f"{self.masses[0]} pushed", *pulls])
                return ", ".join(["point held", *pulls, "P = ? N at ?"])
            forces = [self.scene.quantity(m).shown for m in self.scene.numbered("F")]
            one, two = [*forces, "6 N", "8 N"][:2]
            angle = self.first("A", "60°")
            return f"point held, F1 = {one} at {angle}, F2 = {two} right, P = ? N at ?"
        angles = [self.scene.quantity(a).shown for a in self.scene.numbered("A")]
        left = angles[0] if angles else "40°"
        right = angles[1] if len(angles) > 1 else left
        return f"{self.mass(0)} held, rope {left} left, rope {right} right"

    def _spring(self) -> str:
        k = self.first("S", "200 N/m")
        level = self.has(rf"\b{SURFACE}\b|\bhorizontal")
        lengths = self.scene.numbered("L")
        size = self.scene.quantity(lengths[0]).value if lengths else None
        stretch = f", stretched {exact(round((size or 0.1) * 100, 6))} cm"
        if self.scene.asked("k") and not self.scene.numbered("S"):
            return f"ceiling — spring k = ? N/m{stretch} — {self.mass(0)} hanging, at rest"
        if level:
            return f"wall — spring k = {k}{stretch} — {self.mass(0)} on floor"
        return f"ceiling — spring k = {k} — {self.mass(0)} hanging"

    def _wall(self) -> str:
        rub = self.friction() or ["μ = 0.4"]
        force = self.pushes("into") or ["F = ? N into, at rest"]
        return ", ".join([f"{self.mass(0)} on wall", *rub, force[0]])
