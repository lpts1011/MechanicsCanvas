"""Forces that meet at a point: ropes that hold something up, and forces to be added."""

from __future__ import annotations

import math

from mechanicscanvas.formatting import exact

from .reading_requests import SLOPE, SURFACE
from .reading_scene import AT_REST
from .reading_springs import Springs
from .words import COUNTS, STRING, cut, listed, match_start, search, swap

_FOUR = r"(?:north|south|east|west)"
_COMPASS = (
    rf"\b{_FOUR}(?:wards?|erly)?\b|\bnorth-?\s?(?:east|west)|\bsouth-?\s?(?:east|west)|\bbearing\b"
)
_AXIS = r"\b[xy][- ]?(?:axis|direction)\b"
#: "Two forces of 10 N each act at 60° to each other".
_EQUAL = r"\b(two|three) (?:equal |identical |horizontal )*(?:forces|pulls|tensions)\b(?:[^.<]{0,30}<F\d+>)"
_POINT = (
    r"\bconcurrent|\bcoplanar|\b(?:two|three) (?:[a-z]+ )?forces (?:act|of|are|pull|meet)|\bforces "
    r"act (?:on|at) (?:a|the) (?:point|particle)|\bresultant of|\bequilibrant\b|"
    r"\bact(?:ing)? at (?:one|the same|a) point\b|"
    r"\bact(?:ing)? at right angles\b|\b(?:two|mutually) perpendicular\b|\bperpendicular "
    r"(?:horizontal )?forces\b"
)
_FIXED = {0.0: "right", 90.0: "up", 180.0: "left", 270.0: "down"}


class Points(Springs):
    """Reads knots, hung lamps, force tables and resultants."""

    #: Whether every angle is read like on a force table, from the same line.
    table = False

    # ----- Ropes at angles -----------------------------------------------------------------------

    def knot(self) -> tuple[str, list[str]] | None:
        if self.meets():
            return self._forces_at_point()
        angles = [a for a in self.marks("A")]
        tilt = (
            not angles
            and self.asked("θ") is not None
            and self.has(r"\bhorizontal(?:ly)? (?:force|pull|push)")
        )
        if self.has(r"\bpulley|\bspring\b") or not (angles or tilt) or len(self.things) != 1:
            if self.has(r"\bknot\b"):
                raise self.refuse(
                    "A knot joined to more than one mass is not supported.",
                    "15 kg held, rope 37° left, rope 53° right",
                )
            return None
        hung = self.has(
            rf"\b(?:hang\w*|hung|suspended|supported|held|supports?|holds?|holding|"
            rf"attached)\b[^.]{{0,60}}\b(?:{STRING})\b|"
            rf"\b{STRING}\b[^.]{{0,60}}\b(?:hang\w*|hung|suspend\w*|support\w*|hold\w*|ceiling)\b"
        )
        ground = self.has(
            rf"\b(?:on|along|across|over|up|down) (?:an? |the )?(?:(?:[a-z]+|<A\d+>) "
            rf"){{0,3}}?(?:{SURFACE}|{SLOPE})\b"
        )
        if not hung or ground:
            return None
        if self.has(r"\bknot\b") and self.has(rf"\bon (?:an? |the )(?:[a-z]+ ){{0,2}}{SURFACE}"):
            raise self.refuse(
                "A knot tied to a block on a table is not supported.",
                "15 kg held, rope 37° left, rope 53° right",
            )
        return self._hung(angles)

    def _hung(self, angles: list[str]) -> tuple[str, list[str]]:
        """Something held up by one, two or three ropes, perhaps pulled aside."""
        example = "15 kg held, rope 37° left, rope 53° right"
        moving = swap(AT_REST, "", self.text)
        if search(r"\baccelerat", swap(r"acceleration due to gravity", "", moving)):
            raise self.refuse(
                "Something hung from ropes at angles has to be at rest here.", example
            )
        two = self.has(
            rf"\b(?:two|both|pair of|either|each|midpoint|middle|centre|center|"
            rf"halfway) ?(?:of )?(?:[a-z]+ ){{0,3}}?(?:{STRING}|"
            r"of|point)?\b"
        ) and self.has(
            r"\btwo\b|\beach\b|\bboth\b|\bmidpoint|\bmiddle|\bcentre|\bcenter|\bpair\b|\bhalf"
            r"|\bother (?:[a-z]+ )?(?:makes|is|at)|\beither side"
        )
        side_force = self.has(
            r"\bhorizontal(?:ly)? (?:force|pull|push|wind)|\b(?:pulled|pushed|drawn|"
            r"blown) (?:aside|sideways|to one side|"
            r"horizontally)|\bhorizontally (?:pulled|pushed)|\bforce (?:[a-zF<>\d]+ "
            r"){0,6}horizontally"
        ) or bool(
            self.marks("F") and not self.has(r"\btension") and self.has(r"\bhorizontal force")
        )
        three = self.has(rf"\bthree (?:[a-z]+ ){{0,2}}{STRING}")
        level = self.has(
            r"\b(?:one|other|first|second)(?: of (?:them|which))?,? (?:is |being |runs |"
            r"running |which is )?horizontal\b"
        ) or self.has(
            rf"\b(?:other|one|second|first|a|the|upper|lower)? ?(?:{STRING} )?(?:is |runs "
            rf"|being )?horizontal(?:ly)?"
            rf"(?: {STRING})\b|\b(?:other|one|second|first|{STRING})(?: {STRING})? (?:is|"
            rf"runs|being|pulls)"
            r" (?:horizontal|horizontally|level)\b"
        )
        tied = self.has(
            rf"\bfrom an? (?:[a-z]+ )?{STRING} (?:that is |which is )?(?:tied|attached|"
            rf"fastened|connected|joined) to two|\bknot\b"
        )
        if (
            three
            and not (tied and len(angles) == 2)
            and not self.has(
                r"\bvertical (?:string|rope|cable|cord|wire)|\bhangs? (?:vertically|down|below)"
            )
        ):
            raise self.refuse(
                "Three ropes at angles have too many unknown tensions for this app.", example
            )
        if tied and len(angles) == 2:
            hung_mass = self.things[0].mass
            weight = (hung_mass.value or 0.0) * (self.words.g or 9.8) if hung_mass else 0.0
            self.note(
                "The lowest rope carries just the weight, so its tension is m g"
                + (f" = {weight:.4g} N." if weight else ".")
            )
        slants = [self._from_level(angle) for angle in angles] or ["?"]
        unknown_mass = self.things[0].mass is None or (
            self.things[0].mass.value is None and self.asked("m") is not None
        )
        mass = "? kg" if unknown_mass else self.mass(0)
        if mass not in ("? kg",) and not mass.endswith("kg"):
            raise self.refuse("Ropes at angles need the mass as a number.", example)
        tensions = [m for m in self.numbered("F") if self.force_role(m) == "tension"]
        pushes = [m for m in self.marks("F") if m not in tensions]
        limited = self.has(
            r"\b(?:break|snap|maximum tension|withstand|breaking (?:strain|strength|"
            r"tension)|exceed)"
        )
        if limited:
            raise self.refuse(
                "The greatest load before a rope breaks is not worked out here. Put in "
                "a tension to try: ? kg held, rope 40° left = 50 N, rope 40° right",
                example,
            )
        if self.has(r"angle between|<A\d+> (?:with|to) each other"):
            if len(slants) != 1 or not two:
                raise self.refuse("Give the angle of each rope with the horizontal.", example)
            between = self.quantity(angles[0]).value or 0.0
            half = exact(round(90 - between / 2, 10))
            self.note(
                f"The ropes were taken as symmetrical, so each makes {half}° with the horizontal."
            )
            slants = [f"{half}°"]
        said: list[str] = []
        # "Find the tension in each rope" does not make the ropes alike.
        told = swap(
            r"\btensions? (?:in|of) (?:each|both|either)(?: of)?\b", "tension in", self.text
        )
        equal = search(
            r"\b(?:each|both|equal|same|either|midpoint|middle|cent(?:re|er)|halves|half|"
            r"halfway|symmetric\w*|angle between)\b",
            told,
        )
        if len(slants) == 1 and not side_force and not level and not equal:
            raise self.refuse("Give the angle of each rope with the horizontal.", example)
        if side_force and not two:
            if len(slants) != 1:
                raise self.refuse(
                    "Give one angle for the rope.", "4 kg held, rope 65° left, P = ? N right"
                )
            rope = "rope ?" if slants == ["?"] else f"rope {slants[0]} left"
            if slants == ["?"]:
                self.note(
                    "The angle is given from the horizontal; from the vertical it is "
                    "90° minus that."
                )
            if tensions:
                rope += f" = {self.use(tensions[0], 'tension in the rope')}"
            letter = "F"
            size = "?"
            for mark in pushes[:1]:
                quantity = self.quantity(mark)
                letter = quantity.letter if quantity.letter in ("P", "Q", "X") else "F"
                shown = self.use(mark, "horizontal force")
                size = "?" if quantity.value is None else shown.removesuffix(" N")
            said = [rope, f"{letter} = {size} N right"]
        elif level and len(slants) == 1:
            said = ["rope level left", f"rope {slants[0]} right"]
        elif len(slants) == 2:
            said = [f"rope {slants[0]} left", f"rope {slants[1]} right"]
            if not self.has(
                r"\bleft\b[^.]*\bright\b|\bright\b[^.]*\bleft\b|\bopposite sides|"
                r"\beither side|\btwo\b|\bother\b"
            ):
                raise self.refuse("Say on which side each rope is.", example)
        elif len(slants) == 1 and two:
            said = [f"rope {slants[0]} left", f"rope {slants[0]} right"]
        else:
            raise self.refuse(
                "Say how it is held: the angle of each rope with the horizontal.", example
            )
        if tensions and not side_force:
            if len(tensions) > 1 or not unknown_mass:
                raise self.refuse("Leave the tension out, or ask for the mass.", example)
            said[0] += f" = {self.use(tensions[0], 'tension in one rope')}"
        return ", ".join([f"{mass} held", *said]), self.finds()

    def _from_level(self, mark: str) -> str:
        """An angle measured from the vertical or a wall, turned into one from the horizontal."""
        quantity = self.quantity(mark)
        if quantity.value is None:
            raise self.refuse(
                "Ropes at angles need numbers for the angles.",
                "15 kg held, rope 37° left, rope 53° right",
            )
        _, after = self.around(mark)
        shown = self.use(mark, "angle of a rope")
        first = search(r"\b(vertical|wall|horizontal|ceiling|roof|beam|ground)\b", after)
        where = first[1] if first else ""
        if not where:
            before, _ = self.around(mark)
            last = listed(
                r"\b(?:to|with|from|above|below) the (vertical|wall|horizontal|ceiling)\b", before
            )
            where = last[-1] if last else ""
        if not where and not search(r"\bbetween\b|to each other|with each other", self.text):
            raise self.refuse(
                "Say what the angles are measured from: the horizontal or the vertical."
            )
        if where in ("vertical", "wall"):
            turned = exact(round(90 - quantity.value, 10)) + "°"
            self.note(f"{shown} to the vertical is {turned} to the horizontal.")
            return turned
        return shown

    # ----- Forces at a point ---------------------------------------------------------------------------

    def meets(self) -> bool:
        """Whether forces in several directions meet at a point, seen from above."""
        pulls = [m for m in self.marks("F") if self.force_role(m) in ("applied", "tension")]
        self.table = (
            self.has(
                r"\bforce (?:table|board)\b|\bmeasured (?:anti-?clockwise |counter-?clockwise )?from"
            )
            and len(self.numbered("A")) >= len(pulls) > 1
        )
        if (
            self.has(
                rf"\bpulley|\bspring\b|\b{SLOPE}\b(?! table)|\bhang\w*|\bhung\b|\bsuspended\b|\bceiling\b"
            )
            or len(self.things) > 1
            or not pulls
        ):
            return False
        if self.has(_POINT) and not self.has(
            rf"\brough\b|\b(?:on|along|across) (?:an? |the )(?:[a-z]+ )?{SURFACE}\b"
        ):
            return True
        if len(pulls) < 2 and not self.has(_EQUAL):
            return False
        if self.has(r"\bforce (?:table|board)\b|\bconcurrent\b|\bresultant of\b"):
            return True
        ways = {way for _, way in self._aims(pulls) if way is not None}
        flat = self.has(
            rf"\bhorizontal (?:plane|{STRING}|forces)\b|\bring\b|\bknot\b|\bpoint o\b"
        ) or any(thing.noun in ("ring", "knot") for thing in self.things)
        weightless = not self.things or self.things[0].mass is None
        self.table = self.table or bool(
            flat and weightless and len(self.numbered("A")) >= len(pulls)
        )
        if self.table:
            ways = {way for _, way in self._aims(pulls) if way is not None}
            if len(ways) > 1:
                return True
        if self.has(_COMPASS) or self.has(_AXIS):
            return any(way % 180 for way in ways) and len(ways) > 1
        apart = (
            r"angle between (?:the |them|their|these)(?! (?:horizontal|slope|floor|table))|<A\d+> "
            r"(?:apart|to (?:each|one) "
            r"(?:other|another)|between them)|<A\d+> to the (?:first|other|<F)|"
            r"\b(?:right angles?|perpendicular) to (?:each other|one another|the (?:first|other)|it\b)"
        )
        return self.has(apart)

    def components(self) -> tuple[str, list[str]] | None:
        """Forces given with i and j: every part is drawn as an arrow of its own."""
        vectors = {mark: way for mark, way in self.words.vectors.items() if mark in self.text}
        if not vectors:
            return None
        example = "2 kg pushed, F1 = 3 N right, F2 = 2 N down"
        if len(self.things) > 1:
            raise self.refuse("Forces with i and j can act on one body only here.", example)
        plain = [m for m in self.numbered("F") if m not in vectors]
        if plain:
            raise self.refuse(
                f"Give the {self.quantity(plain[0]).shown} force with i and j as well.", example
            )
        if (
            self.marks("K")
            or self.marks("A")
            or self.has(r"\b(?:rough|weight|gravity|vertical(?:ly)?)\b")
        ):
            raise self.refuse(
                "Forces with i and j are read only where nothing else acts: no friction and no weight.",
                example,
            )
        if self.asked("v", "s", "t") or self.numbered("C"):
            raise self.refuse(
                "With i and j only the acceleration, the resultant and the balancing force are worked out.",
                example,
            )
        if len(set(vectors.values())) < len(vectors):
            raise self.refuse(
                "The same force with i and j is given twice. Leave one of them out.", example
            )
        said: list[str] = []
        for mark, parts in vectors.items():
            self.use(mark, "force given by its parts")
            for size, ways in zip(parts, (("right", "left"), ("up", "down")), strict=True):
                if size:
                    said.append(f"F{len(said) + 1} = {exact(abs(size))} N {ways[size < 0]}")
        across, up = (sum(way[n] for way in vectors.values()) for n in (0, 1))
        self.note("Each force is drawn as its two parts: i points to the right and j up.")
        mass = self.things[0].mass if self.things else None
        weighed = mass is not None and mass.value is not None
        balanced = self.has(
            r"\bequilibrium|\bbalanc|\b(?:third|fourth|another|extra) force|(?<!initially )\bat rest\b"
        )
        directed = self.asked("θ") is not None or self.has(r"\bdirection")
        keys = []
        if balanced:
            if directed:
                self._tell_direction("The force P", -across, -up, "the direction of i")
                keys = ["θ"]
            return ", ".join(["point held", *said, "P = ? N at ?"]), ["F", *keys]
        if abs(across) + abs(up) < 1e-9:
            raise self.refuse("These forces balance, so there is no resultant.", example)
        if directed:
            self._tell_direction("The resultant", across, up, "the direction of i")
            keys = ["θ"]
        if self.asked("a"):
            if not weighed or mass is None or mass.value is None:
                raise self.refuse("Give the mass, to find the acceleration.", example)
            one, two = (f"{part / mass.value:.4g}" for part in (across, up))
            self.note(
                f"With i and j the acceleration is ({one}i {'−' if up < 0 else '+'} {two.lstrip('-')}j) m/s². "
                "The answer is its size."
            )
            wanted = ["a", "F"] if self.wants_resultant() else ["a"]
            return ", ".join([f"{self.mass(0)} pushed", *said]), [*wanted, *keys]
        if self.asked("F") or self.wants_resultant():
            return ", ".join(["point pushed", *said]), ["F", *keys]
        raise self.refuse(
            "Ask for the acceleration, the resultant or the force that balances these.", example
        )

    def wants_resultant(self) -> bool:
        return self.has(r"\bresultant\b|\bnet force\b|\btotal force\b")

    def _aims(self, marks: list[str]) -> list[tuple[str, float | None]]:
        """Every force with its direction, in degrees anticlockwise from the right or the first force."""
        found: list[tuple[str, float | None]] = []
        relative = False
        apart = (
            r"<F\d+>|(?:,| and| while| whereas|, and) (?=(?:an?|another|the (?:second|third|other)|one) |"
            rf"(?:due |to the |towards? )*(?:{_FOUR}|left|right|up|down)\w* (?:with|by|at)\b)|;"
        )
        for mark in marks:
            before, after = self.around(mark)
            behind = cut(apart, after)[0]
            ahead = cut(rf"{apart}|:", before)[-1]
            way, turned = self._way_of(behind)
            if way is None:
                way, turned = self._way_of(ahead)
            relative = relative or turned
            found.append((mark, way))
        if relative and found and found[0][1] is None:
            found[0] = (found[0][0], 0.0)
        return found

    def _way_of(self, said: str) -> tuple[float | None, bool]:
        """The direction in a few words, and whether it is measured from the first force."""
        points = {"north": 90.0, "south": 270.0, "east": 0.0, "west": 180.0}
        towards = search(rf"<A(\d+)>,? (?:to the )?({_FOUR}) of (?:due )?({_FOUR})\b", said)
        if towards:
            size = self.quantity(f"<A{towards[1]}>").value
            if size is None:
                return None, False
            start, end = points[towards[3]], points[towards[2]]
            turn = 1.0 if (end - start) % 360 == 90 else -1.0
            return (start + turn * size) % 360, False
        between = search(rf"\b({_FOUR}|[ns]) ?<A(\d+)> ?({_FOUR}|[ew])\b", said)
        if between:
            full = {"n": "north", "s": "south", "e": "east", "w": "west"}
            size = self.quantity(f"<A{between[2]}>").value or 0.0
            start, end = (points[full.get(between[n], between[n])] for n in (1, 3))
            turn = 1.0 if (end - start) % 360 == 90 else -1.0
            return (start + turn * size) % 360, False
        bearing = search(r"\bbearing (?:of )?<A(\d+)>", said)
        if bearing:
            return (90.0 - (self.quantity(f"<A{bearing[1]}>").value or 0.0)) % 360, False
        corner = search(r"\b(north|south)-?\s?(east|west)", said)
        if corner:
            return {
                ("north", "east"): 45.0,
                ("north", "west"): 135.0,
                ("south", "west"): 225.0,
                ("south", "east"): 315.0,
            }[corner[1], corner[2]], False
        first = search(
            r"<A(\d+)> (?:[a-z]+ ){0,3}?(?:to|from|with) (?:the (?:direction of the )?(?:first|other|"
            r"<F\d+>)|it\b|this)",
            said,
        )
        if first:
            size = self.quantity(f"<A{first[1]}>").value
            return (None if size is None else size * (-1 if self._clockwise(said) else 1)), True
        if search(
            r"\b(?:right angles|perpendicular) to (?:the (?:first|other|<F\d+>)|it\b|this)", said
        ):
            return 90.0, True
        if search(r"\bopposite (?:direction )?to (?:the (?:first|<F\d+>)|it\b|this)", said):
            return 180.0, True
        axis = search(r"(\bnegative |(?<![\w])- ?)?\b([xy])[- ]?(?:axis|direction)", said)
        angle = search(r"<A(\d+)>", said)
        if angle:
            size = self.quantity(f"<A{angle[1]}>").value
            if size is None or not (
                self.table or axis or search(r"clockwise|\bhorizontal\b|\beast\b", said)
            ):
                return None, False
            down = self._clockwise(said) or search(r"\bbelow\b", said) is not None
            if axis and axis[2] == "y":
                start = 270.0 if axis[1] else 90.0
                return (start + (-size if down else size)) % 360, False
            start = 180.0 if axis and axis[1] else 0.0
            up = not down if start == 0 or self._turns(said) else down
            return (start + (size if up else -size)) % 360, False
        if axis:
            return {"x": 0.0, "y": 90.0}[axis[2]] + (180.0 if axis[1] else 0.0), False
        for word, value in (
            (r"\bnorth\w*", 90.0),
            (r"\bsouth\w*", 270.0),
            (r"\beast\w*", 0.0),
            (r"\bwest\w*", 180.0),
            (r"\b(?:to the right|rightwards?|right)\b(?! angle)", 0.0),
            (r"\b(?:to the left|leftwards?|left)\b", 180.0),
            (r"\b(?:vertically )?(?:upwards?|up)\b", 90.0),
            (r"\b(?:vertically )?(?:downwards?|down)\b", 270.0),
        ):
            if search(word, said):
                return value, False
        return None, False

    @staticmethod
    def _turns(said: str) -> bool:
        return search(r"clockwise", said) is not None

    @staticmethod
    def _clockwise(said: str) -> bool:
        return (
            search(
                r"(?<!anti)(?<!anti-)(?<!counter)(?<!counter-)(?<!anti )(?<!counter )\bclockwise",
                said,
            )
            is not None
        )

    def _forces_at_point(self) -> tuple[str, list[str]]:
        example = "point held, F1 = 6 N right, F2 = 8 N at 60°, P = ? N at ?"
        if self.marks("K"):
            raise self.refuse(
                "Forces in several directions on a rough floor are not supported.", example
            )
        aims, first_is_axis = self._sorted_aims(example)
        mass = self.things[0].mass if self.things else None
        weighed = mass is not None and mass.value is not None
        moving = weighed and self.asked("a") is not None
        resultant = self.has(
            r"\bresultant\b|\bnet force|\btotal force|\bcombined|\bsingle force"
        ) and not self.has(r"\bthird force\b|\bfourth force\b")
        still = self.has(
            r"\bequilibrium|\bequilibrant|\bbalanc|(?<!initially )(?<!is initially )\bat rest\b|"
            r"\bstationary|\bstays? still|"
            r"\b(?:third|fourth|another|extra|additional) (?:horizontal )?(?:force|string|rope|cord)\b|"
            r"\b(?:does|do) not (?:move|accelerate)|\bzero\b"
        )
        unknown = [mark for mark, _ in aims if self.quantity(mark).value is None]
        known = [(mark, way) for mark, way in aims if mark not in unknown]
        missing = [mark for mark, way in known if way is None]
        if missing:
            raise self.refuse(
                f"Say in which direction the {self.quantity(missing[0]).shown} force acts, or give the angle "
                "between the forces.",
                example,
            )
        if not (moving or resultant or still or self.asked("F")):
            raise self.refuse(
                "Say whether these forces balance, or ask for their resultant.", example
            )
        said = []
        across = up = 0.0
        for n, (mark, way) in enumerate(known, start=1):
            assert way is not None
            size = self.use(mark, "force")
            value = self.quantity(mark).value or 0.0
            across += value * math.cos(math.radians(way))
            up += value * math.sin(math.radians(way))
            said.append(
                f"F{n} = {size} {_FIXED.get(way % 360, f'at {exact(round(way % 360, 8))}°')}"
            )
        axis = first_is_axis
        where = "the right" if first_is_axis else "the first force"
        if self.has(_COMPASS):
            where = "east"
        elif self.has(_AXIS):
            where = "the positive x-axis"
        directed = self.asked("θ", "between") is not None or any(
            search(r"\bdirections?\b|\bwhich way\b", sentence) for sentence in self.sentences[-2:]
        )
        self.note("The forces are drawn as seen from above, so the weight does not appear.")
        if moving or resultant and not still or not still and self.asked("F"):
            head = f"{self.mass(0)} pushed" if weighed else "point pushed"
            total = math.hypot(across, up)
            if total < 1e-9 * max(1.0, abs(across) + abs(up)):
                raise self.refuse("These forces balance, so there is no resultant.", example)
            if directed:
                self._tell_direction("The resultant", across, up, where)
            keys = [key for key in self.finds() if key in ("a", "F", "between")]
            if self.asked("?resultant force"):
                keys.append("F")
            if not keys:
                keys = ["F"]
            theta = self.asked("θ", "between")
            to_force = theta is not None and search(
                r"<F\d+>|\b(?:first|second|each) (?:force|one)", theta.words
            )
            if directed and to_force and not axis:
                keys = [key for key in keys if key != "θ"] + ["between"]
            elif directed and "between" not in keys:
                keys.append("θ")
            return ", ".join([head, *said]), list(dict.fromkeys(keys))
        if unknown:
            for mark, way in aims:
                if mark in unknown:
                    if way is None:
                        raise self.refuse("Give the direction of the unknown force.", example)
                    self.use(mark, "force to find")
                    letter = self.quantity(mark).letter[:1]
                    name = (
                        letter
                        if letter in ("P", "Q", "X", "T") and len(unknown) == 1
                        else f"F{len(said) + 1}"
                    )
                    said.append(f"{name} = ? N {_FIXED.get(way % 360, f'at {exact(way % 360)}°')}")
            if len(unknown) == 1:
                raise self.refuse(
                    "Three forces that balance settle two unknown values. Leave one more out.",
                    example,
                )
            return ", ".join(["point held", *said]), ["F"]
        said.append("P = ? N at ?")
        if directed:
            self._tell_direction("The force P", -across, -up, where)
        keys = ["F"]
        if directed:
            keys.append("between" if not (self.has(_AXIS) or self.has(_COMPASS)) else "θ")
        return ", ".join(["point held", *said]), keys

    def _tell_direction(self, what: str, across: float, up: float, where: str) -> None:
        way = math.degrees(math.atan2(up, across)) % 360
        self.note(f"{what} points {way:.4g}° anticlockwise from {where}.")

    def _sorted_aims(self, example: str) -> tuple[list[tuple[str, float | None]], bool]:
        """The forces with their directions; equal forces are repeated."""
        marks = [
            m for m in self.marks("F") if self.force_role(m) in ("applied", "tension", "resistance")
        ]
        aims = self._aims(marks)
        kept: list[tuple[str, float | None]] = []
        for mark, way in aims:
            value = self.quantity(mark).value
            twin = any(
                value is not None and self.quantity(m).value == value and way in (None, other)
                for m, other in kept
            )
            if twin and (
                way is None
                or not search(r"\b(?:another|second|also|other)\b", self.sentence_of(mark))
            ):
                self.use(mark, "force")
                continue
            kept.append((mark, way))
        if len(kept) > 2:
            # "Forces of 6 N, 8 N and P newtons balance": P is the one to find.
            for mark, way in list(kept):
                if way is None and self.quantity(mark).value is None:
                    self.use(mark, "force to find")
                    kept.remove((mark, way))
        several = self.find(_EQUAL)
        if len(kept) == 1 and several:
            kept = kept * COUNTS[several[1]]
        open_ones = [n for n, (_, way) in enumerate(kept) if way is None]
        angles = [
            a
            for a in self.numbered("A")
            if not search(r"\bangle between <A\d+> and $|\band $", self.around(a)[0][-24:])
            and not match_start(r" and <A", self.around(a)[1])
        ]
        between = [
            a
            for a in angles
            if search(
                r"angle between [^.<]*(?:<F\d+>[^.<]*){0,2}$|\bangle (?:of |is )*$",
                self.around(a)[0],
            )
            or match_start(
                r" (?:apart|between|to (?:each|one) (?:other|another))", self.around(a)[1]
            )
        ]
        square = self.has(r"\bright angles?\b|\bperpendicular\b")
        if (
            len(kept) == 2
            and len(open_ones) == 2
            and (len(set(between)) == 1 or square and not angles)
        ):
            turn = self.quantity(between[0]).value if between else 90.0
            kept = [(kept[0][0], 0.0), (kept[1][0], turn)]
            open_ones = []
            axis = False
        else:
            axis = bool(self.has(_AXIS) or self.has(_COMPASS))
        for mark in self.marks("A"):
            self.use(mark, "direction of a force")
        if len(kept) < 2:
            raise self.refuse(
                "Give at least two forces with their directions.",
                example,
            )
        return kept, axis
