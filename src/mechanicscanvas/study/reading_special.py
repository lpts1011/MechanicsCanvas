"""Lifts, movable pulleys, lorries, stacked blocks and walls."""

from __future__ import annotations

from dataclasses import replace

from mechanicscanvas.formatting import exact

from .reading_points import Points
from .reading_requests import SURFACE, Ask
from .reading_scene import AT_REST, SLIP, STEADY, Motion, Row, journey_acceleration, journey_values
from .words import (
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


class Specials(Points):
    """Reads the situations that are not blocks in a row."""

    # ----- Lift ----------------------------------------------------------------------------

    def in_lift(self) -> bool:
        """Whether a lift with somebody or something in it is spoken of."""
        return self.has(
            r"\b(?:in|inside|on|of|floor of|within) (?:an? |the )?(?:[a-z]+ )?(?:lift|"
            r"elevator)\b|\bthe (?:lift|"
            r"elevator)\b|(?:^|[.;] )(?:elevator|lift) (?:is |goes |going |mov|accelerat|decelerat|slow|speed)|"
            r"\ban? (?:[a-z]+ )?(?:elevator|lift)\b|\bin (?:an? |the )(?:hoist|cage)\b"
        ) or (
            self.asked("N", "F") is not None
            and not self.has(rf"\b(?:{STRING}|crane|himself|herself|friction)\b")
            and self.has(
                r"\b(?:in|inside|on|of) (?:an? |the )(?:[a-z-]+ ){0,2}?(?:platform|lander|rocket|"
                r"capsule|balloon|gondola|"
                r"basket|spacecraft|spaceship|helicopter)\b"
            )
            and self.has(
                r"\b(?:platform|lander|rocket|capsule|balloon|gondola|basket|spacecraft|spaceship|helicopter)\b[^.]{0,40}"
                r"\b(?:lowered|raised|ris(?:es|ing)|descend\w*|ascend\w*|lifted|upwards?|"
                r"downwards?|takes off|goes up|"
                r"goes down)\b"
            )
        )

    def _in_company(self, riders: list[int], lifts: list[int]) -> int | None:
        """Who is meant when several ride in a lift: all of them for the cable, one for the floor."""
        crowd = next((n for n in riders if (m := self.things[n].mass) and m.count), None)
        if (
            crowd is None
            and len(riders) < 2
            or self.has(r"\bhang\w*|\bhung\b|\bsuspended\b|\bpulley\b|\bconnected\b|\bjoined\b")
        ):
            return None
        masses = [self.things[n].mass for n in riders]
        if any(mass is None or mass.value is None for mass in masses):
            return None
        floor = [ask for ask in self.asks if ask.key in ("N", "F", "C")]
        if any(
            search(
                r"\bbetween (?:<B\*>|them|<B\d> and <B\d>)|\b(?:top|bottom|middle|upper|lower)",
                ask.words,
            )
            for ask in floor
        ):
            raise self.refuse(
                "What rides in the lift was counted as one load, so the forces inside that load are not "
                "worked out."
            )
        single = [
            ask
            for ask in floor
            if search(
                r"<B\*>|\b(?:each|every|any)\b|\bone\b|"
                r"\b(?:on|by) an? [a-z]+\b|\bsingle\b",
                ask.words,
            )
        ]
        named = {int(m[2]) for ask in floor for m in ask.marks if match_start(r"<B\d>", m)}
        named &= set(riders)
        one: Quantity | None = None
        if len(named) == 1 and len(riders) > 1:
            one = self.things[named.pop()].mass
        elif single and crowd is not None:
            whole = self.things[crowd].mass
            assert whole is not None
            one = Quantity("M", whole.each, whole.start, whole.end, use="mass of each one")
            self.words.quantities.append(one)
        elif floor and len(riders) > 1:
            return None
        for n in riders:
            self.mass(n)
        total = sum(m.value or 0.0 for m in masses if m is not None)
        both = Quantity("M", float(f"{total:.12g}"), 0, 0, use="mass of all in the lift")
        if len(riders) > 1:
            self.note(f"All that is in the lift was added up: {both.shown}.")
        if one is not None and self.asked("T") is None:
            both = one  # Only one of them is looked at, so the others do not matter.
        elif one is not None:
            self.floor_mass = one
            self.asks = [ask for ask in self.asks if ask not in floor]
        self.words.quantities.append(both)
        self.things = [
            replace(thing, mass=both) if n == riders[0] else thing
            for n, thing in enumerate(self.things)
        ]
        del lifts
        return riders[0]

    def _stages(self) -> list[tuple[str, float]]:
        """``speeds up to 3 m/s in 2 s, then moves steadily for 8 s, then stops in 5 s``.

        Every stage with its name and its acceleration along the way it moves, or nothing when this is no
        journey in stages. A piece of a sentence that does not settle its stage waits for the next piece;
        a piece that says too much ends the attempt.
        """
        told = [
            s for s in self.sentences if not any(ask.words and ask.words in s for ask in self.asks)
        ]
        text = swap(r"\b(slow\w*) down\b|\b(speed\w*) up\b", lambda m: m[1] or m[2], " ".join(told))
        text = swap(r"\bto (?:a )?speed of zero\b|\bto zero\b", "to rest", text)
        apart = (
            r"[.;,]|\b(?:and|but|then|finally|afterwards|next|lastly|before|later|it|after (?:that|"
            r"this|which))\b|<B\d>"
        )
        self._pace = 0.0 if self.has(r"\b(?:from|at) rest\b|\bstationary\b") else None
        found: list[tuple[str, float]] = []
        self._lasting = []
        used: list[tuple[str, str]] = []
        waiting = ""
        for piece in cut(apart, text):
            waiting = f"{waiting} {piece}".strip()
            rate = self._stage_rate(waiting)
            if rate is None:
                if len(self.marks("T", waiting)) > 1 or len(self.marks("C", waiting)) > 1:
                    return []
                if not any(self.marks(kind, waiting) for kind in "VTLC"):
                    waiting = (
                        "" if not search(r"\baccelerat|\bspeed|\bslow|\bbrak", waiting) else waiting
                    )
                continue
            name = "steady" if not rate else "speeding up" if rate > 0 else "slowing down"
            if (
                rate > 0
                and search(r"\b(?:slow|decelerat|retard|brak|decreas)", waiting)
                or rate < 0
                and search(r"\b(?:accelerat|speed(?:s|ing)\b|increas)", waiting)
            ):
                return []
            found.append((name, float(f"{rate:.10g}")))
            self._lasting.append({self.quantity(m).value for m in self.marks("T", waiting)})
            used += [(m, name) for kind in "VTLC" for m in self.marks(kind, waiting)]
            waiting = ""
        if any(self.marks(kind, waiting) for kind in "VTLC"):
            return []
        if len(found) < 2 or not self._all_told({m for m, _ in used}):
            return []
        for mark, name in used:
            self.use(mark, f"while it is {name}" if name != "steady" else "at constant speed")
        return found

    def _all_told(self, used: set[str]) -> bool:
        """Whether every speed, time, distance and acceleration belongs to a stage, or repeats one that does."""
        known = {(m[1], self.quantity(m).value) for m in used}
        left = [m for kind in "VTLC" for m in self.numbered(kind) if m not in used]
        for mark in left:
            if (mark[1], self.quantity(mark).value) not in known:
                return False
        for mark in left:
            self.use(mark, "the same moment again")
        return True

    #: How long each stage of a journey takes.
    _lasting: list[set[float | None]] = []

    #: The speed at the end of the stage that was read last, while a journey is taken apart.
    _pace: float | None = None

    def _stage_rate(self, clause: str) -> float | None:
        """The acceleration of one stage, or None while its words do not settle it."""
        values = {kind: self.marks(kind, clause) for kind in "VTLC"}
        if any(len(marks) > (2 if kind == "V" else 1) for kind, marks in values.items()):
            return None
        size = {k: [self.quantity(m).value or 0.0 for m in marks] for k, marks in values.items()}
        speeds = size["V"]
        time = size["T"][0] if size["T"] else None
        stops = search(r"\bto (?:rest|a (?:stop|halt|standstill))\b|\bstops?\b", clause) is not None
        changes = search(
            r"\b(?:accelerat|decelerat|slow|speed(?:s|ing)\b|brak|retard|increas|decreas|reach|gain|pick\w* up)",
            clause,
        )
        steady = search(
            rf"{STEADY}|\b(?:this|that|the same) (?:constant |steady )?speed|\bkeep\w* (?:its|the) speed|"
            r"\b(?:mov|run|travel|continu|go)\w* (?:on )?(?:steadily|uniformly)\b",
            clause,
        )
        if size["C"]:
            if steady or search(STEADY, clause):
                return None
            rate = size["C"][0]
            if search(r"\b(?:slow|decelerat|retard|brak)|\bto rest\b", clause):
                rate = -rate
            if speeds or stops:
                self._pace = 0.0 if stops else speeds[-1]
            elif time is not None and self._pace is not None:
                self._pace += rate * time
            else:
                self._pace = None
            return rate
        if stops or changes and not steady:
            before = speeds[0] if len(speeds) == 2 else self._pace
            after = 0.0 if stops else speeds[-1] if speeds else None
            if before is None or after is None or steady and stops:
                return None
            if time:
                rate = (after - before) / time
            elif size["L"] and size["L"][0]:
                rate = (after**2 - before**2) / (2 * size["L"][0])
            else:
                return None
            if not rate:
                return None
            self._pace = after
            return rate
        going = search(
            r"\b(?:mov|run|travel|continu|go|ris|descend|ascend|keep|driv|cruis)\w*\b", clause
        )
        if steady and not changes or going and len(speeds) == 1 and speeds[0] == self._pace:
            if len(speeds) > 1 or speeds and self._pace not in (None, 0.0, speeds[0]):
                return None
            if search(r"\bfrom rest\b", clause):
                return None
            self._pace = speeds[0] if speeds else self._pace
            return 0.0
        return None

    def _journey_in_stages(
        self, head: str, keys: list[str], loose: bool
    ) -> tuple[str, list[str]] | None:
        """One problem for every stage of the journey that is asked for."""
        if len(self.numbered("T")) + len(self.numbered("C")) + len(self.numbered("L")) < 2:
            return None
        stages = self._stages()
        if not stages:
            return None
        text = swap(r"\b(?:slow\w*) down\b|\bspeed\w* up\b", "", self.text)
        up = search(
            r"\bup(?:wards?)?\b|\bascend\w*|\bris(?:es|ing)\b|\brais\w+|\blifted\b|\bhoist", text
        )
        down = search(r"\bdown(?:wards?)?\b|\bdescend\w*|\blower\w*|\bfall", text)
        if bool(up) == bool(down):
            raise self.refuse("Say whether it moves up or down.", f"{head}, a = 1.5 m/s² up")
        said = " ".join(ask.words for ask in self.asks) + " " + (self.own or self.sentences[-1])
        wanted = list(range(len(stages)))
        if not search(
            r"\b(?:each|every|all|both|three|two|throughout|stages|phases|parts|cases)\b", said
        ):
            order = {
                "first": 0,
                "second": 1,
                "third": 2,
                "last": len(stages) - 1,
                "final": len(stages) - 1,
            }
            named = {n for word, n in order.items() if search(rf"\b{word}\b", said)}
            times = {self.quantity(m).value for m in self.marks("T", said)}
            timed = [n for n, lasting in enumerate(self._lasting) if lasting & times]
            if len(times) == 1 and len(timed) == 1:
                named = set(timed)  # "during the next 7 s"
            kinds = {
                "steady": rf"{STEADY}|\b(?:top|full|maximum) speed\b",
                "slowing down": r"\b(?:slow|decelerat|brak|retard|coming to rest)",
                "speeding up": r"\b(?<!de)(?:accelerat|speeding|speeds? up|gains speed|starting)",
            }
            for kind, pattern in kinds.items():
                if search(pattern, said):
                    named |= {n for n, (name, _) in enumerate(stages) if name == kind}
            if not named and search(kinds["steady"], said):
                # "while it moves at top speed", between the two stages that were told.
                calm = f"constant speed {'up' if up else 'down'}" if loose else "constant speed"
                return f"{head}, {calm}", keys
            if not named or max(named) >= len(stages):
                raise self.refuse(
                    "This journey has several stages, and each has its own forces. Say for which stage, or "
                    "for each of them."
                )
            wanted = sorted(named)
        texts = []
        for n in wanted:
            name, rate = stages[n]
            way = "up" if (rate > 0) == bool(up) else "down"
            going = "up" if up else "down"
            moves = (
                f"a = {exact(abs(rate))} m/s² {way}"
                if rate
                else f"constant speed {going}"
                if loose
                else "constant speed"
            )
            texts.append((f"stage {n + 1}, {name}", f"{head}, {moves}"))
        self.also += [(label, f"{made}; find {' '.join(keys)}") for label, made in texts[1:]]
        shown = "; ".join(
            f"{n + 1}: {name}, {abs(rate):.4g} m/s²" for n, (name, rate) in enumerate(stages)
        )
        self.note(f"Each stage has its own acceleration, from its speeds and times. {shown}.")
        if len(texts) > 1:
            self.note(f"The first problem is {texts[0][0]}.")
        return texts[0][1], keys

    #: The one in a full lift whose force from the floor is asked for besides the tension.
    floor_mass: Quantity | None = None

    def lift(self) -> tuple[str, list[str]] | None:
        lifts = [
            n
            for n, thing in enumerate(self.things)
            if thing.noun in ("lift", "elevator", "hoist", "cage")
        ]
        inside = self.in_lift()
        if not lifts and not inside:
            return None
        if self.marks("S") or self.has(r"\bspring\b(?![- ](?:balance|scale))"):
            return self.spring()
        verb = r"\blift (?:force|from|of|on)\b|\b(?:will|to|can|could|must) lift\b"
        within = r"\b(?:in|inside|floor of) (?:an? |the )(?:[a-z]+ )?(?:lift|elevator)\b"
        goes = (
            r"\b(?:the|an?) (?:lift|elevator) (?:[a-z]+ )?(?:is|goes|going|mov\w+|accelerat\w+|decelerat\w+|"
            r"slow\w*|speed\w*|start\w*|ris\w+|descend\w*|ascend\w*|falls?|travel\w*|which|that|floor|has)\b"
        )
        flies = (
            r"\b(?:balloon|helicopter|aeroplane|airplane|plane|aircraft|glider|drone|bird|wings?|rocket|airship|"
            r"crane|magnet|jack)\b"
        )
        carries = any(self.things[n].noun in PEOPLE for n in range(len(self.things)))
        meant = self.has(goes) or carries and self.has(r"\bforce\b") and not self.has(flies)
        if not lifts and self.has(verb) and not self.has(within) and not meant:
            return None
        riders = [n for n in range(len(self.things)) if n not in lifts]
        if len(riders) > 1 and not lifts and self.has(r"\bhangs?\b|\bhanging\b|\bsuspended\b"):
            self.note("What hangs in the lift moves exactly as the lift does.")
            return None
        if len(riders) == 2 and not lifts:
            pair = self._on_top()
            tops = [n for n in riders if self.things[n].tags & {"upper", "top"}]
            top = pair[0] if pair else tops[0] if len(tops) == 1 else -1
            masses = [self.things[n].mass for n in riders]
            if top >= 0 and all(m is not None and m.value is not None for m in masses):
                asks_between = self.asked("C") is not None
                if asks_between:
                    self.note(
                        f"The force between the two is what holds up {self.name(top)}, so only the upper one "
                        "is looked at."
                    )
                    self.mass(1 - top if top in (0, 1) else riders[0])
                    riders = [top]
                elif self.asked("N", "F"):
                    total = sum(m.value or 0.0 for m in masses if m is not None)
                    for n in riders:
                        self.mass(n)
                    self.note("The two move together, so their masses were added.")
                    self.words.quantities.append(
                        Quantity("M", float(f"{total:.12g}"), 0, 0, use="mass of both")
                    )
                    both = self.words.quantities[-1]
                    self.things = [
                        replace(thing, mass=both) if n == riders[0] else thing
                        for n, thing in enumerate(self.things)
                    ]
                    riders = riders[:1]
        if (chosen := self._in_company(riders, lifts)) is not None:
            riders = [chosen]
        if len(riders) > 1:
            raise self.refuse(
                "There is more than one thing in the lift. Add their masses up, or ask "
                "about one of them."
            )
        if not riders:
            return self._empty_lift(lifts[0])
        rider = riders[0]
        said = []
        thing = self.things[rider]
        if thing.mass is None:
            self._weighed_at_rest(rider)
            thing = self.things[rider]
        mass = "?" if thing.mass is None or thing.mass.value is None else self.mass(rider)
        if thing.mass is not None and thing.mass.value is None:
            self.mass(rider)
            if self.asked("m") is None:
                raise self.refuse(
                    "A lift question needs numbers here. Try: 70 kg in lift, a = 1.5 m/s² up"
                )
        lifts = [n for n in lifts if self.things[n].mass is not None]
        if lifts:
            said.append(f"lift {self.mass(lifts[0])}")
        if mass != "?" and not self.marks("F") and self.floor_mass is None:
            wants = [
                "N" if key in ("F", "C") or key == "T" and not lifts else key
                for key in self.finds()
            ]
            wants = [key for key in dict.fromkeys(wants) if key in ("N", "T")]
            staged = (
                self._journey_in_stages(", ".join([f"{mass} in lift", *said]), wants, False)
                if wants
                else None
            )
            if staged is not None:
                return staged
        found = self.motion()
        way = self._lift_acceleration(found)
        forces = {self.force_role(mark): mark for mark in self.shown_forces(self.numbered("F"))}
        if way and self.own and self.asked("N", "F"):
            # "It reads 720 N. (b) What would it read if ...": the first reading is over.
            for role, mark in list(forces.items()):
                if role in ("normal", "applied") and mark not in self.own:
                    self.use(mark, "reading at another moment")
                    del forces[role]
        if way:
            said.append(way)
        hung = self.has(
            rf"<B{rider}>[^.<]{{0,40}}\b(?:hangs?|hanging|suspended)\b[^.<]{{0,40}}\b{STRING}\b"
        )
        if hung and not lifts and "tension" in forces:
            forces["normal"] = forces.pop("tension")
            self.note("The tension that holds up what hangs in the lift plays the part of N.")
        for role, mark in forces.items():
            cable = bool(search(rf"\b{STRING}\b", self.sentence_of(mark)))
            if role == "tension" or (role == "applied" and cable):
                if not lifts:
                    raise self.refuse(
                        "To use the tension in the cable, give the mass of the lift as well."
                    )
                said.append(f"T = {self.use(mark, 'tension in the cable')}")
            else:
                said.append(f"N = {self.use(mark, 'force from the floor')}")
        if not way and not forces:
            raise self.refuse(
                "Say how the lift moves: its acceleration, up or down, or that its "
                "speed is constant.",
                f"{mass if mass != '?' else '70 kg'} in lift, a = 1.5 m/s² up",
            )
        head = "? kg" if mass == "?" else mass
        keys = ["N" if key in ("F", "C", "m") and mass != "?" else key for key in self.finds()]
        if not lifts and "T" in keys:
            keys[keys.index("T")] = "N"
            self.note("The tension was read as the force that holds up what is in the lift.")
        if self.floor_mass is not None:
            moves = [clause for clause in said if not match_start(r"lift |T = ", clause)]
            if not moves:
                raise self.refuse(
                    "Say how the lift moves, to find the force on one of those in it."
                )
            self.also.append(
                ("floor", f"{', '.join([f'{self.floor_mass.shown} in lift', *moves])}; find N")
            )
            self.note("The force between one of them and the floor is a problem of its own.")
        return ", ".join([f"{head} in lift", *said]), list(dict.fromkeys(keys))

    def _weighed_at_rest(self, rider: int) -> None:
        """``At rest the scale reads 700 N``: that reading is the weight."""
        g = self.words.g or 9.8
        for mark in self.numbered("F"):
            if self.force_role(mark) != "normal" or not search(
                r"\b(?:at rest|stationary|not moving|standing still|stopped)\b",
                self.sentence_of(mark),
            ):
                continue
            quantity = self.quantity(mark)
            mass = float(f"{(quantity.value or 0.0) / g:.6g}")
            self.use(mark, "weight")
            self.note(
                f"At rest the reading {quantity.shown} is the weight: m = W/g = {mass:.4g} kg."
            )
            self.words.quantities.append(
                Quantity("M", mass, quantity.start, quantity.end, use="weight")
            )
            self.things = [
                replace(thing, mass=self.words.quantities[-1]) if n == rider else thing
                for n, thing in enumerate(self.things)
            ]
            self.text = self.text.replace(mark, "its weight")
            self.own = self.own.replace(mark, "its weight")
            self.sentences = [s.replace(mark, "its weight") for s in self.sentences]
            return

    def _empty_lift(self, index: int) -> tuple[str, list[str]]:
        """A lift on its cable, with nobody mentioned inside, is just a hanging mass."""
        if self.asked("T", "F") and not self.marks("F"):
            staged = self._journey_in_stages(f"{self.mass(index)} hanging, F = ? N up", ["F"], True)
            if staged is not None:
                return staged
        found = self.motion()
        forces = self.numbered("F")
        drags = [m for m in forces if self.force_role(m) in ("friction", "resistance")]
        pulls = [m for m in forces if m not in drags]
        said = [f"F = {self.use(m, 'tension in the cable')} up" for m in pulls] or ["F = ? N up"]
        said += [f"resistance = {self.use(m, 'resistance')}" for m in drags]
        if not pulls:
            if not self.heading("hanging") and (found.end or found.distance or found.acceleration):
                raise self.refuse(
                    "Say whether the lift moves up or down.",
                    f"{self.mass(index)} hanging, F = ? N up, a = 1.5 m/s² up",
                )
            way = self._lift_acceleration(found) or self.journey(
                found, self.heading("hanging") or "up"
            )
            if not way:
                raise self.refuse(
                    "Say how the lift moves: its acceleration, up or down, or that its "
                    "speed is constant."
                )
            said.append(
                way
                if way != "constant speed"
                else f"constant speed {self.heading('hanging') or 'up'}"
            )
        keys = ["F" if key == "T" else key for key in self.finds()]
        return ", ".join([f"{self.mass(index)} hanging", *said]), keys

    def _lift_acceleration(self, found: Motion) -> str:
        text = swap(r"\bslow\w* down\b", "slowing", swap(r"\bspeed\w* up\b", "speeding", self.text))
        up = bool(
            search(r"\bup\b|\bupwards?\b|\bascend\w*|\bris(?:es|ing)\b|\braised\b|\bgoing up", text)
        )
        down = bool(search(r"\bdown\b|\bdownwards?\b|\bdescend\w*|\blowered\b|\bfall\w*", text))
        falls = search(r"free(?:ly)?[ -]?fall|falls? freely|cable (?:breaks|snaps|is cut)", text)
        if falls and not found.acceleration:
            return f"a = {exact(self.words.g or 9.8)} m/s² down"
        if found.acceleration:
            near = search(
                r"\b(up|down)\w* (?:accelerat|decelerat)|(?:accelerat|decelerat)\w* "
                r"(?:[a-z]+ )?(up|down)",
                text,
            )
            sentence = swap(r"\bslow\w* down\b", "slowing", self.sentence_of(found.acceleration))
            sentence = swap(r"\bspeed\w* up\b", "speeding", sentence)
            here = set(listed(r"\b(up|down)(?:wards?)?\b", sentence))
            here |= {"up"} if search(r"\bascend|\brising|\brises", sentence) else set()
            here |= {"down"} if search(r"\bdescend", sentence) else set()
            slowing = found.slowing or bool(
                search(r"\bslowing|\bcom\w+ to (?:rest|a stop)|\bdecelerat", sentence)
            )
            if search(
                r"\b(?:upwards?|downwards?) acceleration|acceleration (?:is |of <C\d+> |"
                r"<C\d+> )?(?:directed |acting |vertically )*(?:up|down)",
                sentence,
            ):
                slowing = False
            if len(here) == 1:
                way = here.pop()
            elif near and len({near[1] or near[2]}) == 1 and not here:
                way = near[1] or near[2]
            elif up != down:
                way = "up" if up else "down"
            else:
                raise self.refuse("Say whether the lift is moving up or down.")
            if slowing:
                shown = {"up": "upwards", "down": "downwards"}[way]
                way = "down" if way == "up" else "up"
                self.note(f"Moving {shown} and slowing down means an acceleration {way}wards.")
            return f"a = {self.use(found.acceleration, 'acceleration of the lift')} {way}"
        if found.steady or (
            self.has(r"\bstationary\b|\bat rest\b|\bnot moving\b") and not found.time
        ):
            return "constant speed"
        known = self.known_count(found)
        if known >= 3 and up != down:
            made = self.journey(found, "up" if up else "down")
            values = journey_values(made)
            a = journey_acceleration(values)
            way = "up" if up else "down"
            if a < 0:
                way = "down" if up else "up"
            self.note(
                f"The speeds, distance and time give the lift's acceleration: "
                f"{abs(a):.4g} m/s² {way}."
            )
            return f"a = {exact(float(f'{abs(a):.10g}'))} m/s² {way}"
        return ""

    # ----- Movable pulley and the painter's platform ------------------------------------------

    def movable(self) -> tuple[str, list[str]] | None:
        example = "12 kg on movable pulley, F = ? N, constant speed"
        platform = [
            n
            for n, t in enumerate(self.things)
            if t.noun in ("platform", "cage", "chair", "stool", "cradle", "seat")
        ]
        person = [n for n, t in enumerate(self.things) if t.noun in PEOPLE]
        if (
            self.has(r"\bpulley\b")
            and person
            and self.has(
                r"\b(?:himself|herself|themselves)\b|<B\d> (?:holds|pulls)\b|\bpulls "
                r"(?:down )?on the"
            )
            and (
                platform
                or self.has(r"\b(?:platform|chair|cradle|seat|harness|scaffold|basket|bosun)")
            )
        ):
            return self._self_lift(person[0], platform)
        if not self.has(r"\b(?:movable|moveable|moving|second|lower) pulley\b"):
            return None
        if not self.has(r"\b(?:movable|moveable|moving) pulley\b"):
            return None
        if self.has(r"\btwo (?:movable|moveable|moving) pulleys|\bmovable pulleys"):
            raise self.refuse("Only one movable pulley can be solved here.", example)
        found = self.motion()
        carried = self.find(
            r"(?:movable|moveable|moving) pulley (?:that |which )?(?:carries|carrying|"
            r"supports|supporting|holds|"
            r"holding|with|and)[^.<]{0,20}(<B\d>)|(<B\d>)[^.<]{0,40}(?:hangs?|hanging|"
            r"hung|suspended|attached|"
            r"fixed|supported|carried)[^.<]{0,20}(?:movable|moveable|moving) pulley|"
            r"(?:from|to) (?:the |a |this )?(?:movable|moveable|moving) pulley[^.<]{0,30}(<B\d>)"
        )
        if carried is None:
            if len(self.things) != 1:
                raise self.refuse("Say which block hangs from the movable pulley.", example)
            load = 0
        else:
            load = int((carried[1] or carried[2] or carried[3])[2])
        rest = [
            n for n in range(len(self.things)) if n != load and self.things[n].noun not in PEOPLE
        ]
        head = f"{self.mass(load)} on movable pulley"
        if self.things[load].mass is None:
            raise self.refuse("Give the load on the movable pulley its mass.", example)
        if rest:
            if len(rest) > 1:
                raise self.refuse(
                    "A movable pulley can be joined to one other block here.", example
                )
            other = Row(rest[0])
            self._places([other], hang=True)
            self.frictions([other])
            self.assume_smooth([other])
            if self.numbered("F"):
                raise self.refuse(
                    "Forces on the blocks of a movable pulley are not supported.", example
                )
            return f"{head} — rope over pulley — {self.block(other)}", self.finds()
        said = []
        forces = self.numbered("F")
        if forces:
            said.append(f"F = {self.use(forces[0], 'pull on the rope')}")
        else:
            way = ""
            if found.acceleration:
                way = "down" if self.heading("hanging") == "down" else "up"
                said.append(f"a = {self.use(found.acceleration, 'acceleration of the load')} {way}")
            elif found.steady or self.has(AT_REST) or self.has(r"\b(?:raise|lift|hold|support)\b"):
                said.append("constant speed")
                if not found.steady:
                    self.note(
                        "The load was taken as moving steadily or held still, so "
                        "nothing accelerates."
                    )
            said.append("F = ? N")
        return ", ".join([head, *said]), ["F" if key == "T" else key for key in self.finds()]

    def _self_lift(self, person: int, platform: list[int]) -> tuple[str, list[str]]:
        """Someone on a platform who pulls the rope that holds it: two parts of rope hold both."""
        members = [person, *platform]
        if len(members) != len(self.things) or any(self.things[n].mass is None for n in members):
            raise self.refuse(
                "Give the masses of the person and the platform.",
                "90 kg on movable pulley, a = 0.4 m/s² up",
            )
        total = 0.0
        for n in members:
            quantity = self.things[n].mass
            assert quantity is not None
            if quantity.value is None:
                raise self.refuse("This needs numbers for the masses.")
            self.mass(n)
            total += quantity.value
        found = self.motion()
        said = [f"{exact(float(f'{total:.12g}'))} kg on movable pulley"]
        forces = self.numbered("F")
        if forces:
            said.append(f"F = {self.use(forces[0], 'pull on the rope')}")
        elif found.acceleration:
            way = "down" if self.heading("hanging") == "down" else "up"
            said.append(f"a = {self.use(found.acceleration, 'acceleration')} {way}")
        elif found.steady or self.has(AT_REST):
            said.append("constant speed")
        else:
            raise self.refuse(
                "Say how the platform moves: at constant speed, or with which acceleration."
            )
        self.note(
            "The rope holds the platform twice, once directly and once through the "
            "hands, so together they move like a load on a movable pulley."
        )
        return ", ".join(said), ["F" if key == "T" else key for key in self.finds()]

    # ----- On a lorry ------------------------------------------------------------------------

    def carried(self) -> tuple[str, list[str]] | None:
        vehicle = (
            r"(?:lorry|truck|pick-?up(?: truck)?|van|flatbed(?: truck)?|trailer|train|"
            r"wagon|carriage|cart|car|bus|trolley|vehicle|railway car|conveyor belt|conveyor|belt)"
        )
        front = self.find(
            rf"(?:front|vertical|side|end)(?: [a-z]+)? (?:face|surface|side|wall|"
            rf"end)? ?of (?:an? |the )(?:[a-z]+ )?(?:{vehicle}|<B\d>)"
        )
        bed = self.find(
            rf"\b(?:on|in) (?:the |a )?(?:[a-z-]+ ){{0,3}}?(?:bed|floor|back|deck|"
            rf"platform|flatbed|roof|dashboard|seat|tray)"
            rf"(?: of (?:an? |the )?(?:[a-z-]+ ){{0,2}}?{vehicle})\b|(?:rests?|lies|sits|"
            rf"placed|carried|carries|carrying|"
            rf"stands?|loaded|transport\w*|is|box|crate)[^.<]{{0,20}} (?:on|by) (?:an? |"
            rf"the )(?:[a-z-]+ ){{0,2}}?{vehicle}\b|"
            rf"{vehicle} (?:is )?(?:carr(?:ies|ying)|transport\w*|loaded with)|"
            rf"{vehicle}\b(?:[^<]|<[VCTL]\d+>){{0,90}}<B\d>,? (?:(?:that|which|is|lies|stands|"
            rf"rests|sits|lying|standing|resting|placed) )*"
            r"(?:on|in) (?:it\b|<B\?>|its (?:bed|floor|back)\b)"
        )
        moving = self.has(
            rf"\b{vehicle}\b[^.]{{0,70}}(?:accelerat|brak|decelerat|speed|slow|stop|start|moves|sets? off|"
            rf"pulls? (?:away|off)|reach|gain)|"
            rf"(?:accelerat|decelerat|retard)\w*[^.]{{0,40}}\b{vehicle}\b"
        )
        if not moving or not (front or bed) or self.has(r"\btow|\bpulley\b") or self.slope_angles():
            return None
        if len(self.things) != 1:
            raise self.refuse(
                "Here only the box may have a mass: the lorry's makes no difference.",
                "5 kg on lorry, μ = 0.35",
            )
        row = Row(0, place="floor")
        self.frictions([row])
        found = self.motion()
        head = "box" if self.things[0].mass is None else self.mass(0)
        if head != "box" and not head.endswith("kg"):
            head = "box"
        held = bool(front) and self.has(r"\bagainst\b|\bheld\b|\bfall|\bslip|\bslide down")
        said = [f"{head} on {'front of cart' if held else 'lorry'}", *self.friction_text(row)]
        if found.acceleration:
            said.append(f"a = {self.use(found.acceleration, 'acceleration of the vehicle')}")
        elif self.known_count(found) >= 3:
            values = journey_values(self.journey(found, "right"))
            a = abs(journey_acceleration(values))
            self.note(
                f"The speeds, distance and time give the vehicle's acceleration: {a:.4g} m/s²."
            )
            said.append(f"a = {exact(float(f'{a:.10g}'))} m/s²")
        elif self.friction_text(row) and self._stopping_speed(found):
            return ", ".join([*said, self._brakes(found)]), [
                "s" if key == "height" else key for key in self.finds()
            ]
        elif not self.friction_text(row):
            raise self.refuse(
                "Give the friction, the acceleration of the vehicle, or both.",
                "box on lorry, μ = 0.35",
            )
        if self.numbered("F"):
            raise self.refuse(
                "A push on a box in a moving vehicle is not supported.", "box on lorry, μ = 0.35"
            )
        keys = self.finds()
        if "s" in keys or "t" in keys or "v" in keys:
            raise self.refuse(
                "Give the speed from which the vehicle brakes, to find the distance or the time in "
                "which it stops.",
                f"{', '.join(said[:2])}, brakes from 15 m/s",
            )
        return ", ".join(said), keys

    def _stopping_speed(self, found: Motion) -> str:
        """The speed of a vehicle that stops, or that starts from rest, as fast as its load allows."""
        if self.asked("s", "t") is None:
            return ""
        for one, other in ((found.start, found.end), (found.end, found.start)):
            if one not in ("", "0") and other == "0":
                return one
        if found.start not in ("", "0") and self.has(r"\b(?:stop|brak|halt)\w*"):
            return found.start
        return ""

    def _brakes(self, found: Motion) -> str:
        speed = self._stopping_speed(found)
        if speed == found.end:
            self.note(
                "Speeding up from rest as fast as the load allows takes the same time and distance as "
                "braking to rest from that speed, so it is written as braking."
            )
        return f"brakes from {self.use(speed, 'speed of the vehicle')}"

    # ----- One block on another ----------------------------------------------------------------

    def stack(self) -> tuple[str, list[str]] | None:
        example = "2 kg on top of 6 kg, μ = 0.4 between, F = 20 N on bottom"
        found_pair = self._on_top()
        if (
            found_pair is None
            and self.has(r"\bhang\w*|\bceiling\b|\bsuspended\b")
            and self.has(STRING)
        ):
            return None
        word = self.has(
            r"\bon top of\b|\bstacked\b|\bupper (?:block|box|slab)|\btop (?:block|box)\b|"
            r"<upper>|<top>"
        )
        if found_pair is None and not word:
            return None
        if (
            found_pair is None
            and self.slope_angles()
            and self.has(rf"\b(?:{STRING}|{ROD_WORDS})\b")
        ):
            return None  # "The upper one" of two that are tied together on a slope.
        if self.has(r"\bpulley\b") or len(self.things) == 1:
            if len(self.things) > 1:
                raise self.refuse("Stacked blocks joined over a pulley are not supported.", example)
            return None
        if len(self.things) != 2:
            raise self.refuse(
                "Only one block on top of one other can be solved, not three.", example
            )
        if found_pair is not None:
            top, bottom = found_pair
        else:
            tagged = [n for n, t in enumerate(self.things) if t.tags & {"upper", "top"}]
            if len(tagged) != 1:
                raise self.refuse("Say which block is on top of which.", example)
            top, bottom = tagged[0], 1 - tagged[0]
        if top == bottom:
            return None
        for n in (top, bottom):
            quantity = self.things[n].mass
            if quantity is None or quantity.value is None:
                raise self.refuse("Stacked blocks need both masses as numbers.", example)
        said = [f"{self.mass(top)} on top of {self.mass(bottom)}"]
        said += self._stack_friction(top, bottom, example)
        text = swap(
            "<upper>|<top>", f"<B{top}>", swap("<lower>|<bottom>", f"<B{bottom}>", self.text)
        )
        if self.has(r"\btied\b|\battached\b[^.]{0,30}\bwall|\bfastened\b|\bwall\b"):
            said.append("tied to wall")
        found = self.motion()
        forces = [m for m in self.numbered("F") if self.force_role(m) == "applied"]
        if found.steady:
            said.append("constant speed")
            for mark in forces:
                raise self.refuse(
                    f"The {self.quantity(mark).shown} force is not needed at constant "
                    f"speed. Leave one out."
                )
        else:
            size = self.use(forces[0], "force on the blocks") if forces else "? N"
            if len(forces) > 1:
                raise self.refuse("Only one force can act on stacked blocks here.", example)
            where = self._stack_owner(text, forces[0] if forces else "", top, bottom)
            if not where:
                raise self.refuse(
                    "Say whether the force acts on the upper or the lower block.", example
                )
            if not forces and self.asked("F") is None and self.asked("a") is None:
                raise self.refuse(
                    "Give the force on the blocks, or ask for the largest one.", example
                )
            said.append(f"F = {size} on {where}")
        if found.acceleration:
            raise self.refuse(
                "For stacked blocks, give the force instead of the acceleration.", example
            )
        return ", ".join(said), self.finds()

    def _on_top(self) -> tuple[int, int] | None:
        """Which body lies on which, whatever word says so: rests, kept, balanced, riding on."""
        if len(self.things) == 2 and not self.has(
            rf"\b(?:{STRING}|{ROD_WORDS})\b|\bhang|\bpulley|\bslope|\bincline|\bramp\b|\bcontact\b|\btouch"
        ):
            high = [n for n, thing in enumerate(self.things) if "upper" in thing.tags]
            low = [n for n, thing in enumerate(self.things) if "lower" in thing.tags]
            if len(high) == 1 == len(low) and high != low:
                return high[0], low[0]
        spot = (
            r"(?:on|upon|atop|onto)(?: to)?(?: the)?(?: (?:very )?top| upper)?(?: surface| face| "
            r"side)?(?: of)?(?: the)?"
        )
        # Words that make "on" the object of a force: "A pushes on B".
        other = (
            r"(?:force|forces|push\w*|pull\w*|exert\w*|acts?|acting|appl\w+|friction\w*|tension|"
            r"press\w*|hang\w*|hung|suspended|dangl\w*|tied|attached|contact|does|do|the|by|with|"
            r"between|and|or|must|to|for|from|against|towards|over)"
        )
        pattern = (
            rf"(<B\d>),?((?: (?!{other}\b)[a-z-]+){{0,6}}) {spot} (<B\d>)|"
            rf"\b(?:plac|put|rest|set|lay|laid|balanc|kee?p|leav|drop|lower|stack|stand)\w* (<B\d>)"
            rf"()(?: (?:gently|carefully|so that))? {spot} (<B\d>)"
        )
        for said in every(pattern, self.text):
            before = self.text[max(0, said.start() - 60) : said.start()]
            if search(
                r"\b(?:by|exert\w*|force|friction|push\w*|pull\w*|reaction|between)\b[^.<]*$",
                before,
            ):
                continue  # "the force exerted by A on B"
            on, under_it = (mark for mark in said.groups() if mark and mark[0] == "<")
            if on != under_it:
                return int(on[2]), int(under_it[2])
        under = self.find(
            r"(<B\d>)[^.<]{0,60}(?:on top of (?:it|which|this)|on it|on which|supports|carries|carrying|"
            r"supporting|holds|with|has)(?: [a-z]+){0,3} (<B\d>)(?: (?:is |are |now )?(?:on top|rest\w*|"
            r"plac\w*|sit\w*|lying|balanced|kept|on it|stands?|standing|stacked)|(?<=on which <B\d>))|"
            r"(<B\d>)[^.<]{0,20} on which [^.<]{0,20}(<B\d>)|"
            rf"\b{spot} (<B\d>) (?:is|sits|lies|rests|stands|there is|we place|is placed)(?: "
            rf"[a-z]+){{0,2}} (<B\d>)|"
            r"(<B\d>) (?:carries|supports) (<B\d>)"
        )
        if under:
            under_it, on = (mark for mark in under.groups() if mark)
            if on != under_it:
                return int(on[2]), int(under_it[2])
        return None

    def _stack_owner(self, text: str, mark: str, top: int, bottom: int) -> str:
        """Whether the force acts on the top or the bottom block."""
        spots = r"(?:on|to|pulls?|pushes|pulling|pushing|push|pull|drags?|moves?) (?:the )?<B(\d)>"
        for sentence in (
            s
            for s in cut(r"(?<=[.?!]) ", text)
            if (mark in s if mark else search(r"force|pull|push", s))
        ):
            _, _, after = sentence.partition(mark) if mark else ("", "", sentence)
            found = (
                search(spots, after)
                or search(spots, sentence)
                or search(
                    r"<B(\d)>[^.<]{0,60}(?:is|being) (?:now )?(?:pulled|pushed|dragged|subjected)",
                    sentence,
                )
            )
            if found and int(found[1]) in (top, bottom):
                return "top" if int(found[1]) == top else "bottom"
        return ""

    def _stack_friction(self, top: int, bottom: int, example: str) -> list[str]:
        """Friction between the blocks, and with the floor when that is not smooth."""
        between: dict[str, str] = {}
        floor: dict[str, str] = {}
        everywhere = self.has(
            r"\b(?:all|both|every|each)(?: the)?(?: (?:pairs? of|sets? "
            r"of))? ?(?:surfaces?|contacts?)"
        )
        for mark in self.marks("K"):
            if self.quantity(mark).value is None:
                raise self.refuse("Stacked blocks need the friction as a number.", example)
            before, after = self.around(mark)
            # Only the words since the previous coefficient speak about this one.
            before = cut(r"<K\d+>", before)[-1] or before
            # "..., and friction with the floor may be neglected" is about something else.
            after = cut(r"[,;]? (?:and|while|but) (?=(?:the |any )?friction)", after)[0]
            whole = f"{before} {after.split('<K')[0]}"
            ground = search(
                rf"(?:and|with|on) (?:the |a )?(?:[a-z]+ )?(?:{SURFACE})\b", whole
            ) and not search(r"between (?:the )?(?:<B\*>|<B\d> and <B\d>|blocks|them)", whole)
            side = self.quantity(mark).side
            shown = self.use(mark, "coefficient of friction")
            if everywhere and search(r"\b(?:all|both|every|each)\b", self.sentence_of(mark)):
                between[side] = floor[side] = shown
            elif ground:
                floor[side] = shown
            else:
                between[side] = shown
        if not between:
            raise self.refuse("Give the friction between the two blocks.", example)
        smooth = self.has(
            rf"\b(?:smooth|frictionless)(?: [a-z]+)? {SURFACE}|{SURFACE} is (?:smooth|"
            rf"frictionless)|\bfriction\b[^.;]*\b{SURFACE}\b[^.;]*\b(?:negligible|neglected|ignored)\b|"
            rf"\bfriction (?:of|with|on|at) the {SURFACE} is negligible"
        )
        if not floor and not smooth:
            if self.has(rf"\brough(?: [a-z]+)? {SURFACE}"):
                raise self.refuse("Give the friction with the floor as well.", example)
            self.note("No friction with the floor was mentioned, so the floor was taken as smooth.")
        said = []
        if any("" in values and len(values) > 1 for values in (between, floor)):
            raise self.refuse(
                "There are several coefficients of friction here. Say for each one which surfaces it belongs to.",
                example,
            )
        for values, where in ((between, "between"), (floor, "with floor")):
            if "s" in values and "k" in values:
                said += [f"μs = {values['s']} {where}", f"μk = {values['k']} {where}"]
            elif values:
                said.append(f"μ = {next(iter(values.values()))} {where}")
        return said

    # ----- Pressed against a wall ------------------------------------------------------------------

    def wall(self) -> tuple[str, list[str]] | None:
        upright = (
            r"\bvertical ((?:[a-z]+ )?(?:window|door|board|panel|surface|glass|side|pane|plate))\b"
        )
        if self.has(upright) and self.has(r"\bagainst\b|\bpress"):
            # A window or a door is as good as a wall.
            self.text = swap(upright, "vertical wall", self.text)
            self.sentences = [swap(upright, "vertical wall", said) for said in self.sentences]
            self.own = swap(upright, "vertical wall", self.own)
        pressed = self.has(
            r"\b(?:against|to|on|up|down|with|along) (?:an? |the )(?:[a-z]+ ){0,3}?wall\b"
        ) and self.has(
            r"\bagainst (?:an? |the )(?:[a-z]+ ){0,3}?wall\b|\b(?:vertical|rough|smooth) "
            r"wall\b|\bpress|\bslid\w* down (?:the|a) (?:[a-z]+ )?wall|"
            r"\b(?:push|mov|slid)\w* (?:<B\d> )?(?:up|down) (?:along )?(?:the|a) (?:[a-z]+ )?wall"
        )
        if not pressed or self.has(
            r"\b(?:attached|tied|fixed|fastened|connected|anchored) to (?:an? |the "
            r")(?:[a-z]+ )?wall|\bpulley|\b(?:slope|incline|ramp|hill|wedge)\b"
        ):
            return None
        example = "1.5 kg on wall, μ = 0.4, F = ? N into, at rest"
        if len(self.things) != 1:
            raise self.refuse("Only one block pressed against a wall can be solved.", example)
        row = Row(0, place="wall")
        self.frictions([row])
        found = self.motion()
        ask_mu = self.asked("μ") is not None and not self.friction_text(row)
        ask_mass = self.asked("m") is not None and (
            self.things[0].mass is None or self.things[0].mass.value is None
        )
        said = [f"{self.head(0, ask_mass)} on wall", *self.friction_text(row, ask_mu)]
        known = self.numbered("F")
        letters = [m for m in self.marks("F") if m not in known]
        for mark in known:
            role = self.force_role(mark)
            sentence = self.sentence_of(mark)
            if role in ("friction", "resistance"):
                raise self.refuse("Give the friction with the wall as a coefficient.", example)
            vertical = search(
                r"\bvertical(?:ly)? (?:force|upward|up\b)|\bupward (?:force|push)|"
                r"\bvertically upwards?",
                sentence,
            )
            aimed = any(self.angle_role(a).startswith("force") for a in self.marks("A"))
            if vertical and not aimed and len(known) > 1:
                said.append(f"F = {self.use(mark, 'upward force')} up")
            else:
                said.append(f"F = {self.use(mark, 'force on the block')} into{self._wall_angle()}")
        unknown_force = not known
        if unknown_force:
            letter = self.quantity(letters[0]).letter if letters else "F"
            for mark in letters:
                self.use(mark, "force to find")
            said.append(f"{letter if letter in 'PQX' else 'F'} = ? N into{self._wall_angle()}")
        if (
            not ask_mu
            and not self.friction_text(row)
            and known
            and self.asked("f")
            and self.has(AT_REST)
            and not self.marks("A")
        ):
            # What holds it at rest does not depend on how rough the wall is.
            said.append("friction = ? N, at rest")
            return ", ".join(said), self.finds()
        if not ask_mu and not self.friction_text(row):
            raise self.refuse("Give the coefficient of friction with the wall.", example)
        if unknown_force or ask_mu or ask_mass:
            up = self.has(rf"(?:{SLIP})[^.]{{0,24}}\bup")
            if found.acceleration:
                way = "up" if self.has(r"\baccelerat\w* up") else "down"
                said.append(f"a = {self.use(found.acceleration, 'acceleration')} {way}")
            elif found.steady:
                way = (
                    "up"
                    if self.has(
                        r"\bup (?:along )?(?:the|a) (?:[a-z]+ )?wall|\bupwards at|\bpush\w* (?:<B\d> )?up\b"
                    )
                    else "down"
                )
                said.append(f"constant speed {way}")
            elif self.has(SLIP) and unknown_force and not (self.asked("F") or Ask("")).limit:
                said.append(f"about to slip {'up' if up else 'down'}")
            elif ask_mu or ask_mass:
                said.append(
                    "about to slip down"
                    if self.has(SLIP) or (self.asked("μ", "m") or Ask("")).limit or ask_mass
                    else "at rest"
                )
            else:
                said.append("at rest")
        return ", ".join(said), self.finds()

    def _wall_angle(self) -> str:
        found = [a for a in self.marks("A")]
        if not found:
            return ""
        if len(found) > 1:
            raise self.refuse("Two angles are given for the force on the wall. Keep one.")
        before, after = self.around(found[0])
        near = f"{before[-90:]} {after[:60]}"
        shown = self.use(found[0], "angle of the force")
        down = bool(search(r"\bbelow\b|\bdownwards?\b", near))
        up = bool(search(r"\babove\b|\bupwards?\b", near))
        if not up and not down:
            raise self.refuse("Say whether the push on the wall points upwards or downwards.")
        quantity = self.quantity(found[0])
        if (
            match_start(r" ?(?:to|with|from) the (?:vertical|wall)", after)
            and quantity.value is not None
        ):
            turned = exact(round(90 - quantity.value, 10)) + "°"
            self.note(f"{shown} to the vertical is {turned} to the horizontal.")
            shown = turned
        return f" at {shown} {'below' if down else 'above'}"
