"""Blocks joined by ropes, rods, contact or over pulleys."""

from __future__ import annotations

from dataclasses import replace

from mechanicscanvas.domain.problem import ProblemError
from mechanicscanvas.formatting import exact

from .notation import parse
from .reading_requests import SLOPE, SURFACE, Ask, QuestionError
from .reading_scene import (
    AT_REST,
    ENGINES,
    MOTION_EXAMPLE,
    MOVES,
    PULLEY_EXAMPLE,
    REMOVED,
    SLIP,
    Motion,
    Row,
    Scene,
)
from .words import (
    ONE,
    PEOPLE,
    ROD_WORDS,
    STRING,
    Quantity,
    cut,
    every,
    listed,
    match_start,
    search,
    swap,
)


class Rows(Scene):
    """Reads blocks in a row."""

    # ----- Blocks in a row ----------------------------------------------------------------------------

    def block(self, row: Row, *, mass_unknown: bool = False, friction_unknown: bool = False) -> str:
        """One block of a row in the exact notation."""
        where = {
            "floor": "on floor",
            "slope": f"on slope {row.angle}",
            "hanging": "hanging",
            "wall": "on wall",
        }[row.place]
        return ", ".join(
            [
                f"{self.head(row.index, mass_unknown)} {where}",
                *self.friction_text(row, friction_unknown),
                *row.said,
            ]
        )

    def _places(self, rows: list[Row], *, hang: bool = False) -> None:
        """Where every block is, from the words next to its mentions."""
        slopes = self.slope_angles()
        by_index = {row.index: row for row in rows}

        def owners(before: str, after: str, kind: str, ahead: str) -> list[int]:
            """The bodies a phrase speaks about: right after it, or the last ones before it."""
            following = match_start(r"(?: [a-z]+){0,2} ?<B(\d)>", after)
            if direct := match_start(r" (?:an? |the )?<B(\d)>", after):
                return [int(direct[1])]  # "supports a hanging block"
            if (
                kind == "hanging"
                and (turned := match_start(r"(?: there)? (?:an? |the |another )?<B(\d)>", ahead))
                and search(
                    r"\b(?:ends?|sides?|which|there|and|over|pulley|it|cord|string|rope|thread|"
                    r"cable|below)(?: is| are)? $",
                    before,
                )
            ):
                return [int(turned[1])]  # "from the cord hangs a weight"
            clause = cut(r"[;]", before)[-1]
            group = search(r"((?:<B[\d*]>(?:, and |, | and )?)+)[^<]*$", clause)
            if group is None:
                words = (
                    r"of|at|an?|angle|inclined|inclination|sloping|which|that|makes?|is|are|with|the|horizontal|to|"
                    r"smooth|rough|lies|lie|rests?|stands?|sits?|there|we|places?|placed|puts?|has|base|its|and|"
                    r"situated|located|horizon|slope|plane|incline"
                )
                late = match_start(rf"(?:[ ,]|(?:{words})\b|<A\d+>)*<B(\d)>", after)
                late = following or late
                return [int(late[1])] if late else []
            named = [int(n) for n in listed(r"<B(\d)>", group[1].split("<B*>")[-1])]
            if not named:
                return list(by_index)
            return (
                named
                if match_start(
                    r"[^<]*\b(?:are|lie|rest|hang|sit|slide|move|both|on)\b",
                    clause[group.end(1) :] + " on",
                )
                and len(named) > 1
                else named[-1:]
            )

        kinds = (
            (
                "hanging",
                r"\b(?:hangs?|hanging|hung|suspended|dangl\w+|falls?|descends|vertically below)\b",
            ),
            (
                "floor",
                rf"\b(?:on|upon|along|across|over|onto|and) (?:an? |the |its |another "
                rf")?(?:(?!inclined|sloping)[a-z-]+ ){{0,3}}?"
                rf"(?:horizontal plane|horizontal {SLOPE}|{SURFACE})\b(?! plane "
                rf"inclined| surface inclined| inclined)",
            ),
            (
                "slope",
                rf"\b(?:on|upon|up|down|along|onto|and) (?:an? |the |its |another |one |<B\*> "
                rf")?(?:(?!horizontal|level)(?:[a-z-]+|<A\d+>) ){{0,4}}?{SLOPE}(?:s|\b)",
            ),
        )
        claims: dict[int, list[tuple[str, str]]] = {row.index: [] for row in rows}
        for sentence in self.sentences:
            for kind, pattern in kinds:
                for match in every(pattern, sentence):
                    if kind == "floor" and search(
                        r"\b(?:above|below|hits?|reach\w*|strikes?|edge of|end of|from|"
                        r"corner of) (?:the )?$",
                        sentence[: match.start()],
                    ):
                        continue
                    if kind == "floor" and search(
                        r"\b(?:edge|end|side|corner|top) of\b|\bpulleys?\b|\bpeg\b", match[0]
                    ):
                        continue
                    if kind == "hanging" and match[0].startswith(("fall", "descend")):
                        continue
                    if (
                        search(r"(?:force|effort|exert\w*)[^<]{0,12}$", sentence[: match.start()])
                        and kind == "slope"
                    ):
                        continue
                    behind = sentence[match.end() :]
                    if match[0] not in ("hanging", "suspended", "dangling"):
                        behind = swap(r"^ (?=(?:an? |the )?<B)", ", ", behind)
                    ahead = sentence[match.end() :]
                    for n in owners(sentence[: match.start()], behind, kind, ahead):
                        if n in claims:
                            claims[n].append((kind, sentence))
        for row in rows:
            if self.things[row.index].tags & {"hanging", "suspended", "dangling"}:
                claims[row.index].append(("hanging", ""))
            kinds_found = list(dict.fromkeys(kind for kind, _ in claims[row.index]))
            if "slope" in kinds_found and not slopes:
                kinds_found = [("floor" if kind == "slope" else kind) for kind in kinds_found]
            if len(set(kinds_found)) > 1:
                first = kinds_found[0]
                start = any(
                    kind == "floor"
                    and search(r"\binitial|\bat first\b|\bstarts?\b|\bheld\b", sentence)
                    for kind, sentence in claims[row.index]
                )
                if (
                    set(kinds_found) == {"hanging", "floor"}
                    and start
                    and self.has(r"\babove (?:the )?")
                ):
                    # One hangs just above the floor and the other starts on it.
                    kinds_found = ["hanging"]
                    first = "hanging"
                if "hanging" in kinds_found and len(kinds_found) == 2:
                    raise self.refuse(
                        f"It is not clear where {self.name(row.index)} is.", PULLEY_EXAMPLE
                    )
                kinds_found = [first] if first == "slope" else ["slope"] if slopes else [first]
            row.place = kinds_found[0] if kinds_found else ""
        if hang:
            for row in rows:
                if not row.place:
                    row.place = "hanging"
                    if self.has(rf"\b(?:{SURFACE})\b"):
                        self.note(f"{self.name(row.index).capitalize()} was taken as hanging.")
        self._angles(rows, slopes)

    def _angles(self, rows: list[Row], slopes: list[str]) -> None:
        on_slope = [row for row in rows if row.place == "slope"]
        if not on_slope:
            if slopes and any(row.place == "floor" for row in rows):
                raise self.refuse(
                    "There is the angle of a slope here, but no block was found on it.",
                    PULLEY_EXAMPLE,
                )
            return
        if not slopes:
            raise self.refuse("Give the angle of the slope.", PULLEY_EXAMPLE)
        if len(slopes) == 1:
            for row in on_slope:
                row.angle = self.use(slopes[0], "angle of the slope")
            return
        if len(slopes) != len(on_slope):
            raise self.refuse("There are more slope angles than blocks on slopes.", PULLEY_EXAMPLE)
        # Each angle goes with the block named nearest before it, or in the order of the lists.
        nearest = []
        for mark in slopes:
            before, _ = self.around(mark)
            named = listed(r"<B(\d)>", cut(r"<A\d+>", before)[-1])
            nearest.append(int(named[-1]) if named else -1)
        in_order = (
            "respectively" in self.sentence_of(slopes[0])
            or -1 in nearest
            or len(set(nearest)) < len(nearest)
        )
        for n, mark in enumerate(slopes):
            index = on_slope[n].index if in_order else nearest[n]
            under = next((r for r in on_slope if r.index == index), None)
            if under is None:
                raise self.refuse("It is not clear which slope has which angle.", PULLEY_EXAMPLE)
            under.angle = self.use(mark, f"slope under {self.name(index)}")
        if in_order:
            self.note("The angles were given to the blocks in the order they are listed.")

    def _parted(self) -> tuple[str, list[str]] | None:
        """``The trailer comes loose``: from then on every body moves on its own."""
        broken = search(REMOVED, self.text)
        if (
            broken is None
            or len(self.things) != 2
            or search(r"force|push|pull|engine|power|<F", broken[0])
            or not self.after_removal()
        ):
            return None
        names = [
            int(mark[2]) for ask in self.asks for mark in ask.marks if match_start(r"<B\d>", mark)
        ]
        if len(set(names)) != 1:
            raise self.refuse(
                "After the joint breaks the two move separately. Ask about one of them at a time."
            )
        rows = [Row(n) for n in range(2)]
        over = self.has(r"\bpulley")
        self._places(rows)
        row = rows[names[0]]
        row.place = row.place or next((r.place for r in rows if r.place), "floor")
        if row.place == "slope" and not row.angle:
            row.angle = next((r.angle for r in rows if r.angle), "")
        self.frictions(rows)
        self._row_forces(rows)
        self.removed = True
        found = self.motion()
        for quantity in (self.things[1 - row.index].mass,):
            if quantity is not None:
                self.mass(1 - row.index)
        for other in rows:
            other.said = other.said if other is row else []
        if row.place != "hanging":
            self.assume_smooth([row])
        driven = any(said[:1] in "FPQX" for said in row.said)
        speed = found.start if found.start not in ("", "0") else found.end
        speed = "" if speed == "0" else speed
        way = {"floor": "right", "slope": "up", "hanging": "up"}[row.place]
        if row.place != "floor":
            way = self._heading(row.place, self.text) or ("" if over else way)
        moves = self.asked("s", "t", "v", "height") is not None
        if speed and way:
            row.said.append(f"v = {self.use(speed, 'speed when they come apart')} {way}")
        elif moves or not driven and row.place == "slope":
            raise self.refuse(
                "Give the speed at the moment they come apart, and the way they move.",
                f"{self.block(row)}, v = 5 m/s {way or 'up'}",
            )
        elif not driven and row.place == "floor":
            row.said.append("v = 5 m/s right")
            self.note(
                "The speed when they come apart is not given, so 5 m/s was put in. It does not change "
                "the acceleration."
            )
        self.note("They have come apart, so the joint pulls no longer.")
        after = ""
        if self.asked("v", "s") and found.time:
            after = f"; after {self.use(found.time, 'time')}"
        elif self.asked("v", "t") and found.distance:
            after = f"; after {self.use(found.distance, 'distance')}"
        return self.block(row) + after, self.finds()

    def row(self) -> tuple[str, list[str]] | None:
        parted = self._parted()
        if parted is not None:
            return parted
        if len(self.things) < 2:
            if self.has(r"\bpulley\b") and self.things:
                return self._over_pulley_alone()
            return None
        if self.has(r"\bpulleys?\b|\bpeg\b|\batwood"):
            return self._pulleys()
        tagged = any(thing.tags & {"hanging", "suspended"} for thing in self.things)
        if (
            len(self.things) == 2
            and (tagged or self.has(r"\bhang(?:s|ing)\b"))
            and self._one_hangs()
        ):
            self.note("The rope was taken as going over a pulley to the block that hangs.")
            return self._pulleys()
        return self._line()

    def _over_pulley_alone(self) -> tuple[str, list[str]] | None:
        """One block pulled by hand over a fixed pulley: the pulley only turns the rope."""
        if self.has(r"\b(?:rais\w+|lift\w*|hoist\w*|pull(?:s|ed|ing)?|haul\w*)\b") and not self.has(
            r"\bsecond (?:block|mass)|\btwo\b"
        ):
            self.note("The fixed pulley only changes the direction of the rope.")
            return None
        raise self.refuse(
            "Give the masses of both things that hang on the rope over the pulley.", PULLEY_EXAMPLE
        )

    # Pulleys.

    def _pulleys(self) -> tuple[str, list[str]]:
        rows = [Row(n) for n in range(len(self.things))]
        if self.has(r"\bpeg\b") and not self.has(r"\bpulley"):
            self.note("The smooth peg was read as a pulley.")
        if any(self.things[row.index].noun in PEOPLE for row in rows) and self.has(r"\bclimb"):
            raise self.refuse("Climbing a rope is not supported.", PULLEY_EXAMPLE)
        if not self._two_faces(rows):
            self._places(rows)
        bare = [row for row in rows if not row.place]
        if len(bare) == len(rows) and (
            len(rows) > 2
            or self.slope_angles()
            or self.has(rf"\bon (?:an? |the )(?:[a-z]+ )?(?:{SURFACE}|{SLOPE})\b")
        ):
            raise self.refuse(
                "Say where each block is: on the table, on the slope or hanging.",
                PULLEY_EXAMPLE,
            )
        rolls = False
        for row in bare:
            wheels = self.things[row.index].noun in (
                "cart", "trolley", "glider", "car", "truck", "wagon", "buggy", "sled", "sledge",
            )  # fmt: skip
            if wheels and len(rows) == 2 and len(bare) == 1:
                row.place, rolls = "floor", True
                self.note(
                    f"{self.name(row.index).capitalize()} was taken as running on a level track."
                )
                continue
            if (
                len(bare) == 1
                and len(rows) == 2
                and rows[1 - row.index].place == "hanging"
                and self.has(
                    r"\ba hanging\b|\bfrictionless\b(?! (?:[a-z]+ )?pulley)|\bslid|\bsurface\b|"
                    r"\bfriction\b(?!less)"
                )
                and not self.has(
                    r"\b(?:both|either|each|other|opposite) (?:side|end)s?\b|\bboth\b[^.]{0,20}\bhang|\batwood"
                )
            ):
                raise self.refuse(
                    f"Say where {self.name(row.index)} is: on a table, on a slope or hanging too.",
                    PULLEY_EXAMPLE,
                )
            row.place = "hanging"
            if len(bare) < len(rows):
                self.note(
                    f"{self.name(row.index).capitalize()} was taken as hanging from the rope."
                )
        if self.has(r"\babove (?:the )?(?:floor|ground)\b") and not self.has(
            r"\b(?:table|table-?top|bench|desk|surface|counter|shelf|track|horizontal)\b"
        ):
            # One of them stands on the ground at the start, below the pulley: it hangs too.
            for row in rows:
                if row.place == "floor":
                    row.place = "hanging"
        holder = next(
            (r for r in rows if r.place == "floor" and self.things[r.index].noun in PEOPLE), None
        )
        if holder is not None:
            load = next(r for r in rows if r is not holder)
            raise self.refuse(
                f"{self.name(holder.index).capitalize()} holds the rope and does not slide along. "
                "Take what hangs on the rope by itself: the pull F is the tension.",
                f"{self.mass(load.index)} hanging, F = ? N up, at rest",
            )
        standing = [row for row in rows if row.place == "floor"]
        if (
            len(rows) == 2
            and standing
            and not rolls
            and not self.has(
                r"\b(?:table|table-?top|bench|desk|counter|shelf|track|platform|ledge|ice|horizontal|level|"
                r"horizontally|edge|rough|smooth|frictionless|surface|coefficient|slides?)\b"
            )
        ):
            raise self.refuse(
                "Say whether the rope runs level from the block on the floor to the pulley, or "
                "straight up from it.",
                PULLEY_EXAMPLE,
            )
        order = self._pulley_order(rows)
        self.frictions(rows)
        self._row_forces(rows)
        links = []
        middle = [n for n in range(1, len(order) - 1)]
        for n, (one, two) in enumerate(zip(order, order[1:], strict=False)):
            same = one.place == two.place and one.angle == two.angle
            together = (
                same and one.place != "hanging" and not (one.place == "slope" and len(order) == 2)
            )
            if one.place == two.place == "hanging" and middle and self._joined_below(one, two):
                together = True
            links.append("rope" if together else "rope over pulley")
            del n
        if links.count("rope over pulley") == 0:
            raise self.refuse("Say how the rope goes over the pulley.", PULLEY_EXAMPLE)
        self._nothing_tied()
        return self._finish_row(order, links)

    def _nothing_tied(self) -> None:
        """A rope or spring that ties one of several blocks to a wall would change everything."""
        if self.has(
            r"<B\d>[^.;<]{0,30}\b(?:tied|attached|fixed|fastened|joined|connected|"
            r"anchored)\b[^.;<]{0,20} to (?:an? |the )"
            r"(?:wall|ground|floor|post|peg)\b|"
            r"\b(?:joins|connects|ties|holds) <B\d> to (?:an? |the )(?:wall|ground|floor|ceiling|post|peg)\b"
        ):
            raise self.refuse(
                "One of the blocks is tied to a wall or the floor as well. Write this one in the exact "
                "notation.",
                "wall — rope — 4 kg on floor — rope over pulley — 3 kg hanging",
            )

    def _one_hangs(self) -> bool:
        """``A box on a table is connected to a hanging box``: no pulley is mentioned."""
        rows = [Row(n) for n in range(2)]
        used, notes = dict(self.used), list(self.notes)
        try:
            self._places(rows)
            return sorted(row.place for row in rows)[0] in ("floor", "hanging") and (
                sum(row.place == "hanging" for row in rows) == 1 and all(row.place for row in rows)
            )
        except QuestionError:
            return False
        finally:
            self.used, self.notes = used, notes

    def _two_faces(self, rows: list[Row]) -> bool:
        """A wedge or roof with a block on each side: every side has its own angle."""
        slopes = self.slope_angles()
        if len(rows) != 2 or len(slopes) != 2:
            return False
        faces = r"(?:faces?|sides?|slopes?|planes?|inclines?|ramps?|surfaces?|half)"
        words = r"left|right|first|second|other|one|steeper|shallower|gentler"
        sides: dict[str, str] = {}
        for match in every(
            rf"\b({words})(?:-hand)?(?: (?:sloping|inclined|smooth|rough))?(?: {faces})?"
            r"(?: (?!and\b|the other)[a-z]+){0,8}? (<A\d+>)",
            self.text,
        ):
            sides.setdefault(match[1], match[2])
        values = [self.quantity(mark).value for mark in slopes]
        if None not in values and values[0] != values[1]:
            steep = slopes[0] if (values[0] or 0) > (values[1] or 0) else slopes[1]
            sides["steeper"] = steep
            sides["shallower"] = sides["gentler"] = next(m for m in slopes if m != steep)
        own: dict[int, str] = {}
        for match in every(
            rf"<B(\d)>(?: (?!and\b)[a-z]+,?){{0,8}}? (?:on|up|down|along) (?:the |a |an )?"
            rf"(?:(?:[a-z]+ )?{faces} (?:(?:which|that) is )?(?:inclined |sloping |tilted )?(?:at )?"
            rf"(?:an angle of )?(<A\d+>)|(?:({words})(?:-hand)?|(?:[a-z]+ )?(<A\d+>))(?: (?:sloping|"
            rf"inclined|smooth|rough))? {faces})",
            self.text,
        ):
            mark = match[2] or match[4] or sides.get(match[3], "")
            if mark:
                own.setdefault(int(match[1]), mark)
        angle = {n: self.quantity(mark).shown for n, mark in own.items()}
        shown = [self.quantity(mark).shown for mark in slopes]
        if len(own) == 1:
            other = next(row.index for row in rows if row.index not in own)
            left = [mark for mark in slopes if self.quantity(mark).shown not in angle.values()]
            if len(left) != 1:
                return False
            own[other] = left[0]
            angle[other] = self.quantity(left[0]).shown
        if len(own) != 2 or sorted(angle.values()) != sorted(shown):
            return False
        for row in rows:
            row.place = "slope"
            row.angle = self.use(own[row.index], f"slope under {self.name(row.index)}")
        for mark in slopes:
            self.use(mark, "angle of a slope")
        return True

    def _told_chain(self, rows: list[Row]) -> list[Row]:
        """``One rope joins A to B and another joins B to C``: the order of three bodies."""
        verb = r"(?:join|connect|link|tie|attach|coupl|fasten)\w*"
        pairs: list[tuple[int, int]] = []
        for sentence in self.sentences:
            for match in every(
                rf"<B(\d)>[^.;<]{{0,40}}\b{verb} (?:[a-z]+ ){{0,6}}?(?:to|with) <B(\d)>", sentence
            ):
                pairs.append((int(match[1]), int(match[2])))
            for match in every(
                rf"\b{verb} <B(\d)> (?:to|with|and) <B(\d)>(?:,? and <B(\d)> (?:to|with) <B(\d)>)?",
                sentence,
            ):
                pairs.append((int(match[1]), int(match[2])))
                if match[3]:
                    pairs.append((int(match[3]), int(match[4])))
            for match in every(
                r"<B(\d)>[^.;<]{0,20}\b(?:hang\w*|hung|suspended) (?:directly |vertically )?(?:from|"
                r"below|under|beneath) "
                r"<B(\d)>",
                sentence,
            ):
                pairs.append((int(match[1]), int(match[2])))
            for match in every(
                rf"<B(\d)> and <B(\d)>[^.;<]{{0,60}}\b(?:are |is )?{verb} (?:together )?by",
                sentence,
            ):
                pairs.append((int(match[1]), int(match[2])))
        links = {frozenset(pair) for pair in pairs if pair[0] != pair[1]}
        if len(rows) != 3 or len(links) != 2:
            return []
        middle = frozenset.intersection(*links)
        ends = sorted(frozenset.union(*links) - middle)
        by_index = {row.index: row for row in rows}
        if len(middle) != 1 or len(ends) != 2:
            return []
        order = [by_index[ends[0]], by_index[next(iter(middle))], by_index[ends[1]]]
        # The drawing has the pulley to the right of a table.
        if (
            order[0].place == "hanging"
            and order[1].place != "hanging"
            and order[2].place != "hanging"
        ):
            order.reverse()
        return order

    def _joined_below(self, one: Row, two: Row) -> bool:
        if self.has(
            rf"<B(?:{one.index}|{two.index})>[^.;<]{{0,20}}\b(?:hang\w*|hung|suspended) (?:directly |"
            rf"vertically )?"
            rf"(?:from|below|under|beneath) <B(?:{one.index}|{two.index})>"
        ):
            return True
        pair = rf"<B{one.index}>[^.]{{0,90}}<B{two.index}>|<B{two.index}>[^.]{{0,90}}<B{one.index}>"
        return any(
            search(pair, s) and search(r"\b(?:below|beneath|under|underneath)\b", s)
            for s in self.sentences
        )

    def _pulley_order(self, rows: list[Row]) -> list[Row]:
        hanging = [row for row in rows if row.place == "hanging"]
        ground = [row for row in rows if row.place != "hanging"]
        if len(rows) == 2:
            return [*ground, *hanging] if len(ground) == 1 else rows
        if len(rows) > 3:
            raise self.refuse(
                "Up to three blocks can be read from words. Write more of them in the "
                "exact notation.",
                PULLEY_EXAMPLE,
            )
        told = self._told_chain(rows)
        if told:
            return told
        if len(ground) == 1 and len(hanging) == 2:
            below = self._joined_below(hanging[0], hanging[1])
            if below:
                return [ground[0], *self._chain(ground[0], hanging)]
            left = [r for r in hanging if search(rf"<B{r.index}>[^<]{{0,50}}\bleft\b", self.text)]
            right = [r for r in hanging if search(rf"<B{r.index}>[^<]{{0,50}}\bright\b", self.text)]
            if not (
                left
                or right
                or self.has(
                    r"\bpulleys\b|\beither side|\beach (?:side|end)|\b(?:other|opposite|both) "
                    r"sides?\b|\b(?:another|a second) (?:string|rope|cord|cable)|\bopposite (?:sides|"
                    r"ends)|\btwo pulleys"
                )
            ):
                raise self.refuse("Say how the three blocks are joined.", PULLEY_EXAMPLE)
            if len(left) == 1:
                hanging.sort(key=lambda r: r is not left[0])
            elif len(right) == 1:
                hanging.sort(key=lambda r: r is right[0])
            return [hanging[0], ground[0], hanging[1]]
        if len(ground) == 2 and len(hanging) == 1:
            return [*reversed(self._chain(hanging[0], ground)), hanging[0]]
        if len(hanging) == 3:
            joined = [
                (a, b)
                for a in hanging
                for b in hanging
                if a.index < b.index and self._joined_below(a, b)
            ]
            if len(joined) == 1:
                a, b = joined[0]
                other = next(r for r in hanging if r is not a and r is not b)
                upper = self._chain(other, [a, b])
                return [other, *upper]
        raise self.refuse(
            "Say how the three blocks are joined and where each one is.", PULLEY_EXAMPLE
        )

    def _chain(self, end: Row, others: list[Row]) -> list[Row]:
        """The two others in the order they come after ``end`` along the rope."""
        first, second = others
        joins = []
        for sentence in self.sentences:
            for part in cut(r"[;,]? (?=and <B\d> (?:is|are))|; ", sentence):
                for match in every(
                    r"<B(\d)>(?=[^.]{0,30}(?:connect|attach|join|tied|link|over|pass|"
                    r"below|beneath|hang)[^.]*?<B(\d)>)",
                    part,
                ):
                    joins.append({int(match[1]), int(match[2])})
        near = [row for row in others if {end.index, row.index} in joins]
        alike = {
            (m.shown if (m := self.things[r.index].mass) else "", r.place, r.angle) for r in others
        }
        if len(alike) == 1 and len(near) != 1 and first.place != "hanging":
            return others  # They are the same, so their order makes no difference.
        if len(near) == 1:
            return [near[0], second if near[0] is first else first]
        if self.has(r"\bin that order|\bin (?:a |this )?(?:line|order)\b") and end.index in (0, 2):
            ordered = sorted(others, key=lambda r: abs(r.index - end.index))
            return ordered
        raise self.refuse(
            "Say which block is joined to which.",
            "2 kg on floor — rope — 4 kg on floor — rope over pulley — 5 kg hanging",
        )

    # In a line without a pulley.

    def _line(self) -> tuple[str, list[str]]:
        example = "2 kg on floor — rope — 3 kg on floor, F = 20 N right"
        rows = [Row(n) for n in range(len(self.things))]
        self._nothing_tied()
        if any(
            search(
                r"\bfriction[^.<]* between <B(\d)> and <B(\d)>(?!,? and\b)", self.sentence_of(mark)
            )
            for mark in self.marks("K")
        ):
            raise self.refuse(
                "There is friction between the two bodies: say which one lies on top of the other.",
                "2 kg on top of 6 kg, μ = 0.4 between, F = 20 N on bottom",
            )
        link = self._link(example)
        slopes = self.slope_angles()
        hanging = self.has(
            r"\bhang\w*|\bsuspended\b|\bvertical(?:ly)?\b|\bceiling\b|\bcrane\b|\bone "
            r"below|\bbelow the other|\braised\b|\blift(?:s|ed|ing)?\b|\bhelicopter\b|\bhoist"
        ) and not self.has(rf"\b(?:on|along|across) (?:an? |the )?(?:[a-z]+ ){{0,3}}?{SURFACE}\b")
        if slopes and self.has(rf"\b{SLOPE}|inclin"):
            if len(slopes) > 1:
                raise self.refuse(
                    "Blocks on two different slopes need a pulley between them.", PULLEY_EXAMPLE
                )
            for row in rows:
                row.place, row.angle = "slope", self.use(slopes[0], "angle of the slope")
        elif hanging and link == "rope":
            for row in rows:
                row.place = "hanging"
        else:
            if not self.has(rf"\b{SURFACE}\b") and link != "rod":
                level = (
                    self.has(r"\bhorizontal(?:ly)?\b")
                    or self.marks("K")
                    or any(r.said for r in rows)
                )
                sledges = any(
                    t.noun
                    in ("sled", "sledge", "toboggan", "cart", "trolley", "barge", "raft", *ENGINES)
                    for t in self.things
                ) or self.has(r"\b(?:motor|speed|tug|tow|rowing )?boats?\b|\btractor\b")
                told = self.marks("F") or self.marks("C") or self.marks("V")
                if link == "rope" and not (level or sledges and told):
                    raise self.refuse(
                        "Say where the blocks are: on a level floor, on a slope or hanging.",
                        example,
                    )
                self.note("The blocks were taken as being on a level floor.")
            for row in rows:
                row.place = "floor"
        self.frictions(rows)
        self._row_forces(rows)
        order = self._line_order(rows, link, example)
        links = [link] * (len(rows) - 1)
        return self._finish_row(order, links)

    def _link(self, example: str) -> str:
        if self.has(r"\bspring\b"):
            raise self.refuse("Springs between blocks are not supported.", example)
        touching = self.has(
            r"\bin contact\b|\btouch\w*|\bside by side\b|\badjacent\b|\bagainst <B|"
            r"\bagainst each other|\bnext to (?:<B|each)|"
            r"\bpushes <B\d>|\bbetween <B\d> and <B\d>|\bcontact force|\bpushed together|"
            r"\bexerts? on <B|\bcontact\b|exerts on the other|\bbehind\b"
        )
        rope = self.has(rf"\b(?:{STRING})\b|\btied together\b|\btied to <B")
        rod = (
            self.has(rf"\b(?:{ROD_WORDS})\b")
            or any(
                thing.noun in ("trailer", "caravan", "carriage", "wagon", "coach")
                for thing in self.things
            )
            and (not rope or self.has(r"\btow|\bpull|\bcoupl|\bengine"))
            or any(thing.noun in ENGINES for thing in self.things)
            and self.has(r"<B\d> [^.<]{0,30}(?:tow|pull|haul|draw)\w* [^.<]{0,20}<B[\d*]>|\bcoupl")
            or self.has(r"\bcoupled\b|\btrain (?:has|of|with|consists|is made|pulls)\b")
        )
        if rod and not (
            rope
            and self.has(
                rf"\b(?:connected|joined|attached|tied|by|with|using) (?:by |with |using |"
                rf"to [^.]{{0,20}}by )?(?:an? )?{STRING}"
            )
        ):
            return "rod"
        if rope and not (
            touching
            and self.has(r"\bin contact\b|\btouching\b")
            and not self.has(r"\b(?:connected|joined|tied|linked|attached)")
        ):
            return "rope"
        if touching or self.has(r"\bforces? between <B\*>") and self.has(r"\bpush"):
            return "touching"
        raise self.refuse(
            "Say how the blocks are joined: by a rope, a rod, or touching each other.", example
        )

    def _line_order(self, rows: list[Row], link: str, example: str) -> list[Row]:
        """From left to right (or from the bottom up), so that ropes are pulled tight."""
        order = list(rows)
        if len(rows) > 2 and rows[0].place != "hanging":
            order = self._neighbours(rows, example)
        if rows[0].place == "hanging":
            return self._hanging_order(
                list(rows), "ceiling — rope — 3 kg hanging — rope — 2 kg hanging"
            )
        pulled = [
            row
            for row in order
            if any(match_start(r"[FPQX] = .* (?:right|up)", said) for said in row.said)
        ]
        engines = [row for row in order if any(said.startswith("braking") for said in row.said)]
        end = search(
            r"\bwith <B(\d)> (?:is |being )?(?:at the (top|bottom|front|back|left|right)|on the (left|"
            r"right))\b",
            self.text,
        )
        if end and len(pulled) < 2 and (rows[0].place == "slope") == (end[2] in ("top", "bottom")):
            last = (end[2] or end[3]) in ("top", "front", "right")
            place = order.index(rows[int(end[1])])
            if place in (0, len(order) - 1):
                self.front_known = self.front_known or end[2] in ("top", "front")
                if (place == len(order) - 1) != last:
                    order.reverse()
                return order
        if (
            len(rows) == 2
            and rows[0].place == "slope"
            and (low := self._lower_one(rows)) is not None
        ):
            return [rows[low], rows[1 - low]]
        above = search(
            r"<B(\d)>[^.<]{0,40}(?:above|higher|further up|uphill|up the slope "
            r"from)[^.<]{0,10} ?<B(\d)>",
            self.text,
        )
        below = search(
            r"<B(\d)>[^.<]{0,40}(?:below|lower|further down|downhill|down the slope "
            r"from)[^.<]{0,10} ?<B(\d)>",
            self.text,
        )
        if len(pulled) > 1:
            raise self.refuse("Forces on several blocks at once are not read from words.", example)
        if above or below:
            low, high = (
                (int(above[2]), int(above[1]))
                if above
                else (int(below[1]), int(below[2]))
                if below
                else (0, 1)
            )
            if order.index(rows[low]) > order.index(rows[high]):
                order.reverse()
            return order
        front = pulled or engines
        if not front:
            nearest = search(
                r"<B(\d)> (?:is |comes )?(?:right |directly |just |immediately )?(?:behind|next to|closest to|"
                r"nearest(?: to)?|coupled to|attached to|joined to) the (?:locomotive|engine|tractor|"
                r"truck|horse|dog)",
                self.text,
            )
            if nearest and not any(self.things[r.index].noun == "locomotive" for r in rows):
                front = [rows[int(nearest[1])]]
        if not front:
            puller = self._puller()
            if puller is not None:
                front = [rows[puller]]
                link = "rod"
        if not front and link != "touching" and (lead := self._lead(rows)) is not None:
            front = [lead]
        self.front_known = bool(front)
        if not front:
            same = {(r.static, r.kinetic, r.both, tuple(r.said)) for r in rows}
            alike = rows[0].place == "slope" and len(same) == 1 and not self.asked("F")
            if alike and (not self.asked("T", "C") or not rows[0].said and not self.has(AT_REST)):
                return order  # They slide alike, whichever is higher.
            if rows[0].place == "slope" and link == "touching":
                raise self.refuse(
                    "Say which block is higher up the slope.",
                    "2 kg on slope 30° — touching — 3 kg on slope 30°",
                )
            if rows[0].place == "slope":
                raise self.refuse(
                    "Say which block is higher up the slope.",
                    "2 kg on slope 30° — rope — 3 kg on slope 30°",
                )
            return order
        at = order.index(front[0])
        if 0 < at < len(order) - 1:
            raise self.refuse(
                "The force seems to act on a block in the middle. Say which end is pulled or pushed, or write "
                "this one in the exact notation.",
                example,
            )
        first = link == "touching"
        if (at == 0) != first:
            order.reverse()
        leftwards = any("left" in said for said in front[0].said)
        if leftwards:
            order.reverse()
        return order

    def _lower_one(self, rows: list[Row]) -> int | None:
        """Which of two on a slope is further down: "A is ahead of B", "A is in front, lower down"."""
        place = r"<B(\d)>,?(?: (?!not\b|and\b|than\b)[a-z]+,?){0,5}? "
        low = (
            r"(?:lower|further down|downhill|below|nearer (?:to )?the (?:bottom|foot)|"
            r"at the (?:bottom|lower)|the lower)\b"
        )
        high = r"(?:higher|further up|uphill|above|nearer (?:to )?the top|at the top|the upper)\b"
        ahead = r"(?:in front|ahead|leads|leading|goes first|at the front|the front one)\b"
        after = r"(?:behind|follows|following|at the (?:back|rear)|trails|the rear one|last)\b"
        way = self._heading("slope", self.text)
        if not way:
            pulled = any(match_start(r"[FPQX] = .* up", said) for row in rows for said in row.said)
            way = "up" if pulled else "down"
        told: set[int] = set()
        for tags, is_low in (
            ({"lower", "bottom"}, True),
            ({"upper", "top"}, False),
            ({"front", "leading"}, way == "down"),
            ({"rear"}, way == "up"),
        ):
            owners = [row.index for row in rows if self.things[row.index].tags & tags]
            if len(owners) == 1:
                told.add(owners[0] if is_low else 1 - owners[0])
        for pattern, is_low in (
            (low, True),
            (high, False),
            (ahead, way == "down"),
            (after, way == "up"),
        ):
            for match in every(place + pattern, self.text):
                if search(
                    r"\b(?:behind|of|above|below|than|by|from) $", self.text[: match.start()]
                ):
                    continue  # "A is behind B, higher up": A is meant.
                told.add(int(match[1]) if is_low else 1 - int(match[1]))
        if len(told) > 1:
            raise self.refuse(
                "It is not clear which block is lower on the slope.",
                "2 kg on slope 30° — rope — 3 kg on slope 30°",
            )
        return told.pop() if told else None

    def _puller(self) -> int | None:
        """The body that pulls another one: "A tows B" or "B is towed by A"."""
        passive = search(
            r"<B[\d*]>[^.<]{0,30}\b(?:towed|pulled|hauled|drawn|dragged) (?:along )?by [^.<]{0,10}<B(\d)>",
            self.text,
        )
        if passive:
            return int(passive[1])
        active = search(
            r"<B(\d)>(?:[^.<]|<[^B]\d*>){0,60}\b(?:tows?|pulls?|hauls?|drags?|draws?|towing|pulling|"
            r"hauling|dragging) "
            r"[^.<]{0,30}<B[\d*]>",
            self.text,
        )
        return int(active[1]) if active else None

    def _lead(self, rows: list[Row]) -> Row | None:
        """The vehicle that pulls the others."""
        puller = self._puller()
        if puller is not None:
            return rows[puller]
        for nouns in (("locomotive", "engine", "tractor", "train"), ENGINES):
            found = [row for row in rows if self.things[row.index].noun in nouns]
            if len(found) == 1:
                return found[0]
        return None

    def _neighbours(self, rows: list[Row], example: str) -> list[Row]:
        """Three or more bodies in the order in which they follow each other."""
        by_index = {row.index: row for row in rows}
        joined: set[frozenset[int]] = set()
        for match in every(
            r"\bbetween <B(\d)> and (?=<B(\d)>)|"
            r"<B(\d)>[^.<]{0,30}\b(?:joined|connected|attached|tied|coupled|linked|next|hitched|fastened) "
            r"(?:by [^.<]{0,30})?to (?=<B(\d)>)|"
            r"<B(\d)>[^.<]{0,20}\b(?:tows?|pulls?|pushes|touches|is touching|is in contact with) (?=<B(\d)>)",
            self.text,
        ):
            one, two = (int(n) for n in match.groups() if n)
            if one != two:
                joined.add(frozenset((one, two)))
        ends = [n for n in by_index if sum(n in pair for pair in joined) == 1]
        if len(joined) == len(rows) - 1 and len(ends) == 2:
            chain = [min(ends)]
            while len(chain) < len(rows):
                following = [
                    n for pair in joined if chain[-1] in pair for n in pair if n not in chain
                ]
                if len(following) != 1:
                    break
                chain.append(following[0])
            if len(chain) == len(rows):
                return [by_index[n] for n in chain]
        lead = self._lead(rows)
        told = self.has(r"\bin (?:that|this|the same) order\b|\bfrom left to right\b")
        mentions = [int(n) for n in dict.fromkeys(listed(r"<B(\d)>", self.text))]
        if (
            told
            and sorted(mentions) == mentions
            and (lead is None or lead not in (rows[0], rows[-1]))
        ):
            return list(rows)
        middle = search(
            r"<B(\d)> (?:is |lies |placed )?(?:in the middle|in between|between <B)", self.text
        )
        if middle and len(rows) == 3:
            centre = by_index[int(middle[1])]
            outer = [row for row in rows if row is not centre]
            return [outer[0], centre, outer[1]]
        if lead is not None:
            others = [row for row in rows if row is not lead]
            masses = {m.shown if (m := self.things[row.index].mass) else "" for row in others}
            if (
                len(masses) == 1
                or self.has(
                    r"\bfirst\b|\bin (?:that|this|the) order|\bfollowed by|\bthen\b|\bin turn\b|\bin "
                    r"a (?:row|line)"
                )
                or len(rows) == 3
            ):
                return [lead, *others]
        if self.has(
            r"\bconsists of|\bin (?:that|this|the|the same) order|\bin (?:a |one )?(?:straight )?(?:line|"
            r"row)|\bin (?:a )?train|\brespectively|\bfrom left to right|\bfollowed by|\blined up|"
            r"\bthree\b|\bside by side|\bin contact|<B\d>, <B\d>,?(?: and)? <B\d>|<B0> and <B1> and <B2>"
        ):
            return list(rows)
        raise self.refuse("Say in which order they are joined.", example)

    def _hanging_order(self, order: list[Row], example: str) -> list[Row]:
        """The rows from the bottom up: which one hangs below which."""
        under: dict[int, int] = {}
        for text in self.sentences:
            for match in every(
                r"<B(\d)>,?(?: (?!<)[^\s.]+){0,8}? (?:below|beneath|under|underneath|from|to) "
                r"(?:(?!<|the (?:ceiling|roof|crane|helicopter|hook|balloon|beam|top|support))[^\s.]+ "
                r"){0,5}?(?=<B(\d)>)",
                text,
            ):
                if match[1] != match[2] and not search(
                    r"\babove\b|\bbetween\b|\bcompare|\bforce\b", match[0]
                ):
                    under.setdefault(int(match[1]), int(match[2]))
            for match in every(r"<B(\d)>[^.<]{0,60}\babove\b[^.<]{0,20}<B(\d)>", text):
                under.setdefault(int(match[2]), int(match[1]))
            for match in every(
                r"\b(?:below|beneath|under|underneath|from) <B(\d)>,? (?:there )?(?:is|hangs|we hang|"
                r"is hung|is attached|is suspended)(?: [a-z]+){0,2} <B(\d)>",
                text,
            ):
                under.setdefault(int(match[2]), int(match[1]))
        under = {low: high for low, high in under.items() if low != high}
        by_index = {row.index: row for row in order}
        if len(order) == 2 and len(under) != 1:
            tagged_top = [r for r in order if self.things[r.index].tags & {"upper", "top"}]
            tagged_low = [r for r in order if self.things[r.index].tags & {"lower", "bottom"}]
            if len(tagged_low) == 1 and not tagged_top:
                tagged_top = [r for r in order if r is not tagged_low[0]]
            if len(tagged_top) == 1:
                high = tagged_top[0]
                return [next(r for r in order if r is not high), high]
        flying = [
            r.index
            for r in order
            if self.things[r.index].noun in ("helicopter", "balloon", "crane")
        ]
        if len(order) == 2 and len(flying) == 1 and not under:
            under = {next(n for n in by_index if n != flying[0]): flying[0]}
        highest = [n for n in by_index if n not in under]
        if len(highest) == 1 and len(set(under.values())) == len(under) == len(order) - 1:
            down = [highest[0]]
            while len(down) < len(order):
                lower = next((low for low, high in under.items() if high == down[-1]), None)
                if lower is None or lower in down:
                    break
                down.append(lower)
            if len(down) == len(order):
                return [by_index[n] for n in reversed(down)]
        pulled = [r for r in order if any(match_start(r"[FPQX] = .* up", said) for said in r.said)]
        if (
            self.has(r"\bin (?:this|that|the same) order\b|\brespectively\b|\bin a row\b")
            and len(pulled) == 1
            and pulled[0] in (order[0], order[-1])
        ):
            return list(order) if pulled[0] is order[-1] else list(reversed(order))
        if len(order) == 2 and not under and len(pulled) == 1:
            # "... are pulled up by a force on the 4 kg block": the other one hangs below it.
            return [next(row for row in order if row is not pulled[0]), pulled[0]]
        if self.has(r"\bfrom top to bottom|\btop to bottom|\bstarting (?:at|from) the top"):
            return list(reversed(order))
        if self.has(r"\bfrom bottom to top|\bbottom to top|\bstarting (?:at|from) the bottom"):
            return list(order)
        shown = [self.things[row.index].mass for row in order]
        if len({mass.shown if mass else "" for mass in shown}) == 1:
            return list(order)
        raise self.refuse("Say which block hangs below which.", example)

    def _row_forces(self, rows: list[Row]) -> None:
        """Give every force to its block, listed ones in the order of the names."""
        for sentence in self.sentences:
            marks = [m for m in self.marks("F", sentence) if self.sentence_of(m) == sentence]
            for n, mark in enumerate(marks):
                if self.quantity(mark).value is None and self._force_unknown(mark):
                    continue
                if self._in_the_link(mark):
                    if (
                        self.tension
                        and self.quantity(self.tension).value != self.quantity(mark).value
                    ):
                        raise self.refuse("Two tensions are given. Ask about one rope at a time.")
                    self.tension = mark
                    continue
                for row in self._force_owners(sentence, marks, n, rows):
                    self.applied(row, [mark])

    #: Whether the text says which body is in front, or which one is pushed.
    front_known = False

    #: The mark of a tension that is given for the rope or rod between two blocks.
    tension = ""

    def _in_the_link(self, mark: str) -> bool:
        """``The pull in the coupling is 9.5 kN``: a force inside the row, not one from outside."""
        before, after = self.around(mark)
        inside = (
            rf"\b(?:tension|pull|force|thrust|compression)s? (?:in|along|of) (?:the |this |each "
            rf")?(?:[a-z]+ ){{0,2}}?"
            rf"(?:{STRING}|{ROD_WORDS})\b|\b(?:its|the|a|maximum|breaking) tension\b|"
            rf"\b(?:{STRING}|{ROD_WORDS})\b[^.<]{{0,30}}\b(?:breaks?|snaps?|withstand|support|stand|exceed)"
        )
        near = cut(r"<F\d+>", before)[-1][-90:]
        if self.force_role(mark) in ("resistance", "friction", "braking", "normal"):
            return False
        if not search(inside, near) and not match_start(
            rf" tension in (?:the )?(?:{STRING}|{ROD_WORDS})", after
        ):
            return False
        # "A rope with tension 90 N pulls the sledge along": this one pulls from outside.
        return not search(
            r"\b(?:applied|attached|tied) to <B\d>[^.<]{0,30}$|\bby an? [^.<]{0,30}$", near
        )

    def _from_tension(self, order: list[Row], links: list[str], found: Motion) -> None:
        """A given tension fixes the acceleration of the block that nothing else pulls."""
        example = "2 kg on floor — rope — 3 kg on floor, F = ? N right, a = 2 m/s² right"
        shown = self.quantity(self.tension).shown
        size = self.quantity(self.tension).value or 0.0
        g = self.words.g or 9.8
        if (
            len(order) != 2
            or found.acceleration
            or any(s[:1] in "FPQX" for r in order for s in r.said)
        ):
            raise self.refuse(
                f"The tension of {shown} is one value too many here, or it is not clear which rope "
                "it belongs to.",
                example,
            )
        hanging = [row for row in order if row.place == "hanging"]
        row = hanging[0] if len(hanging) == 1 else order[0]
        mass = self.things[row.index].mass
        if mass is None or mass.value is None or row.place == "slope" or len(hanging) == 2:
            raise self.refuse(
                f"The tension of {shown} cannot be used here. Give the acceleration instead.",
                example,
            )
        if hanging:
            a = g - size / mass.value
            way = "down"
        else:
            held = sum(
                float(m[1]) for said in row.said if (m := match_start(r"[a-z]+ = ([\d.]+) N", said))
            )
            rub = row.kinetic or row.both or row.static or "0"
            if not match_start(r"[\d.]+$", rub):
                raise self.refuse("The friction has to be a number here.", example)
            a = (size - held) / mass.value - float(rub) * g
            way = "right"
        if a <= 0:
            raise self.refuse(f"With a tension of {shown} the blocks would not speed up.", example)
        self.use(self.tension, "tension between the blocks")
        self.words.quantities.append(Quantity("C", float(f"{a:.6g}"), 0, 0, use="from the tension"))
        found.acceleration = f"<C{len(self.words.quantities) - 1}>"
        self.note(
            f"The tension of {shown} gives {self.name(row.index)} an acceleration of {a:.4g} m/s² "
            f"{'to the ' if way == 'right' else ''}{way}, which is used in its place."
        )

    def _force_unknown(self, mark: str) -> bool:
        ask = self.asked("F")
        return ask is not None and not self.has(r"in terms of")

    def _force_owners(self, sentence: str, marks: list[str], n: int, rows: list[Row]) -> list[Row]:
        """One block, or all of them: "a resistance of 200 N on each truck"."""
        mark = marks[n]
        ground = [row for row in rows if row.place != "hanging"]
        if self.force_role(mark) in ("resistance", "friction") and self.for_each(mark):
            before = cut(r"<F\d+>", sentence.partition(mark)[0])[-1]
            after = cut(r"<F\d+>", sentence.partition(mark)[2])[0]
            whole = self.has(r"\b(?:whole|entire|including|every|each|all)\b")
            if self.quantity(mark).per and (whole or not search(r"\b(?:on|for|of) <B\d>", before)):
                return ground
            near = self.clause_typed(mark)
            shared = search(
                r"\b(?:each|every|both|all)\b(?: one)?(?: of)?(?: the| these| its)?((?: [a-z-]+){1,3})",
                near,
            ) or search(r"\b(?:per|for each)( [a-z]+)\b", near)
            if shared:
                # "4 kN on the engine and 1 kN on each wagon": only the wagons.
                meant = {self.things[row.index].noun for row in ground}
                named = {ONE.get(word, word.removesuffix("s")) for word in shared[1].split()}
                named |= {ONE.get(word, word) for word in shared[1].split()}
                if {noun.removesuffix("s") for noun in meant} & named or meant & named:
                    return [
                        row
                        for row in ground
                        if {(noun := self.things[row.index].noun), noun.removesuffix("s")} & named
                    ]
                return ground
            if search(r"\b(?:each|every|both|apiece)\b", near) and (
                "<B*>" in f"{before}{after}" or not search(r"<B\d>", f"{before}{after}")
            ):
                return ground
        return [self._force_owner(sentence, marks, n, rows)]

    def _force_owner(self, sentence: str, marks: list[str], n: int, rows: list[Row]) -> Row:
        mark = marks[n]
        role = self.force_role(mark)
        same = [m for m in marks if self.force_role(m) == role]
        by_index = {row.index: row for row in rows}
        before, _, after = sentence.partition(mark)
        if "respectively" in sentence and len(same) > 1:
            names = list(dict.fromkeys(int(x) for x in listed(r"<B(\d)>", sentence)))
            if not names and len(same) == len(rows):
                # "The resistances are 400 N and 100 N respectively": in the order of the bodies.
                names = sorted(by_index)
            if len(names) == len(same):
                return by_index[names[same.index(mark)]]
        after = cut(r"<F\d+>", after)[0]
        after = swap(r",? (?:which is |just |only )?(?:enough|sufficient) to [^,.]*,", "", after)
        before = cut(r"<F\d+>", before)[-1]
        # "... pushes A towards the wall, a force of 20 N pushes B": the last clause counts.
        clause = cut(r",? and (?=an? )|, (?=an? )|; ", before)[-1]
        moved = search(
            r"\b(?:pull|push|shov|drag|press)\w* <B(\d)>,? (?:[a-z]+ ){0,3}?(?:against|"
            r"towards?|into|away from|onto) ",
            clause,
        )
        if moved:
            return by_index[int(moved[1])]
        direct = search(
            r"\b(?:on|to|for|of) <B(\d)>,?(?: is| are| =| of| was| exerts? an? "
            r"[a-z ]*(?:force|push|pull) of)? ?$",
            before,
        )
        if direct:
            return by_index[int(direct[1])]
        on = match_start(
            r"(?:(?! and )[^<.]){0,60}?\b(?:on|to|acts on|applied to|for|pulls|pushes|"
            r"pushing|pulling|acting on|against|oppos(?:es|ing)(?: the motion of)?) (<B[\d*]>)",
            after,
        )
        if on and on[1] != "<B*>":
            return by_index[int(on[1][2])]
        named = listed(r"<B([\d*])>", before)
        if (
            role in ("resistance", "friction")
            and (on or named[-1:] == ["*"] or search(r"\beach\b|\bboth\b", sentence))
            and len(rows) > 1
        ):
            raise self.refuse(
                "Say how large the resistance on each one is, one by one.",
                "600 kg on floor, resistance = 200 N — rod — 1400 kg on floor, F = 3000 "
                "N right, resistance = 400 N",
            )
        engines = [row for row in rows if self.things[row.index].noun in ENGINES]
        heads = [
            r for r in engines if self.things[r.index].noun in ("locomotive", "engine", "tractor")
        ]
        engines = heads if len(heads) == 1 else engines
        if (
            len(engines) == 1
            and role == "applied"
            and search(r"\b(?:engine|motor)\b[^.<]*$|\b(?:driving|tractive) force\b[^.<]*$", before)
        ):
            return engines[0]
        passive = list(
            every(
                r"<B(\d)>[^<.]{0,40}\b(?:is|being|was) (?:then |now )?(?:pulled|pushed|towed|"
                r"dragged|acted)",
                before,
            )
        )
        if passive:
            return by_index[int(passive[-1][1])]
        aside = search(
            r"\b(?:push|pull|press)\w*[^.<]{0,40}\b(?:on|against) (?:the )?<B(\d)>,? (?:[a-z]+ ){0,5}?$",
            before,
        )
        if aside:
            return by_index[int(aside[1])]
        active = search(
            r"\b(?:pulls?|push(?:es)?|on|to|drags?|against|exerts? on) (?:the )?<B(\d)>[^<]*$",
            before,
        )
        if active:
            return by_index[int(active[1])]
        if named and named[-1] != "*":
            return by_index[int(named[-1])]
        engines = [row for row in rows if self.things[row.index].noun in ENGINES]
        if len(engines) == 1 and role in ("applied", "braking"):
            return engines[0]
        ahead = [r for r in rows if self.things[r.index].tags & {"front", "leading"}]
        if len(ahead) == 1 and role == "applied" and search(r"\bpull|\bdrag|\btow", sentence):
            return ahead[0]
        # "The worker pushes with 50 N": the one that was called nearer.
        who = r"(?:him|her|them|someone|the (?!wall|edge|pulley)[a-z]+)\b"
        nearer = search(
            rf"(?:nearer|(?:next|closest|nearest) to {who})[^.<]{{0,30}}<B(\d)>|"
            rf"<B(\d)>[^.<]{{0,30}}(?:nearer|(?:next|closest|nearest) to {who})",
            self.text,
        )
        if nearer and role == "applied":
            return by_index[int(nearer[1] or nearer[2])]
        whole = search(r"\b(?:total|overall|combined|whole|altogether)\b", f"{before} {after}")
        if role in ("resistance", "friction") and whole and (lead := self._lead(rows)) is not None:
            if self.asked("T", "C"):
                raise self.refuse(
                    f"Say how the {self.quantity(mark).shown} is shared: the force between the two depends on it."
                )
            self.note(
                f"The {self.quantity(mark).shown} is for all of them together. It was put on the "
                f"first one, which does "
                "not change the acceleration."
            )
            return lead
        raise self.refuse(f"Say on which block the {self.quantity(mark).shown} force acts.")

    def _finish_row(self, order: list[Row], links: list[str]) -> tuple[str, list[str]]:
        """Decide what is unknown, describe the motion and write the row."""
        example = (
            PULLEY_EXAMPLE
            if "rope over pulley" in links
            else "2 kg on floor — rope — 3 kg on floor, F = 20 N right"
        )
        found = self.motion()
        if self.tension:
            self._from_tension(order, links, found)
        self._weightless(order, found)
        unknown_mass = -1
        for n, row in enumerate(order):
            mass = self.things[row.index].mass
            asked = self.asked("m")
            letter = (
                mass is not None
                and mass.value is None
                and asked is not None
                and not self.has("in terms of")
            )
            others = any(t.mass and t.mass.value is not None for t in self.things)
            if (
                mass is not None
                and mass.value is not None
                and asked is not None
                and unknown_mass < 0
                and asked.marks[:1] == (f"<B{row.index}>",)
                and search(r"\b(?:have|need) to (?:be|weigh)\b|\bmust\b|\bshould\b", asked.words)
            ):
                # "How much would the hanging mass have to be for equilibrium?"
                unknown_mass = n
                self.note(f"The {self.mass(row.index)} is replaced by the mass that is asked for.")
                continue
            if mass is None or (letter and others):
                if unknown_mass >= 0 or asked is None:
                    raise self.refuse(f"Give the mass of {self.name(row.index)}.", example)
                unknown_mass = n
                if mass is not None:
                    self.mass(row.index)
        ground = [row for row in order if row.place in ("floor", "slope")]
        no_friction = [row for row in ground if not (row.static or row.kinetic or row.both)]
        unknown_friction = self.asked("μ") is not None and bool(no_friction) and unknown_mass < 0
        resting = False
        if unknown_friction and len(no_friction) > 1:
            raise self.refuse(
                "One coefficient of friction can be found when a single block rubs. "
                "Write the others in.",
                example,
            )
        applied = [said for row in order for said in row.said if said[:1] in "FPQX"]
        unknown = unknown_mass >= 0 or unknown_friction
        letters = [
            m for m in self.marks("F") if self.quantity(m).value is None and self._force_unknown(m)
        ]
        drag = self.asked("res")
        braking = self.has(r"\bbrak")
        rod = "rod" in links
        moves = found.acceleration or found.steady or self.known_count(found) >= 3
        pulled = (
            moves
            and (self.asked("T", "C") or self.net_on)
            and (
                order[0].place == "floor"
                or all(row.place == "hanging" for row in order)
                and not (found.steady and self.has(r"\bceiling\b|\bat rest\b"))
            )
        )
        if (
            not unknown
            and rod
            and braking
            and not applied
            and (found.slowing or found.end == "0")
            and self.asked("res", "F", "T")
            and not any(said.startswith("braking") for row in order for said in row.said)
        ):
            (self._lead(order) or order[-1]).said.append("braking = ? N")
            for ask in self.asks:
                ask.key = "res" if ask.key == "F" else ask.key
            unknown = True
        elif (
            not unknown
            and (self.asked("F") or pulled)
            and not applied
            and "rope over pulley" not in links
        ):
            self._unknown_pull(order, links, letters)
            unknown = True
            every_rope = self.has(r"\b(?:tensions|each|both|every)\b")
            asked = self.asked("T")
            if (
                asked is not None
                and self.asked("F") is None
                and self._lead(order) is None
                and search(
                    r"\b(?:locomotive|engine|tractor|truck|lorry|van|horse|tug|boat|ship)\b",
                    asked.words,
                )
                and not search(r"\b(?:tensions|each|both|every|all)\b", asked.words)
            ):
                # The coupling to a locomotive without a mass: what pulls the first body.
                asked.key = "F"
                self.note("The force F is the pull in the coupling or rope at the front.")
            if order[0].place == "hanging" and not self.asked("F"):
                self.asks.append(Ask("F"))
                self.note("The force F on the top one is the tension in the highest rope.")
            elif every_rope and not self.asked("F") and self._lead(order) is None:
                # A tractor without a mass: its coupling pulls the first trailer.
                self.asks.append(Ask("F"))
                self.note("The force F is the pull in the coupling or rope at the front.")
        elif (
            not unknown
            and self.asked("f", "res")
            and moves
            and len(ground) == 1 == len(no_friction)
            and not ground[0].smooth
            and not any(match_start(r"resistance|braking|friction", s) for s in ground[0].said)
        ):
            kind = "friction" if self.asked("f") else "resistance"
            ground[0].said.append(f"{kind} = ? N")
            unknown = True
        elif (
            not unknown
            and drag
            and not any(
                match_start(r"resistance|braking|friction", s) for r in order for s in r.said
            )
        ):
            raise self.refuse(
                "Finding a resistance shared by several bodies is not supported. Give "
                "each its own.",
                example,
            )
        elif (
            not unknown
            and drag
            and braking
            and not any(s.startswith("braking") for r in order for s in r.said)
        ):
            order[-1].said.append("braking = ? N")
            unknown = True
        elif self.asked("F") and not applied and not unknown and "rope over pulley" in links:
            raise self.refuse(
                "Say where the force you are looking for acts, or ask for the tension.", example
            )
        if (
            not unknown
            and not unknown_friction
            and self.asked("f")
            and "rope over pulley" in links
            and len(ground) == 1 == len(no_friction)
            and not ground[0].smooth
            and not applied
            and self.has(AT_REST)
            and not any(match_start(r"resistance|braking|friction", s) for s in ground[0].said)
        ):
            # "The block does not move. How large is the friction?": it balances the pull.
            ground[0].said += ["friction = ? N", "at rest"]
            unknown = resting = True
        if not unknown_friction:
            self.assume_smooth(order)
        told = None if resting else self._row_motion(order, links, found, unknown, unknown_mass)
        after = ""
        if told:
            where, text = told
            if text.startswith("after "):
                after = f"; {text}"
            else:
                order[where].said.append(text)
        if (
            rod
            and any(s.startswith("braking") for r in order for s in r.said)
            and not any(match_start(r"v = |goes ", s) for r in order for s in r.said)
        ):
            order[0].said.append("v = 20 m/s right")
            self.note(
                "The speed was not given, so 20 m/s was put in to set it moving. It "
                "does not change the acceleration or the forces."
            )
        if (
            not unknown
            and all(row.place == "floor" for row in order)
            and not any(match_start(r"[FPQX] = |v = |goes ", s) for r in order for s in r.said)
            and not (rod and any(s.startswith("braking") for r in order for s in r.said))
        ):
            raise self.refuse(
                "Nothing here makes the blocks move. Give the force that pulls or pushes them."
            )
        parts = []
        for n, row in enumerate(order):
            if n:
                parts.append(links[n - 1])
            parts.append(
                self.block(
                    row,
                    mass_unknown=n == unknown_mass,
                    friction_unknown=unknown_friction and row in no_friction,
                )
            )
        text = " — ".join(parts)
        if (
            all(row.place == "slope" for row in order)
            and links == ["rope"] * len(links)
            and not applied
            and not unknown
            and self.has(AT_REST)
            and self.has(
                r"\b(?:held|tied|fixed|fastened|attached|secured|anchored|connected|hang\w*)\b[^.]*\b(?:rope|string|"
                r"cable|cord|top|post|peg|wall|tree|hook)\b"
            )
        ):
            text = " — ".join(["ceiling", "rope", *reversed(parts)])
            self.note("The highest one was taken as tied to a fixed point at the top.")
        if (
            all(row.place == "hanging" for row in order)
            and "rope over pulley" not in links
            and not applied
            and not unknown
        ):
            text = " — ".join(["ceiling", "rope", *reversed(parts)])
            if not self.has(
                r"\bceiling\b|\bsupport\b|\bhook\b|\bbeam\b|\btied\b|\bat rest\b|\bequilibrium\b"
            ):
                self.note("The highest one was taken as hanging from a fixed point.")
        keys = self.finds("res" if unknown else "")
        if "touching" not in links and "C" in keys:
            # What the car exerts on its trailer is the pull of the tow-bar.
            keys = list(dict.fromkeys("T" if key == "C" else key for key in keys))
        if found.ground and not unknown:
            keys = self._after_landing(order, text, keys)
        if "rope over pulley" in links:
            keys = [
                "height" if key == "s" and self.has(r"\bheight\b") and found.ground else key
                for key in keys
            ]
        return text + after, keys

    def _weightless(self, order: list[Row], found: Motion) -> None:
        """``A tractor pulls a plough at constant speed``: on level ground no mass is needed."""
        missing = [row for row in order if self.things[row.index].mass is None]
        if (
            not missing
            or not found.steady
            or any(row.place != "floor" or row.static or row.kinetic or row.both for row in order)
            or self.marks("K")
            or self.asked("m", "μ", "N", "a", "s", "t")
            or not any(match_start(r"resistance|friction", s) for row in order for s in row.said)
        ):
            return
        one = Quantity("M", 1.0, 0, 0, use="any mass")
        self.words.quantities.append(one)
        gone = {row.index for row in missing}
        self.things = [
            replace(thing, mass=one) if n in gone else thing for n, thing in enumerate(self.things)
        ]
        self.note(
            "At constant speed on level ground the masses make no difference. They are not given, so 1 kg was "
            "put in."
        )

    def _after_landing(self, order: list[Row], text: str, keys: list[str]) -> list[str]:
        """How far the other block goes on after the falling one has landed."""
        ask = next(
            (
                ask
                for ask in self.asks
                if ask.key in ("height", "s")
                and search(
                    r"\b(?:further|farther|after|once|extra|additional|more|beyond|when|higher|"
                    r"continues?|goes on|carries on|keeps)\b",
                    ask.words,
                )
            ),
            None,
        )
        falling = next(
            (n for n, row in enumerate(order) if "above ground" in " ".join(row.said)), -1
        )
        if ask is None or len(order) != 2 or falling < 0:
            return keys
        from .worked import solve

        try:
            solution = solve(parse(f"{text}; find v"))
        except ProblemError:
            return keys
        speed = next((a.value for a in solution.answers if a.key == "v" and a.value), None)
        other = order[1 - falling]
        if speed is None or other.place == "slope" and not other.angle:
            return keys
        way = {"hanging": "up", "slope": "up", "floor": "right"}[other.place]
        self.also.append(
            (
                "after landing",
                f"{self.block(other)}, v = {exact(float(f'{speed:.5g}'))} m/s {way}; find s",
            )
        )
        self.note(
            f"When {self.name(order[falling].index)} lands the rope goes slack, so {self.name(other.index)} "
            f"goes on alone with {speed:.4g} m/s. That is worked out as a second problem."
        )
        keys = [key for key in keys if key != ask.key]
        return keys or ["v"]

    def _unknown_pull(self, order: list[Row], links: list[str], letters: list[str]) -> None:
        """The force that moves the row: on the front body, or on the one that is pushed."""
        letter = "F"
        for mark in letters:
            letter = self.quantity(mark).letter
            self.use(mark, "force to find")
        letter = letter if letter in ("P", "Q", "X") else "F"
        pushed = "touching" in links
        row = order[0] if pushed else order[-1]
        named = search(
            r"\b(?:force|push|pull)(?: <F\d+>)?(?: (?!and\b|resist)[a-z]+){0,5} (?:on|to|"
            r"pulls|pushes) <B(\d)>(?! (?:from|by|due to) )|"
            r"<B(\d)>[^.<]{0,20} (?:is|be|being) (?:pulled|pushed|dragged)|"
            r"\bpulled by [^.<]{0,40}(?:attached|tied|fixed|fastened) to <B(\d)>|"
            rf"\b(?:{STRING})(?: [a-z]+){{0,2}} (?:pulls|is pulling|pulling) (?:on )?<B(\d)>",
            self.text,
        )
        if named and int(next(n for n in named.groups() if n)) != row.index:
            order.reverse()
            row = order[0] if pushed else order[-1]
        masses = {m.shown if (m := self.things[r.index].mass) else "" for r in order}
        if not (self.front_known or named or len(masses) == 1) and row.place != "hanging":
            raise self.refuse(
                "Say which of the bodies is pulled or pushed.",
                "2 kg on floor — rope — 3 kg on floor, F = ? N right, a = 2 m/s² right",
            )
        way = {"floor": "right", "slope": "up", "hanging": "up"}[row.place]
        if self.has(r"\bvertical\b") and row.place == "floor":
            raise self.refuse("Say which way the force points.")
        row.said.append(f"{letter} = ? N {way}")

    def _row_motion(
        self, order: list[Row], links: list[str], found: Motion, unknown: bool, unknown_mass: int
    ) -> tuple[int, str] | None:
        """What is said about the motion, and which block it is said about."""
        last = len(order) - 1
        pulleys = "rope over pulley" in links
        ends = (
            [n for n, row in enumerate(order) if row.place == "hanging" and n in (0, last)]
            if pulleys
            else []
        )
        where = ends[-1] if ends else last
        if found.ground:
            before, _ = self.around(found.ground)
            named = [int(x) for x in listed(r"<B(\d)>", before)]
            if ends:
                owner = [n for n in ends if order[n].index in named[-1:]] or (
                    ends if len(ends) == 1 else []
                )
                if not owner and "<B*>" in before:
                    # Both start at the same height: the heavier one lands.
                    weights = [
                        float(m.value)
                        if (m := self.things[order[n].index].mass) and m.value
                        else 0.0
                        for n in ends
                    ]
                    owner = [ends[weights.index(max(weights))]]
                if not owner:
                    raise self.refuse(
                        "Say which block is that high above the ground.", PULLEY_EXAMPLE
                    )
                height = self.use(found.ground, "height above the ground")
                if self.asked("t") and not self.asked("height") and not unknown:
                    return owner[0], f"after {height}"
                order[owner[0]].said.append(f"{height} above ground")
        way = self._row_way(order, where, pulleys)
        slip = self.has(SLIP)
        rest = self.has(AT_REST) and not self.has(
            r"\bheld at rest\b|\breleased\b|\bfrom rest\b|\binitially at rest"
        )
        known = self.known_count(found)
        if unknown:
            if found.acceleration:
                shown = self.use(found.acceleration, "acceleration")
                speakers = listed(r"<B(\d)>", self.around(found.acceleration)[0])
                if pulleys and speakers:
                    place = next(
                        (n for n, row in enumerate(order) if row.index == int(speakers[-1])), where
                    )
                    told = self._told_way(order[place].place, self.sentence_of(found.acceleration))
                    if told:
                        return place, f"a = {shown} {told}"
                if not way:
                    raise self.refuse("Say which way the blocks accelerate.", PULLEY_EXAMPLE)
                if found.slowing:
                    raise self.refuse("Give the speeds as well as how quickly it slows down.")
                return where, f"a = {shown} {way}"
            if known >= 3:
                place, going = self._journey_way(order, found, where, way)
                if not going:
                    raise self.refuse("Say which way the blocks move.", PULLEY_EXAMPLE)
                return place, self.journey(found, going)
            if found.steady:
                if not way:
                    raise self.refuse("Say which way the blocks move.", PULLEY_EXAMPLE)
                return where, f"constant speed {way}"
            ask = self.asked("m", "μ", "F")
            limit = ask.limit if ask else ""
            if slip or limit or rest:
                slope = next((row for row in order if row.place == "slope"), None)
                if (
                    limit
                    and slope is None
                    and unknown_mass >= 0
                    and order[unknown_mass].place == "hanging"
                ):
                    return where, "about to slip down"
                if slip and way and not limit:
                    return where, f"about to slip {way}"
                if (
                    slope is not None
                    and unknown_mass >= 0
                    and order[unknown_mass].place == "hanging"
                ):
                    if limit == "max" and not self.has(r"\b(?:min\w*|least|smallest)\b"):
                        return where, "about to slip down"
                    return where, "at rest"
                if self.asked("μ"):
                    return (
                        where,
                        "at rest" if not slip else "about to slip down" if not slope else "at rest",
                    )
                if self.asked("F") and not pulleys:
                    return where, f"about to slip {way or 'right'}" if slip or limit else "at rest"
                return where, "at rest"
            raise self.refuse(
                "Say how the blocks move: at rest, at constant speed, or with which acceleration.",
                MOTION_EXAMPLE,
            )
        if found.acceleration:
            raise self.refuse(
                f"With every value given, the acceleration "
                f"{self.quantity(found.acceleration).shown} is one too many. Say which value "
                "to find."
            )
        if found.start and found.start != "0":
            shown = self.use(found.start, "speed at the start")
            order[where].said.append(f"v = {shown} {way or 'right'}")
        if found.time and found.distance:
            raise self.refuse(
                "Both a distance and a time are given, which is one value too many "
                "here. Say which value is not known, such as the friction.",
                MOTION_EXAMPLE,
            )
        if found.end and found.end != "0" and self.asked("s", "t"):
            if found.time or found.distance:
                raise self.refuse(
                    "A speed to reach and a time or distance are given, which is one value too many.",
                    MOTION_EXAMPLE,
                )
            return where, f"after v = {self.use(found.end, 'speed to reach')}"
        if found.time and self.asked("v", "s", "t"):
            return where, f"after {self.use(found.time, 'time')}"
        if found.distance and self.asked("v", "t", "W"):
            return where, f"after {self.use(found.distance, 'distance')}"
        return None

    def _told_way(self, place: str, sentence: str) -> str:
        sentence = swap(r"\bslow\w* down\b", "", sentence)
        ways = set(listed(r"\b(up|down)(?:wards?)?\b", sentence))
        if search(r"\bdescend|\bfall", sentence):
            ways.add("down")
        if search(r"\bascend|\bris(?:es|ing)", sentence):
            ways.add("up")
        if place == "floor":
            return "right"
        return ways.pop() if len(ways) == 1 else ""

    def _journey_way(
        self, order: list[Row], found: Motion, where: int, way: str
    ) -> tuple[int, str]:
        mark = next((m for m in (found.distance, found.time, found.end) if m and m != "0"), "")
        sentence = self.sentence_of(mark)
        named = listed(r"<B(\d)>", sentence.partition(mark)[0])
        place = next(
            (n for n, row in enumerate(order) if named and row.index == int(named[-1])), where
        )
        told = self._told_way(order[place].place, sentence)
        return (place, told) if told else (where, way)

    def _row_way(self, order: list[Row], where: int, pulleys: bool) -> str:
        """The way the block at ``where`` goes."""
        row = order[where]
        if row.place == "floor":
            return "left" if any("left" in said for said in row.said) else "right"
        text = swap(r"\bslow\w* down\b", "", self.text)
        if not pulleys:
            up = search(
                rf"{MOVES}[^.]{{0,40}}\bup\b|\buphill|\bupwards?\b|\brais|\blift|\brise|\brising|"
                rf"\bhoist|\bhaul\w* up|\bascend",
                text,
            )
            down = search(
                rf"{MOVES}[^.]{{0,40}}\bdown\b|\bdownhill|\bdownwards?\b|\blower\w* <B|\bdescend",
                text,
            )
            return "" if bool(up) == bool(down) else "up" if up else "down"
        own = search(rf"<B{row.index}>[^.<]{{0,60}}\b(down|up|descend|fall|sink|ris|ascend)", text)
        if own:
            return "down" if own[1] in ("down", "descend", "fall", "sink") else "up"
        for other in order:
            if other.place != "slope":
                continue
            moves = search(
                rf"<B{other.index}>[^.<]{{0,60}}(?:{MOVES})[^.<]{{0,30}}\b(up|down)\b", text
            )
            if moves:
                return "down" if moves[1] == "up" else "up"
        masses = [self.things[r.index].mass for r in order]
        if all(r.place == "hanging" for r in order) and len(order) == 2:
            one, two = (m.value if m else None for m in masses)
            if one is not None and two is not None:
                return "down" if (two > one) == (where == 1) else "up"
            return ""
        if all(r.place in ("floor", "hanging") for r in order):
            return "down"
        return ""
