"""One block on its own, and the choice between all the situations."""

from __future__ import annotations

import math
from dataclasses import replace

from mechanicscanvas.formatting import exact

from .notation import parse
from .reading_requests import SLOPE, SURFACE, Ask
from .reading_scene import AT_REST, ENGINES, REMOVED, SLIP, STEADY, Motion, Row
from .reading_special import Specials
from .words import (
    COUNTS,
    MANY,
    NOUNS,
    PEOPLE,
    STRING,
    Quantity,
    cut,
    match_start,
    search,
    sentences,
    swap,
)


class Situation(Specials):
    """Reads one part of a question: ``read`` tries one situation after the other."""

    # ----- Which situation -----------------------------------------------------------------

    def read(self) -> tuple[str, list[str]]:
        """The problem in the exact notation and what to find."""
        if not self.asks and not self.yes_no:
            raise self.refuse(
                "I could not see what to find. Add a sentence such as: Find the acceleration."
            )
        if any(search(r"\bapart\b|\bdistance between\b", ask.words) for ask in self.asks):
            raise self.refuse(
                "This works out how far each block moves, not how far apart they are. Ask for the "
                "distance each one moves."
            )
        if (parts := self.components()) is not None:
            return parts
        if self.missed:
            self.note("One request was not understood, so only the others are answered.")
        if self.meets():
            for ask in self.asks:
                if ask.key == "?resultant force":
                    ask.key = "F"
        for ask in self.asks:
            if ask.key != "?resultant force" or len(self.things) != 1:
                continue
            rubs = bool(self.marks("K") or self.asked("μ", "f")) or self.has(
                r"\bfriction\b(?!less)|\bskid"
            )
            level = not self.slope_angles() and not self.has(r"\bfall|\bvertical|\bhang")
            if self.has(r"\bbrak\w* force") and not self.asked("μ"):
                rubs = False
            if (
                level
                and rubs
                and not self.numbered("F")
                and (
                    self.has(REMOVED)
                    or self.has(r"\b(?:skid\w*|slid\w*|brak\w*|stops?|to rest|slow\w*)\b")
                )
            ):
                ask.key = "f"
                self.note(
                    "Friction is the only force along the way it moves, so it is the net force."
                )
            elif not self.marks("F") and not self.marks("K") and level:
                ask.key = "F"
                self.note(
                    "The resultant force was read as one single force with nothing against it."
                )
        for ask in self.asks:
            if ask.key != "?resultant force":
                continue
            named = [int(mark[2]) for mark in ask.marks if match_start(r"<B\d>", mark)]
            if len(self.things) == 1 or len(set(named)) == 1:
                self.wants_net.append(named[0] if named else 0)
        unsupported = [ask.key[1:] for ask in self.asks if ask.key.startswith("?")]
        self.asks = [ask for ask in self.asks if not ask.key.startswith("?")]
        if unsupported:
            if not self.asks and set(unsupported) == {"resultant force"} and self.wants_net:
                self.asks = [Ask("a")]
            if not self.asks:
                raise self.refuse(
                    f"This asks for the {unsupported[0]}, which this app does not work "
                    f"out. It finds "
                    "accelerations, forces, speeds and distances."
                )
            left = [what for what in unsupported if what != "resultant force" or not self.wants_net]
            if left:
                self.note(f"The {' and the '.join(left)} is not worked out here.")
        self._riders()
        self._bystander()
        for situation in (
            self.lift,
            self.movable,
            self.carried,
            self.stack,
            self.knot,
            self.spring,
            self.wall,
            self.row,
            self.single,
        ):
            made = situation()
            if made is not None:
                return made
        raise self.refuse("I could not tell what is going on in this question.")

    def _riders(self) -> None:
        """``A 24 kg child sits on a 6 kg toboggan``: they move as one body."""
        gone = self.find(
            r"\b(?:is|are) (?:then |now |suddenly )?(?:thrown|dropped|jettisoned|released|pushed|let)(?: out| off| "
            r"overboard| away| from (?:the|it)(?: [a-z]+)?)+\b"
        )
        if gone and len(self.things) > 1 and self.has(r"\b(?:ballast|sandbags?|cargo|sacks?)\b"):
            raise self.refuse(
                f"Something {gone[0]} here, so the mass changes. Ask about the time after that, with the mass "
                "that is left."
            )
        self._merge_loads()
        if len(self.things) != 2 or self.has(
            r"\bpulley|\blift\b(?! force)|\belevator\b|\bscales?\b|\bhimself\b|\bherself\b|\bplatform\b"
        ):
            return
        pair = self._on_top()
        if pair is None:
            rides = self.find(
                r"(<B\d>),? (?:who )?(?:is )?(?:rid(?:es|ing)|driv(?:es|ing)|cycl(?:es|ing) on|sits "
                r"in|sitting in|"
                r"is in|wears|wearing|carries|carrying|holds|holding) (<B\d>)"
            )
            if rides is None or rides[1] == rides[2]:
                return
            pair = int(rides[1][2]), int(rides[2][2])
            if search(r"carr|hold|wear", rides[0]) and self.things[pair[0]].noun not in PEOPLE:
                pair = pair[1], pair[0]
        top, bottom = pair
        carriers = {
            "sled", "sledge", "toboggan", "sleigh", "bicycle", "bike", "motorcycle", "motorbike", "scooter",
            "skateboard", "cart", "trolley", "wheelbarrow", "car", "buggy", "pram", "pushchair", "snowmobile",
            "truck", "lorry", "van", "pickup", "wagon", "tractor", "raft", "canoe", "minibus", "bus",
            "go-kart", "kart", "backpack", "rucksack", "bag", "boat", "chair", "stretcher", "wheelchair",
        }  # fmt: skip
        nouns = self.things[top].noun, self.things[bottom].noun
        if {"lift", "elevator", "hoist", "cage", "platform"} & set(nouns):
            return
        together = self.has(
            r"\btogether\b|\bwithout (?:slipping|sliding)\b|\bnot (?:slip|slide)\b|"
            r"\bas one\b|\bas a (?:unit|single body)\b|\bat the same (?:speed|acceleration)\b"
        )
        # The only friction that is given is the one under both of them.
        one_floor = (
            (self.asked("μ") is not None or self.marks("K"))
            and all(self._under_both(mark, top, bottom) for mark in self.marks("K"))
            and (
                together
                or self.has(STEADY)
                and self.has(
                    rf"\bbetween (?:<B{bottom}>|<lower>|<bottom>) and the (?:[a-z]+ )?{SURFACE}"
                )
            )
            and not (self.asked("μ") and not self.marks("K") and not self.has(STEADY))
        )
        resting = (
            not self.marks("K")
            and not self.marks("F")
            and {ask.key for ask in self.asks} == {"N"}
            and any(search(rf"\b{SURFACE}\b", ask.words) for ask in self.asks)
        )
        glued = (
            one_floor
            or resting
            or (
                not self.marks("K")
                and (not self.asked("f", "C") or together and self.asked("C") is None)
                and self.has(
                    r"\b(?:not|without) (?:slip|slid|mov)\w*|\btogether\b|\bstays? (?:on|in place)"
                )
            )
        )
        if not (glued or nouns[0] in PEOPLE or nouns[1] in carriers and not self.marks("K")):
            return
        if (
            not one_floor
            and not (together and self.asked("f") and not self.marks("K"))
            and self.has(rf"\bbetween (?:<B{top}> and <B{bottom}>|<B{bottom}> and <B{top}>|<B\*>)")
        ):
            return
        self._merge(top, bottom)

    def _under_both(self, mark: str, top: int, bottom: int) -> bool:
        """Whether a coefficient is the one with the floor, and not the one between the two."""
        near = self.near(mark)
        pair = search(
            r"\bbetween (?:the )?(?:two )?(?:<B\*>|<B\d>,? and (?:the )?<B\d>|blocks|boxes|them\b|bodies|"
            r"two\b)|\ball surfaces|\bboth surfaces|\beach other",
            near,
        )
        floor = search(
            rf"\b(?:with|and|on|of|under|over) (?:the |a |its )?(?:[a-z]+ ){{0,2}}?{SURFACE}\b",
            near,
        )
        return bool(floor and not pair)

    def _merge_loads(self) -> None:
        """What rides in a vehicle that pulls or carries more: ``a car with four passengers tows ...``."""
        if self.in_lift() or any(
            t.noun in ("lift", "elevator", "hoist", "cage") for t in self.things
        ):
            return
        for n in range(len(self.things) - 1):
            pair = self._load_pair(n > 0)
            if pair is None or not self._merge(*pair):
                return

    def _load_pair(self, merged: bool) -> tuple[int, int] | None:
        """A load that was counted, or the driver of a vehicle, and what it rides on."""
        vehicle = (
            *ENGINES,
            "sled",
            "sledge",
            "toboggan",
            "sleigh",
            "trolley",
            "cart",
            "wagon",
            "trailer",
            "raft",
        )
        loose = not self.marks("K") and self.asked("C", "f") is None
        for top, thing in enumerate(self.things):
            counted = thing.mass is not None and thing.mass.count
            person = thing.noun in PEOPLE and (len(self.things) > 2 or merged)
            cargo = (len(self.things) > 2 or merged) and loose and thing.noun not in vehicle
            if not (counted or person or cargo):
                continue
            on = search(
                rf"<B{top}>(?:(?:,? and|,) <B\d>)*[^.;<]{{0,30}}\b(?:in|inside|on|onto|into|aboard|driv(?:es|ing)|"
                rf"rid(?:es|ing))(?: (?:top|board))?(?: of)?(?: the| an?)? <B(\d)>",
                self.text,
            )
            words = r"carr\w+|contain\w*|loaded|laden|transport\w*"
            if counted or person:
                words += r"|with|and|hold\w*|has|having|including|driven by|support\w*"
            under = search(
                rf"<B(\d)>(?:[^.;<]|"
                rf"<B\*>){{0,40}}\b(?:{words})(?: [a-z]+){{0,2}} (?:<B\*>,? (?:one of )?)?(?:<B\d>(?:, and "
                rf"|, | and ))*<B{top}>",
                self.text,
            )
            told = [int(m[1]) for m in (on, under) if m and int(m[1]) != top]
            if not told and counted and len(self.things) == 2:
                told = [1 - top]
            if (
                told
                and cargo
                and not (counted or person)
                and self.things[told[0]].noun not in vehicle
            ):
                continue
            if told and self.things[told[0]].noun not in PEOPLE:
                return top, told[0]
        return None

    def _merge(self, top: int, bottom: int) -> bool:
        """Two bodies that move as one become one body. The others keep their order."""
        masses = [self.things[n].mass for n in (top, bottom)]
        if any(mass is None or mass.value is None for mass in masses):
            return False
        one, two = (mass for mass in masses if mass is not None)
        whole = float(f"{(one.value or 0.0) + (two.value or 0.0):.12g}")
        for n in (top, bottom):
            self.mass(n)
        self.words.quantities.append(Quantity("M", whole, two.start, two.end))
        self.note(
            f"{self.name(top).capitalize()} and {self.name(bottom)} were taken as moving together: "
            f"{one.shown} + {two.shown} = {exact(whole)} kg."
        )
        rubs = self.asked("f")
        if rubs and (
            f"<B{top}>" in rubs.words or not self.has(r"\bfloor\b[^.]*\bfriction|\brough\b")
        ):
            # "Find the friction on the box": it is what makes the upper one go along.
            owner = "bottom"
            if marks := [m for m in self.numbered("F") if self.force_role(m) == "applied"]:
                named = swap("<upper>|<top>", f"<B{top}>", self.text)
                named = swap("<lower>|<bottom>", f"<B{bottom}>", named)
                owner = self._stack_owner(named, marks[0], top, bottom) or "bottom"
            # The friction takes along the one that nobody pulls.
            self.rider = one.shown if owner == "bottom" else two.shown
            self.asks = [ask for ask in self.asks if ask.key != "f"] or [Ask("a")]
        both = replace(self.things[bottom], mass=self.words.quantities[-1])
        kept = [n for n in range(len(self.things)) if n != top]
        place = {n: kept.index(bottom if n == top else n) for n in range(len(self.things))}
        self.things = [both if n == bottom else self.things[n] for n in kept]
        body = rf"<B(?:{top}|{bottom})>"
        if len(kept) == 1:
            body = r"(?:<B[\d*]>|<(?:upper|lower|top|bottom)>)"

        def joined(text: str) -> str:
            text = swap(rf"{body}(?:,? and {body})*", f"<B{bottom}>", text)
            return swap(r"<B(\d)>", lambda m: f"<B{place.get(int(m[1]), 0)}>", text)

        self.text, self.own = joined(self.text), joined(self.own)
        for ask in self.asks:
            ask.words = joined(ask.words)
            ask.marks = tuple(joined(mark) for mark in ask.marks)
        self.sentences = [self.text[a:b].strip() for a, b in sentences(self.text)]
        return True

    def _bystander(self) -> None:
        """``A 70 kg man pushes a 40 kg crate``: his mass does not matter."""
        people = [n for n, thing in enumerate(self.things) if thing.noun in PEOPLE]
        if len(self.things) != 2 or len(people) != 1:
            return
        who, other = people[0], 1 - people[0]
        acts = self.has(
            rf"<B{who}> (?:(?!(?:is|are|was|were|being|be)\b)[a-z]+ )?(?:is (?=[a-z]+ing\b))?(?:push|pull|rais|"
            rf"lift|drag|haul|hold|exert|appl|hoist|lower)\w*\b(?! (?:himself|herself))"
        )
        if not acts or self.has(
            r"\b(?:lift|elevator|platform|cradle|seat|himself|herself|stands? on|"
            r"standing on|sits? (?:on|in)|sitting (?:on|in)|rid\w+|climb\w*)\b(?! <B)"
        ):
            return
        mass = self.things[who].mass
        if mass is not None:
            self.mass(who)
            self.note(f"The mass of {self.name(who)} makes no difference here.")
        self.text = (
            self.text.replace(f"<B{who}>", f"the {self.things[who].noun}")
            .replace(f"<B{other}>", "<B0>")
            .replace("<B*>", "<B0>")
        )
        self.own = self.own.replace(f"<B{who}>", f"the {self.things[who].noun}").replace(
            f"<B{other}>", "<B0>"
        )
        self.things = [self.things[other]]
        self.sentences = [self.text[a:b].strip() for a, b in sentences(self.text)]

    # ----- One block -----------------------------------------------------------------------------------

    def single(self) -> tuple[str, list[str]]:
        if not self.things:
            raise self.refuse(
                "I could not find a block with a mass. Try: A 5 kg block rests on a slope of 30°…",
                "5 kg on slope 30°, μ = 0.2",
            )
        if len(self.things) > 1:
            raise self.refuse(
                "Say how the blocks are joined: by a rope, a rod, or touching each other."
            )
        slopes = self.slope_angles()
        row = Row(0)
        if self.has(r"\bagainst (?:the|a) (?:[a-z]+ )?ceiling\b"):
            pushes = self.numbered("F")
            if len(pushes) != 1 or slopes or not self.asked("N"):
                raise self.refuse(
                    "A block pressed against a ceiling is read only to find the normal force."
                )
            size = self.use(pushes[0], "force that presses it up")
            self.note("The force F that points down is the normal force from the ceiling.")
            return f"{self.head(0)} hanging, F = {size} up, F = ? N down, at rest", ["F"]
        row.place = self._single_place(slopes)
        if row.place == "slope":
            self._single_slope(row, slopes)
        self.frictions([row])
        both = self._static_and_kinetic(row)
        if both is not None:
            return both
        self._from_normal(row)
        self.removed = removed = self.after_removal()
        if row.place == "hanging" and self.asked("F", "T") and not self.marks("F") and not removed:
            staged = self._journey_in_stages(f"{self.head(0)} hanging, F = ? N up", ["F"], True)
            if staged is not None:
                return staged
        phases = self._phases() if removed else None
        if phases:
            self.only = phases[0]
            earlier = self.motion()
            self.only = phases[1]
            found = self.motion()
            found.start = found.start if found.start != "0" else ""
            found.steady = False
            self._speed_reached(row, earlier, found)
        else:
            two = self._two_pushes(row)
            if two is not None:
                return two
            found = self.motion()
        if not found.start and (letters := self.marks("V")) and not self.numbered("V"):
            found.start = letters[0]  # "It is given a speed v": the answer is a formula then.
        self._runs_out(row, found)
        first = self._speed_at_first(row, found)
        if first is not None:
            return first
        numbers = [
            m
            for m in self.marks("F")
            if self.quantity(m).value is not None or not self._letter_unknown(m)
        ]
        numbers = self.shown_forces(numbers)
        gone = search(REMOVED, self.text)
        if gone and not removed:
            for mark in list(numbers):
                if (
                    self.text.find(mark) > gone.start()
                    and self.force_role(mark) in ("resistance", "friction")
                    and search(
                        r"\b(?:onto|on to|reaches|enters|arrives|comes to|there)\b",
                        self.sentence_of(mark),
                    )
                ):
                    # "Then it runs onto a rough floor": not while the force still acts.
                    numbers.remove(mark)
                    self.use(mark, "resistance after the force has ended")
        if removed:
            numbers = self._coasting(row, found, numbers)
        limit = self.find(
            r"\b(?:break|snap|exceed|maximum tension|withstand|breaking|at most|no more than)"
        )
        numbers = self._steady_first(row, found, numbers)
        pushes = [m for m in numbers if self.force_role(m) in ("applied", "tension")]
        if len(pushes) > 1 and not self.has(
            r"\b(?:same (?:direction|way)|two|three|other|another|second|both|also|while|whilst|"
            r"opposite|left|right|opposing|"
            r"forwards?|backwards?|east|west|behind|and an?|together|thrust|same time|vertical(?:ly)?|"
            r"(?:push|press)\w* (?:<B0> )?down(?:wards?)?|against)\b"
        ):
            raise self.refuse(
                "Two forces are given, and it is not clear whether they act at the same time. Ask "
                "about one of them at a time."
            )
        drags = [m for m in numbers if self.force_role(m) in ("resistance", "friction")]
        if self.later and self.asked("res", "f") and drags and (found.steady or found.acceleration):
            # "Later it falls at constant speed. What is the resistance now?"
            numbers = [m for m in numbers if m not in drags]
            self.note(
                f"The resistance of {self.quantity(drags[0]).shown} belongs to the earlier moment."
            )
        best = self._best_angle(row, found)
        if best is not None:
            return best
        self.applied(row, self._from_several(row, numbers))
        self._tilt_unknown(row, found)
        if row.place == "hanging" and self.has(r"\bbalance\b|\bscales?\b"):
            # What a balance shows is the pull of what hangs from it.
            for ask in self.asks:
                ask.key = "T" if ask.key == "N" else ask.key
        keys = self._single_unknown(row, found, bool(limit))
        self._check_mass(row)
        self._not_alone(row)
        text, keys = self._single_text(row, found, keys)
        if self.rubbing:
            self._from_friction(row, text)
        return text, keys

    #: The friction force that is given when the coefficient is asked for.
    rubbing = ""

    def _from_friction(self, row: Row, text: str) -> None:
        """``It slides against a friction of 15 N. Find μ``: a problem of its own, with the acceleration."""
        from .worked import solve

        g = self.words.g
        made = solve(parse(text + (f"; g = {exact(g)}" if g is not None and g != 9.8 else "")))
        rate = next((a for a in made.answers if a.key == "a" and a.value is not None), None)
        way = search(r"\b(right|left|up|down)\b", rate.detail if rate else "")
        if rate is None or not rate.value or way is None:
            raise self.refuse(
                "Say how it moves, to find the coefficient of friction from the force."
            )
        said = [
            one for one in row.said if one != self.rubbing and not match_start(r"v = |goes ", one)
        ]
        place = f"on slope {row.angle}" if row.place == "slope" else "on floor"
        shown = ", ".join(
            [
                f"{self.head(0)} {place}",
                "μ = ?",
                *said,
                f"a = {exact(float(f'{rate.value:.8g}'))} m/s² {way[1]}",
            ]
        )
        self.also.append(("μ", f"{shown}; find μ"))
        self.note(
            "The coefficient of friction is a problem of its own, with the acceleration found first."
        )

    def _two_pushes(self, row: Row) -> tuple[str, list[str]] | None:
        """``50 N gives it 1.5 m/s² and 80 N gives it 3 m/s²``: the extra force gives the extra acceleration."""
        pushes, rates = self.numbered("F"), self.numbered("C")
        mass = self.things[0].mass
        if (
            row.place != "floor"
            or len(pushes) != 2
            or len(rates) != 2
            or (mass is not None and mass.value is not None)
            or self.marks("K")
            or self.marks("A")
            or any(self.force_role(m) not in ("applied", "tension") for m in pushes)
            or self.asked("m", "res", "f", "μ") is None
            or self.has(
                r"\b(?:another|different|second|other) (?:body|block|box|object|mass|cart|trolley|car)\b|"
                r"\bboth masses\b"
            )
        ):
            return None
        order = sorted([*pushes, *rates], key=self.text.find)
        apart = {order[0][1], order[1][1]} == {"F", "C"}
        if not apart and "respectively" not in self.text:
            raise self.refuse("Say which acceleration belongs to which force.")
        small, large = sorted(
            zip(pushes, rates, strict=True), key=lambda pair: self.quantity(pair[0]).value or 0.0
        )
        if self.has(r"\b(?:decelerat|slow|retard|opposite direction)"):
            raise self.refuse("Two forces and two accelerations are read only where it speeds up.")
        forces = [self.quantity(pair[0]).value or 0.0 for pair in (small, large)]
        speeds = [self.quantity(pair[1]).value or 0.0 for pair in (small, large)]
        more, faster = (float(f"{two - one:.10g}") for one, two in (forces, speeds))
        if faster <= 0 or more <= 0:
            raise self.refuse("The larger force has to give the larger acceleration.")
        found = more / faster
        held = forces[0] - found * speeds[0]
        if held < -1e-6 * forces[0]:
            raise self.refuse(
                "With these values the resistance would have to push it forwards. Check the forces and "
                "accelerations."
            )
        same = self.has(
            r"\b(?:same|constant|unchanged|equal|fixed)\b[^.]*\b(?:resist\w*|friction\w*|drag)|"
            r"\b(?:resist\w*|friction\w*|drag)\b[^.]*\b(?:same|constant|unchanged|equal|not change|both)\b"
        )
        self.resisted = True
        for pair in (small, large):
            self.use(pair[0], "force on " + self.name(0))
            self.use(pair[1], "acceleration")
        self.note(
            f"{'The' if same else 'The resistance was taken as the same both times, so the'} extra force of "
            f"{exact(more)} N alone gives the extra acceleration of {exact(faster)} m/s². That gives the mass."
        )
        body = exact(float(f"{found:.8g}"))
        push, rate = (self.quantity(mark).shown for mark in small)
        if held > 1e-6 * forces[0] and self.asked("res", "f"):
            kind = "friction" if self.asked("f") else "resistance"
            self.also.append(
                (
                    kind,
                    f"{body} kg on floor, F = {push} right, {kind} = ? N, a = {rate} right; find R",
                )
            )
        elif self.asked("res", "f"):
            self.note("The resistance is 0 N: the force is just the mass times the acceleration.")
        if self.asked("μ"):
            self.also.append(
                ("μ", f"{body} kg on floor, μ = ?, F = {push} right, a = {rate} right; find μ")
            )
        return f"? kg on floor, F = {exact(more)} N right, a = {exact(faster)} m/s² right", ["m"]

    def _speed_at_first(self, row: Row, found: Motion) -> tuple[str, list[str]] | None:
        """``It slides 6 m before it stops. What was its initial speed?``: v² = 2 a s, read backwards."""
        ask = self.asked("v")
        if (
            ask is None
            or found.start
            or not search(
                r"\b(?:initial|original|starting|launch|first|begin|given|projected|at the (?:start|bottom|foot)|"
                r"when (?:the brakes|he brakes|she brakes|it (?:started|began)))\w*\b|\bwas\b",
                ask.words,
            )
        ):
            return None
        if found.end != "0" or bool(found.distance) == bool(found.time):
            if search(r"\b(?:initial|original)\b", ask.words):
                raise self.refuse(
                    "This asks for the speed at the start. Say how far it goes, or how long it takes, until it stops."
                )
            return None
        way = self.heading(row.place) or ("right" if row.place == "floor" else "up")
        if self.unknown or found.acceleration:
            return None
        trial = Row(
            0, row.place, row.angle, row.smooth, row.rough, [], row.static, row.kinetic, row.both
        )
        self.applied(trial, self.numbered("F"))
        trial.said.append(f"v = 1 m/s {way}")
        slowing = self.solved(f"{self.block(trial)}; find a s").get("s")
        if not slowing:
            raise self.refuse("Nothing here stops it. Give the friction or the slope.")
        rate = 1 / (2 * slowing)
        if found.distance:
            size = self.quantity(found.distance).value or 0.0
            self.use(found.distance, "distance until it stops")
            speed, how = math.sqrt(2 * rate * size), "v² = 2 a s"
        else:
            size = self.quantity(found.time).value or 0.0
            self.use(found.time, "time until it stops")
            speed, how = rate * size, "v = a t"
        trial.said[-1] = f"v = {exact(float(f'{speed:.6g}'))} m/s {way}"
        self.note(
            f"It slows down at {rate:.4g} m/s² until it stops, so {how} gives a speed of {speed:.4g} m/s at the "
            "start, which is put in here."
        )
        return self.block(trial), ["s" if found.distance else "t"]

    #: The value that is written as "?".
    unknown = ""

    def _runs_out(self, row: Row, found: Motion) -> None:
        """``It starts at 6 m/s and slides 9 m. Find μ``: only friction acts, so it slides until it stops."""
        if (
            found.start in ("", "0")
            or found.end
            or found.steady
            or found.acceleration
            or bool(found.distance) == bool(found.time)
            or self.asked("μ", "f", "res") is None
            or self.asked("v", "a", "F", "T") is not None
            or self.marks("K")
            or self.marks("F")
            or not self.has(
                r"\b(?:slid\w*|skid\w*|glid\w*|coast\w*|run\w*|travel\w*|goes|go|mov\w*|cover\w*)\b"
            )
            or row.place not in ("floor", "slope")
            or row.place == "slope"
            and self._heading("slope", self.text) != "up"
        ):
            return
        found.end = "0"
        where = found.distance or found.time
        self.note(
            f"Nothing but friction acts along the way it moves, so {self.quantity(where).shown} was taken as "
            f"{'how far' if found.distance else 'how long'} it moves until it stops."
        )

    def _steady_first(self, row: Row, found: Motion, numbers: list[str]) -> list[str]:
        """``At 24 N it moves steadily, at 36 N it speeds up``: the first force is the friction."""
        pulls = [m for m in numbers if self.force_role(m) in ("applied", "tension")]
        if (
            row.place != "floor"
            or len(pulls) != 2
            or len(pulls) != len(numbers)
            or self.marks("K")
            or self.marks("A")
            or self.asked("μ", "F")
        ):
            return numbers
        calm = [
            m
            for m in pulls
            if search(STEADY, self._clause(m))
            or search(STEADY, self.sentence_of(m))
            and not any(o != m and o in self.sentence_of(m) for o in pulls)
        ]
        if len(calm) != 1 or search(r"\bopposite\b|\bagainst\b", self.text):
            return numbers
        shown = self.use(calm[0], "force at constant speed")
        row.said.append(f"friction = {shown}")
        self.note(
            f"At constant speed the friction is as large as the pull of {shown}. It stays the same when "
            "the pull changes."
        )
        found.steady = False
        self.calmed = True
        return [m for m in numbers if m != calm[0]]

    #: Whether the steady motion that is told only gave the friction.
    calmed = False

    def _from_normal(self, row: Row) -> None:
        """``The normal force on a 5 kg block on an incline is 42 N``: N = m g cos θ."""
        given = [m for m in self.numbered("F") if self.force_role(m) == "normal"]
        others = [m for m in self.numbered("F") if m not in given]
        mass = self.things[0].mass
        g = self.words.g or 9.8
        if row.place != "slope" or len(given) != 1 or others:
            return
        size = self.quantity(given[0]).value or 0.0
        shown = self.quantity(given[0]).shown
        if row.angle == "?°" and mass is not None and mass.value:
            if size > mass.value * g:
                raise self.refuse(
                    f"A normal force of {shown} is more than the weight, which a slope alone cannot give."
                )
            angle = math.degrees(math.acos(size / (mass.value * g)))
            row.angle = f"{exact(float(f'{angle:.8g}'))}°"
            self.asks = [ask for ask in self.asks if ask.key != "θ"] or [Ask("N")]
            self.note(
                f"The normal force gives the angle: cos θ = N/(m g) = {exact(size)}/{mass.value * g:.4g}, "
                f"so θ = {angle:.4g}°, which is put in here."
            )
        elif match_start(r"[\d.]+°$", row.angle) and (mass is None or mass.value is None):
            level = math.cos(math.radians(float(row.angle[:-1])))
            found = float(f"{size / (g * level):.8g}")
            quantity = self.quantity(given[0])
            self.words.quantities.append(
                Quantity("M", found, quantity.start, quantity.end, use="from the normal force")
            )
            self.things = [replace(self.things[0], mass=self.words.quantities[-1])]
            self.asks = [ask for ask in self.asks if ask.key != "m"] or [Ask("N")]
            self.note(
                f"The normal force gives the mass: m = N/(g cos θ) = {found:.4g} kg, which is put in here."
            )
        else:
            return
        self.use(given[0], "normal force")
        self.text = self.text.replace(given[0], "known")
        self.own = self.own.replace(given[0], "known")
        self.sentences = [s.replace(given[0], "known") for s in self.sentences]

    def _phases(self) -> tuple[set[str], set[str]] | None:
        """The marks of the time while the force acts, and of the time after it."""
        gone = search(REMOVED, self.text)
        if gone is None:
            return None
        stop = next(
            (end for start, end in sentences(self.text) if start <= gone.start() < end),
            len(self.text),
        )
        first: set[str] = set()
        second: set[str] = set()
        for kind in "VCLT":
            for mark in self.numbered(kind):
                place = self.text.find(mark)
                after = self.text[place + len(mark) :]
                late = match_start(
                    rf" (?:later\b|after (?:the |this |that |it )?(?:[a-z]+ )?(?:{REMOVED}|the "
                    rf"(?:force|rope|string|"
                    r"push|pull|engine)|this|that|then))",
                    after,
                )
                between = self.text[gone.end() : place]
                if gone.end() <= place < stop and not match_start(
                    r",? (?:after|at|when|once|as soon as|the moment|just as)\b(?!.*\band\b)",
                    between,
                ):
                    late = match_start(
                        "", ""
                    )  # "Stops pedalling and coasts to rest from 8 m/s in 64 m".
                (second if late or place > stop else first).add(mark)
        if not any(mark[1] in "LTC" for mark in first) or not any(
            mark[1] in "LT" for mark in first
        ):
            return None
        return first, second

    def _speed_reached(self, row: Row, earlier: Motion, found: Motion) -> None:
        """The speed at the moment the force ends, from the time before."""
        if earlier.end not in ("", "0") or earlier.steady and earlier.start not in ("", "0"):
            found.start = earlier.end if earlier.end not in ("", "0") else earlier.start
            return
        rows = Row(
            0, row.place, row.angle, row.smooth, row.rough, [], row.static, row.kinetic, row.both
        )
        asks, notes = self.asks, list(self.notes)
        self.applied(rows, self._from_several(rows, self.numbered("F")))
        self.asks, self.notes = asks, notes
        way = next(
            (
                m[1]
                for said in rows.said
                if (m := search(r"^[FPQX] = \S+ N (right|left|up|down)", said))
            ),
            "up" if row.place != "floor" else "right",
        )
        if earlier.start not in ("", "0"):
            rows.said.append(f"v = {self.quantity(earlier.start).shown} {way}")
        moment = earlier.time or earlier.distance
        if earlier.acceleration:
            u = self.quantity(earlier.start).value or 0.0 if earlier.start not in ("", "0") else 0.0
            a = self.quantity(earlier.acceleration).value or 0.0
            size = self.quantity(moment).value or 0.0
            speed = u + a * size if earlier.time else math.sqrt(u * u + 2 * a * size)
        elif moment and rows.said:
            speed = self.solved(
                f"{self.block(rows)}; after {self.quantity(moment).shown}; find v"
            ).get("v", 0.0)
        else:
            return
        if not speed:
            raise self.refuse(
                "It does not move while the force acts, so nothing happens after it ends.",
                f"{self.block(rows)}",
            )
        for mark, meaning in (
            (earlier.time, "how long the force acts"),
            (earlier.distance, "how far it goes while the force acts"),
            (earlier.acceleration, "acceleration while the force acts"),
        ):
            if mark:
                self.use(mark, meaning)
        quantities = self.words.quantities
        quantities.append(
            Quantity("V", float(f"{speed:.6g}"), 0, 0, use="speed when the force ends")
        )
        found.start = f"<V{len(quantities) - 1}>"
        self.reached = way
        self.note(
            f"When the force ends it moves at {speed:.4g} m/s. That is the speed at the start here."
        )
        if any(search(r"\b(?:total|altogether|in all|whole)\b", ask.words) for ask in self.asks):
            self.note(
                "Only the time after the force has ended is worked out here. Add the distance or time "
                "before that to get the total."
            )

    #: The way it moved when the force ended.
    reached = ""

    def _coasting(self, row: Row, found: Motion, numbers: list[str]) -> list[str]:
        """The force has ended: only what resists is left, and the speed it had at that moment."""
        left = [m for m in numbers if self.force_role(m) in ("resistance", "friction")]
        for mark in self.marks("F"):
            if mark not in left:
                self.use(mark, "force that has ended")
        wants = self.asked("s", "t", "v", "height", "back")
        steady = next(
            (
                mark
                for mark in self.numbered("V")
                if search(
                    r"(?:constant|steady|uniform)(?: (?:speed|velocity))?(?: of| at)? ?$",
                    self.around(mark)[0][-60:],
                )
            ),
            "",
        )
        if self.reached:
            pass
        elif found.end and found.end != "0" and not found.time and not found.distance:
            # "After it has reached 3 m/s the rope snaps."
            found.start, found.end = found.end, "0"
        elif found.steady and steady:
            found.start = steady
        elif found.steady or found.acceleration or found.start == "0" or found.start and found.time:
            if wants or row.place != "slope":
                raise self.refuse(
                    "The speed at the moment the force ends is needed. Find it first, then write "
                    "it as the speed at the start.",
                    f"{self.block(row)}, v = 5 m/s {'up' if row.place == 'slope' else 'right'}",
                )
            found.start = ""
        found.steady = False
        found.acceleration = ""
        if row.place == "slope" and self.asked("a") and not wants:
            asked = self.own or self.text[-160:]
            rises = search(r"\bup\b", asked) or self._heading("slope", self.text) == "up"
            if search(r"\bdown\b", asked):
                found.start = ""
            elif (
                rises
                and not found.start
                and not self.has(r"\b(?:held|kept|stays?) (?:at rest|in place|still)")
            ):
                row.said.append("v = 5 m/s up")
                self.note(
                    "It still moves up when the force ends. Its speed is not given, so 5 m/s was put in; "
                    "it does not change the acceleration."
                )
        elif row.place == "floor" and not found.start and not wants:
            row.said.append("v = 5 m/s right")
            self.note(
                "The speed when the force ends is not given, so 5 m/s was put in. It does not "
                "change the acceleration."
            )
        self.note("The force has ended, so only what is left acts on it now.")
        return left

    def _from_several(self, row: Row, numbers: list[str]) -> list[str]:
        """``Two tugs each pull with 20 kN``: the same force, once for each."""
        pulls = [m for m in numbers if self.force_role(m) in ("applied", "tension")]
        many = (
            rf"({MANY}|several|many) (?:[a-z]+ )?(?:{STRING}|forces|people|men|women|boys|girls|children|tugs|"
            r"horses|dogs|huskies|oxen|engines|motors|rowers|players|workers|students|friends)\b"
            rf"(?! (?:of|hold|support))|\ball (?P<all>{MANY}) of (?:them|the [a-z]+|these [a-z]+)\b"
        )
        told = self.find(
            rf"\b{many}[^.<]{{0,30}}\b(?:push|pull|act|drag|haul|tow|lift)"
        ) or self.find(rf"\bby {many}")
        if (
            told
            and pulls
            and len(pulls) < COUNTS.get(told[1] or told["all"], 99)
            and not any(self.for_each(m) for m in pulls)
            and not self.has(
                r"\b(?:total|combined|together|altogether|resultant|equal|same (?:force|size|magnitude)|in all)\b"
            )
        ):
            raise self.refuse(
                f"The question speaks of {told[1] or told['all']} pulls or pushes, but gives {len(pulls)} of the "
                f"forces. Give each "
                "one, or their total."
            )
        if len({self.quantity(m).value for m in pulls}) != 1:
            return numbers
        for mark in pulls:
            typed = self.original_sentence(mark)
            count = search(
                rf"\b({MANY}) (?:[a-z-]+ ){{0,3}}?(?:{NOUNS}|{STRING}|tugs|horses|dogs|engines|motors|"
                r"friends|men|women|people|huskies|oxen|rowers|players|forces)\b",
                swap(r"<B\d>|<B\*>", "", self.text),
            )
            each = search(r"\b(?:each|both|apiece|every|equal(?! to)|identical|the same)\b", typed)
            alone = search(
                r"(?<!kg )\b(?:each|every)(?: [a-z]+){0,2}? (?:push|pull|exert|appl|giv|provid|produc|"
                r"develop|suppl|haul|drag|"
                r"with an? (?:[a-z]+ )?(?:force|pull|push|thrust|tension)|of which)\w*|\d ?(?:k?n|"
                r"newtons?) (?:each|apiece)\b",
                typed,
            )
            if (
                alone
                and not count
                and not self.quantity(mark).count
                and not search(r"\btotal\b", typed)
            ):
                raise self.refuse(
                    f"{self.quantity(mark).shown} is the force of each one, but I could not tell how many "
                    "there are. Give the total force."
                )
            if (
                not each
                or not count
                or self.has(r"\b(?:total|combined|together) (?:force|pull|push|of)\b")
            ):
                continue
            number = COUNTS[count[1]]
            angles = [a for a in self.marks("A") if self.angle_role(a).startswith("force")]
            shown = self.use(mark, f"force of each on {self.name(0)}")
            if not angles and not self.has(r"\bopposite (?:sides|directions|ends|ways)"):
                way = self.way_on(row.place, mark)
                row.said += [f"F = {shown} {way}"] * number
                self.note(f"{number} equal forces of {shown} were taken as pointing the same way.")
            elif (
                number == 2
                and len({self.quantity(a).shown for a in angles}) == 1
                and self.has(
                    r"\bopposite (?:sides|banks)|\beither (?:side|bank)|\beach (?:side|bank)|"
                    r"\bsymmetric|\bto the (?:direction|line) of|"
                    r"\b(?:with|to) (?:the )?(?:direction|line|path|centre ?line|forward)"
                )
                and row.place == "floor"
            ):
                tilt = self.use(angles[0], "angle of each force")
                for other in angles[1:]:
                    self.use(other, "angle of each force")
                row.said += [
                    f"F = {shown} right at {tilt} above",
                    f"F = {shown} right at {tilt} below",
                ]
                self.note(
                    f"The two forces of {shown} lie on opposite sides of the way it moves, so their "
                    "sideways parts cancel. The drawing shows them above and below."
                )
            else:
                raise self.refuse(
                    "Say how the equal forces point. Write each one on its own.",
                    f"{self.block(row)}, F = {shown} right at 20° above, F = {shown} right at 20° below",
                )
            numbers = [m for m in numbers if m != mark]
        return numbers

    def _tilt_unknown(self, row: Row, found: Motion) -> None:
        """``A 50 N pull at an angle makes it accelerate at 2 m/s². Find the angle.``"""
        pulls = [n for n, said in enumerate(row.said) if said[:1] in "FPQX"]
        if (
            row.place != "floor"
            or self.asked("θ") is None
            or len(pulls) != 1
            or " at " in row.said[pulls[0]]
            or not (found.acceleration or found.steady or self.known_count(found) >= 3)
            or self.asked("μ", "m", "F") is not None
        ):
            return
        below = self.has(r"\bbelow\b|\bpush\w*[^.]{0,30}\bdown")
        if below or not self.has(r"\babove\b|\bpull\w*|\bdrag\w*|\brope\b|\bto the horizontal"):
            raise self.refuse(
                "Only the angle of a pull that points above the horizontal can be found.",
                f"{self.block(row)} at ?° above, constant speed right",
            )
        row.said[pulls[0]] += " at ?° above"
        self.unknown = "tilt"

    def _best_angle(self, row: Row, found: Motion) -> tuple[str, list[str]] | None:
        """``At what angle is the least pull needed?``: where tan θ = μ."""
        ask = self.asked("θ")
        rub = row.kinetic if found.steady and row.kinetic else row.static or row.both or row.kinetic
        if (
            row.place != "floor"
            or ask is None
            or not rub
            or self.numbered("F")
            or self.numbered("C")
            or not self.has(
                r"\b(?:least|smallest|minimum|as small as possible|easiest|optimum|optimal|best)\b"
            )
            or not search(r"[\d.]+", rub)
        ):
            return None
        angle = math.degrees(math.atan(float(rub)))
        shown = exact(float(f"{angle:.6g}"))
        self.note(
            f"The pull is smallest when tan θ = μ. That gives θ = {angle:.4g}° above the horizontal, "
            "which is put in here."
        )
        going = "constant speed right" if found.steady else "about to slip right"
        return f"{self.block(row)}, F = ? N right at {shown}° above, {going}", ["F"]

    def _letter_unknown(self, mark: str) -> bool:
        """Whether a force given as a letter is the one to be found."""
        if self.has(r"\bin terms of\b"):
            return False
        return any(mark in ask.marks or ask.key in ("F", "T", "res") for ask in self.asks)

    def _single_place(self, slopes: list[str]) -> str:
        if slopes:
            return "slope"
        text = f"{self.text} ({self.things[0].noun})"
        level = search(
            rf"\b(?:on|along|across|over|onto) (?:an? |the |its )?(?:(?!inclined|"
            rf"sloping)[a-z-]+,? (?:of )?){{0,5}}?{SURFACE}\b|"
            r"\bhorizontal(?:ly)?\b|\bbetween <B0> and the (?:[a-z]+ )?(?:floor|table|"
            r"ground|road|surface|ice|snow)",
            text,
        )
        flat = (
            r"\b(?:on|reach\w*|onto|across|over|along) (?:the |an? )?(?:[a-z]+ )?(?:flat|level)\b"
        )
        if search(flat, text):
            return "floor"
        for mark in self.marks("A"):
            if self.angle_role(mark) == "force":
                text = swap(rf"\binclined(?=[^.<]*{mark})", "", text)
        if search(r"\brunway\b", text) and not search(r"\bvertical|\brocket", text):
            return "floor"
        if self.asked("θ") and not self.numbered("F") and self.has(SLIP) and self.marks("K"):
            return "slope"
        tilted = search(
            rf"\b(?:up|down) (?:an? |the )?(?:[a-z]+ ){{0,3}}?{SLOPE}\b|\b(?:slope|"
            rf"incline|ramp|hill|inclined)\b|"
            rf"\b(?:board|plank|table|tray|surface|plane|book|ramp)[^.]{{0,40}}(?:tilted|"
            rf"raised|lifted|inclin)",
            text,
        )
        if tilted:
            return "slope"
        vertical = search(
            rf"\b(?:to|used to|and) lower\b|\blowers\b|\bhovers?\b|"
            rf"\bend of (?:an? |the ){STRING}\b|\b(?:slid|climb)\w* (?:down|up) (?:an? |the "
            rf")(?:{STRING}|pole)\b|"
            r"\b(?:pulled|raised|lifted|hauled|drawn) up (?:by|with|from|using)\b|"
            r"\bvertical(?:ly)?\b|\bhang\w*|\bhung\b|\bsuspended\b|\bfall(?:s|ing)\b|"
            r"\blowered\b|\bhoist\w*|\bcrane\b|"
            r"\b(?:pull|push|rais|haul|draw|mov)\w* (?:vertically )?upwards?\b|"
            r"\b(?:to|can|could|will|must) (?:lift|raise|hoist)\b|\blift (?:an?|the|<B)|"
            r"\bterminal\b|\brocket\b|\btakes? off\b|\blift-?off\b|\bparachut\w*|\bskydiv\w*|"
            r"\bballoon\b|\bhelicopter\b|\bdropped\b|\blifted\b|\braised\b|\bascend\w*|"
            r"\bdescend\w*|\bsinks?\b|\bsinking\b|\bupward (?:force|thrust|pull|acceleration)|\braises?\b|"
            r"\b(?:mov|travel|go|com)\w* (?:vertically )?downwards\b|"
            r"\blifts\b|\bwell\b|\bpulley\b|\baccelerat\w* (?:[a-z]+ |<B\d> )?(?:upwards?|downwards?)|"
            r"\babove (?:his|her) head\b",
            text,
        )
        on_ground = search(
            rf"\b(?:on|along|across|over) (?:an? |the )?(?:[a-z-]+,? (?:of )?){{0,4}}?{SURFACE}\b",
            text,
        )
        if vertical and not on_ground and not search(r"\bhorizontal(?:ly)?\b", text):
            return "hanging"
        if (
            vertical
            and on_ground
            and search(r"\b(?:hoist\w*|crane|raised|lifted|lowered) ", text)
            and not search("horizontal", text)
        ):
            return "hanging"
        if not level:
            noun = self.things[0].noun
            if self.marks("K") or search(r"\bto the (?:left|right)\b", text):
                self.note(
                    "The question does not say where it is, so it was taken as being on "
                    "a level floor."
                )
                return "floor"
            pushed = self.asks and all(
                ask.key in ("F", "a", "m", "v", "s", "t", "res", "f", "μ") for ask in self.asks
            )
            told = self.numbered("F") or self.numbered("C") or len(self.numbered("V")) > 1
            told = told or bool(
                self.numbered("V") and self.numbered("L") and self.has(r"\bbrak|\bto rest\b|\bstop")
            )
            told = told or bool(self.numbered("V") and self.numbered("T"))
            if not (pushed and told) and noun not in (
                *ENGINES,
                "object",
                "body",
                "particle",
                "bus",
                "bicycle",
                "cyclist",
                "cart",
                "trolley",
                "mass",
                "aeroplane",
                "airplane",
                "ship",
                "barge",
                "boat",
                "raft",
                "canoe",
                "tanker",
            ):
                raise self.refuse(
                    f"Say where {self.name(0)} is: on a level floor, on a slope or hanging.",
                    "5 kg on floor, F = 20 N right",
                )
            self.note(
                "The question does not say where it is, so it was taken as being on a level floor."
            )
        return "floor"

    def _single_slope(self, row: Row, slopes: list[str]) -> None:
        ask = self.asked("θ")
        numbers = [m for m in slopes if self.quantity(m).value is not None]
        letters = [m for m in slopes if self.quantity(m).value is None]
        if len(numbers) > 1:
            raise self.refuse(
                "Two angles are given for the slope. Ask about one of them at a time.",
                "5 kg on slope 30°, μ = 0.2",
            )
        if numbers:
            row.angle = self.use(numbers[0], "angle of the slope")
            for mark in letters:
                self.use(mark, "angle of the slope")
            return
        if ask is not None and not self.has(r"in terms of"):
            for mark in letters:
                self.use(mark, "angle to find")
            row.angle = "?°"
            return
        if letters:
            row.angle = self.use(letters[0], "angle of the slope")
            return
        raise self.refuse("Give the angle of the slope.", "5 kg on slope 30°, μ = 0.2")

    def _static_and_kinetic(self, row: Row) -> tuple[str, list[str]] | None:
        """``It starts to slip at 35°, then slides 1.2 m in 0.9 s. Find both coefficients.``"""
        asks = [ask for ask in self.asks if ask.key == "μ"]
        words = " ".join(ask.words for ask in asks)
        if (
            row.place == "slope"
            and self.has(SLIP)
            and len(asks) == 1
            and not self.has(r"\bfor each\b")
        ):
            known = {self.quantity(m).side for m in self.numbered("K")}
            if known == {"k"} and match_start(r"[\d.]+°$", row.angle) and self.asked("a", "v", "t"):
                # "It begins to slide at 22°. Find μs. With μk = 0.3, what is the acceleration?"
                self.also.append(
                    (
                        "μs",
                        f"{self.head(0)} on slope {row.angle}, μ = ?, about to slip down; find μ",
                    )
                )
                self.note(
                    "The coefficient of static friction is a problem of its own: the point of slipping."
                )
                self.asks = [ask for ask in self.asks if ask.key != "μ"]
                return None
        sides = {self.quantity(mark).side for ask in asks for mark in ask.marks if mark[1] == "K"}
        if self.numbered("K") or not (
            sides == {"s", "k"}
            or search(r"static|limiting", words)
            and search(r"kinetic|dynamic|sliding", words)
        ):
            return None
        head = self.head(0)
        if row.place == "slope":
            found = self.motion()
            moves = self.known_count(found) >= 3 or found.acceleration and not found.slowing
            if not moves or not self.has(SLIP):
                raise self.refuse(
                    "To find both coefficients, say when it starts to slip and how it "
                    "moves afterwards."
                )
            self.also.append(
                ("μs", f"{head} on slope {row.angle}, μ = ?, about to slip down; find μ")
            )
            self.note(
                "The two coefficients are two problems: first the point of slipping, "
                "then the sliding."
            )
            going = (
                f"a = {self.use(found.acceleration, 'acceleration')} down"
                if found.acceleration
                else self.journey(found, "down")
            )
            return f"{head} on slope {row.angle}, μ = ?, {going}", ["μ"]
        forces = [
            m
            for m in self.numbered("F")
            if self.force_role(m) in ("applied", "tension", "friction")
        ]
        starts = [
            m
            for m in forces
            if search(
                r"start\w*|begin\w*|get\w*|set|just|before|static|from rest|initially|budge",
                self._clause(m),
            )
        ]
        keeps = [
            m
            for m in forces
            if search(STEADY, self._clause(m))
            or search(r"keep|kept|maintain|kinetic", self._clause(m))
        ]
        starts = [m for m in starts if m not in keeps]
        if row.place != "floor" or len(starts) != 1 or len(keeps) != 1:
            raise self.refuse(
                "To find both coefficients, give the force that starts the motion and "
                "the force that keeps it going.",
                "25 kg on floor, μ = ?, F = 90 N right, constant speed right",
            )
        first = self.use(starts[0], "force that starts the motion")
        then = self.use(keeps[0], "force that keeps it moving")
        self.also.append(
            ("μk", f"{head} on floor, μ = ?, F = {then} right, constant speed right; find μ")
        )
        self.note(
            "The two coefficients are two problems: first the point of slipping, then "
            "the steady sliding."
        )
        return f"{head} on floor, μ = ?, F = {first} right, about to slip right", ["μ"]

    def _clause(self, mark: str) -> str:
        """The words around a mark, up to the neighbouring marks of the same kind."""
        before, after = self.around(mark)
        kind = mark[1]
        left = cut(rf"<{kind}\d+>", before)[-1]
        right = cut(rf"<{kind}\d+>", after)[0]
        # "90 N to start it and 60 N to keep it moving": the words after belong to the number.
        if match_start(
            r" (?:is |are )?(?:just )?(?:needed|required|to |before|will|can|keeps?|"
            r"starts?|applied to|horizontal)",
            right,
        ):
            return right
        return left

    def _single_unknown(self, row: Row, found: Motion, limited: bool) -> list[str]:
        """Put a "?" where the question wants a value, and return what to find."""
        pulls = [said for said in row.said if said[:1] in "FPQX"]
        drags = [said for said in row.said if match_start(r"resistance|friction|braking", said)]
        no_mu = not (row.static or row.kinetic or row.both) and row.place != "hanging"
        ask_mu = self.asked("μ") is not None and no_mu
        if ask_mu and any(said.startswith("friction = ") and "?" not in said for said in drags):
            # The friction itself is given: μ = f/N, once the normal force is known.
            ask_mu = False
            self.rubbing = next(said for said in drags if said.startswith("friction = "))
            self.asks = [ask for ask in self.asks if ask.key != "μ"] or [Ask("a")]
        keys = ["s" if key == "height" else key for key in self.finds()]
        thing = self.things[0]
        ask_mass = self.asked("m") is not None and (
            thing.mass is None or (thing.mass.value is None and not self.has("in terms of"))
        )
        tilted = self.unknown == "tilt"
        self.unknown = ""
        if row.angle == "?°":
            self.unknown = "θ"
        elif tilted:
            self.unknown = "tilt"
        elif ask_mass:
            self.unknown = "m"
        elif ask_mu:
            self.unknown = "μ"
        elif (self.asked("F") or self.asked("T")) and (
            not pulls or self._other_force() or self._tied_back(row)
        ):
            stopping = found.end == "0" and found.start not in ("", "0")
            braking = self.asked("F") and (self.has(r"\bbrak") or stopping) and row.place == "floor"
            if stopping and not self.has(r"\bbrak"):
                self.note(
                    "The force was taken as the one that stops it, pointing against the motion."
                )
            if braking and not self.has(r"\bdriving force|\bengine"):
                row.said.append("braking = ? N")
                self.unknown = "R"
            else:
                row.said.append(self._wanted_force(row))
                self.unknown = "F"
        elif self.asked("res") and (
            not drags
            or "brak" in (self.asked("res") or Ask("")).words
            and not any(d.startswith("braking") for d in drags)
        ):
            kind = "braking" if self.has(r"\bbrak") else "resistance"
            if kind == "braking" and self.has(AT_REST) and not found.start:
                kind = "friction"  # Brakes hold a parked car like friction does.
            row.said.append(f"{kind} = ? N")
            self.unknown = "R"
        elif self.asked("f") and row.place == "hanging" and not drags and found.acceleration:
            row.said.append("resistance = ? N")
            self.unknown = "R"
        elif self.asked("f") and no_mu and not drags and not row.smooth:
            self.unknown = "f"
        elif (
            self.asked("N")
            and len(self.asks) == 1
            and no_mu
            and row.rough
            and not drags
            and self.has(AT_REST)
        ):
            # The normal force does not need the friction, but the friction is there.
            self.unknown = "f"
        elif (
            row.place == "hanging"
            and not pulls
            and not drags
            and self.asked("a") is None
            and self.has(rf"\b{STRING}\b")
        ):
            row.said.append("F = ? N up")
            self.unknown = "F"
        if self.asked("θ") and self.unknown not in ("θ", "tilt"):
            raise self.refuse(
                "Finding the angle of a force is not supported. Give the angle and ask "
                "for the force.",
                "10 kg on floor, μ = 0.2, F = ? N right at 30° above, constant speed right",
            )
        if limited and pulls and self.asked("a"):
            self.note("The force was put at its limit, which gives the greatest acceleration.")
        out = []
        for key in keys:
            if key == "T":
                key = "F"
            if key in ("f", "F") and self.unknown == "R":
                key = "R"
            if key not in out:
                out.append(key)
        return out

    def _tied_back(self, row: Row) -> bool:
        """A rope holds the block and something else pushes it: the tension is still unknown."""
        given = [m for m in self.numbered("F") if self.force_role(m) == "tension"]
        return bool(
            self.asked("T")
            and not given
            and row.place != "floor"
            and self.has(AT_REST)
            and self.has(
                rf"\b(?:tied|attached|fastened|held|fixed|connected|anchored)\b[^.;]{{0,60}}\b{STRING}\b|"
                rf"\b{STRING}\b[^.;]{{0,60}}\b(?:tied|attached|fastened|holds|fixed|connected|anchored)\b"
            )
        )

    def _other_force(self) -> bool:
        """``F₁ acts forwards and 9 N backwards. Find F₁``: one force is known, the other asked for."""
        ask = self.asked("F")
        return ask is not None and any(
            mark[1] == "F" and self.quantity(mark).value is None for mark in ask.marks
        )

    unknown = ""
    #: Whether a resistance was dealt with in a problem of its own.
    resisted = False
    #: The mass of what rides on top, when the friction that carries it along is wanted.
    rider = ""

    @property
    def wants_net(self) -> list[int]:
        """The bodies whose resultant force is wanted: it comes from the acceleration."""
        return self.net_on

    #: Whether this part follows an earlier one of the same question.
    later = False

    def _wanted_force(self, row: Row) -> str:
        """``F = ? N up at 20° above the slope`` for the force the question asks for."""
        letter = "F"
        marks = [m for m in self.marks("F") if self.quantity(m).value is None]
        for mark in marks:
            letter = self.quantity(mark).letter
            self.use(mark, "force to find")
        letter = letter if letter in ("P", "Q", "X") else "F"
        mark = marks[0] if marks else ""
        if not mark:
            source = next(
                (
                    s
                    for s in self.sentences
                    if search(r"\bforce\b|\bpush|\bpull|\brope\b|\btension|\bcable", s)
                ),
                "",
            )
            place = self.text.find(source)
            mark = ""
            del place
        way = self.way_on(row.place, mark) if mark else self._asked_way(row)
        angle = ""
        if way != "horizontal":
            pushing = self.has(r"\bpush\w*|\bshov\w*") and not self.has(r"\bpull\w*")
            angle = self.force_angle(mark, row.place, 1, pushing)
            known = [a for a in self.marks("A") if self.angle_role(a).startswith("force")]
            if known and self.quantity(known[0]).value is None and row.place != "floor":
                raise self.refuse("The angle of an unknown force has to be a number.")
        return f"{letter} = ? N {way}{angle}"

    def _asked_way(self, row: Row) -> str:
        """The direction of a force that only the request mentions."""
        if row.place == "floor":
            if self.has(r"\bvertical (?:force|pull)"):
                raise self.refuse(
                    "A vertical force on something on the floor is not read from words."
                )
            return "right"
        if row.place == "hanging":
            return "up"
        if self.has(
            r"\bhorizontal (?:force|push|pull)|\bforce [^.]{0,40}\b(?:applied|acting|"
            r"acts|directed) horizontally|\bhorizontally|"
            r"\b(?:force|push|pull|rope|string|cable)\b[^.]{0,40}\b(?:is|be|acts?|kept|stays?)"
            r"(?: [a-z]+)? horizontal\b(?! (?:floor|surface|ground|table))"
        ):
            return "horizontal"
        down = self.has(r"\b(?:force|push|pull)[^.]{0,30}(?:directed |acting )?down (?:the|along)")
        if not self.has(r"\bparallel\b|\bup\b|\balong\b|\bacting up"):
            self.note("The force along the slope was taken as parallel to it, pointing up.")
        return "down" if down else "up"

    def _not_alone(self, row: Row) -> None:
        """Wordings that sound like one block on one rope, and are not."""
        if row.place == "hanging" and (
            several := self.find(rf"\b({MANY}|both|each) (?:[a-z]+ )?{STRING}\b")
        ):
            count = COUNTS.get(several[1], 2 if self.has(r"\btwo\b|\bboth\b") else 0)
            mass = self.things[0].mass
            if (
                count
                and self.unknown == "F"
                and {ask.key for ask in self.asks} <= {"T", "F"}
                and mass is not None
                and mass.value is not None
            ):
                share = float(f"{mass.value / count:.10g}")
                self.words.quantities.append(
                    Quantity("M", share, mass.start, mass.end, use="share")
                )
                self.things = [replace(self.things[0], mass=self.words.quantities[-1])]
                self.note(
                    f"The {count} upright ropes were taken as sharing the load equally, so each one "
                    f"holds {exact(share)} kg."
                )
                return
            if self.has(r"\bright angles?\b|\bperpendicular\b"):
                raise self.refuse(
                    "Give the angle of each rope with the horizontal, not only the angle between them.",
                    "15 kg held, rope 37° left, rope 53° right",
                )
            raise self.refuse(
                "Several upright ropes share the load. Find the total force first, then share it out.",
                f"{self.block(row)}, F = ? N up, at rest",
            )

    def _check_mass(self, row: Row) -> None:
        """Without a mass, only questions where it cancels can be answered."""
        thing = self.things[0]
        if thing.mass is not None or self.unknown == "m":
            return
        balanced = (
            row.place == "floor"
            and self.has(STEADY)
            and not (row.static or row.kinetic or row.both)
            and not self.asked("N", "a", "m")
        )
        if balanced and self.unknown in ("F", "R"):
            self.note("At constant speed on level ground the mass makes no difference.")
            return
        if any(search(r"\d", said) for said in row.said) or self.unknown in ("F", "R"):
            raise self.refuse(f"Give the mass of {self.name(0)}.")

    def _single_text(self, row: Row, found: Motion, keys: list[str]) -> tuple[str, list[str]]:
        if self.unknown not in ("μ", "f"):
            self.assume_smooth([row])
        after = ""
        if self.unknown:
            row.said.append(self._single_condition(row, found))
            if self.asked("W"):
                if not found.distance:
                    raise self.refuse("To find the work, give the distance moved.")
                after = f"; after {self.use(found.distance, 'distance moved')}"
            elif found.steady and found.distance:
                self.use(found.distance, "distance")
                self.note("At constant speed the distance makes no difference to the forces.")
        else:
            after = self._single_motion(row, found)
        friction_unknown = self.unknown in ("μ", "f")
        return self.block(
            row, mass_unknown=self.unknown == "m", friction_unknown=friction_unknown
        ) + after, keys

    def _single_motion(self, row: Row, found: Motion) -> str:
        """Everything is known: only the start and the moment to look at are left."""
        if found.acceleration and self.asked("a"):
            told = self.text.find(found.acceleration)
            later = search(r"\b(?:later|then|now|afterwards|after a while)\b", self.text[told:])
            if later:
                self.use(found.acceleration, "acceleration at an earlier moment")
                self.note(
                    f"The acceleration of {self.quantity(found.acceleration).shown} belongs to an "
                    f"earlier moment."
                )
                found.acceleration = ""
        if found.acceleration:
            raise self.refuse(
                f"With every value given, the acceleration "
                f"{self.quantity(found.acceleration).shown} is one too many. Say which value "
                "to find."
            )
        wants = self.asked("v", "s", "t", "back", "W", "height")
        if found.start and found.start != "0":
            way = (
                self.reached
                or self._heading(row.place, self.sentence_of(found.start))
                or self.heading(row.place)
            )
            if not way:
                raise self.refuse("Say which way it moves at the start: up or down the slope.")
            row.said.append(f"v = {self.use(found.start, 'speed at the start')} {way}")
        if (
            found.end not in ("", "0")
            and not (found.time or found.distance)
            and self.asked("a", "f", "N")
            and not wants
            and search(r"\b(?:when|while|as|once|at the moment)\b", self.around(found.end)[0])
        ):
            # "When it is falling at 20 m/s ...": how fast it is just then.
            way = self.heading(row.place) or ("right" if row.place == "floor" else "")
            if way:
                row.said.append(f"v = {self.use(found.end, 'speed at this moment')} {way}")
                found.end = ""
                return ""
        if found.end and found.end != "0":
            if not self.asked("s", "t") or found.time or found.distance:
                raise self.refuse(
                    f"It is not clear what the {self.quantity(found.end).shown} at the end is for. "
                    "Ask for the time or the distance until then, or say which value is not known.",
                    f"{self.block(row)}; after 3 s",
                )
            return f"; after v = {self.use(found.end, 'speed to reach')}"
        if found.steady and self.unknown == "":
            if self.has(STEADY) and not self.asked("a", "f", "N"):
                raise self.refuse(
                    "Everything is given here, and it moves at constant speed. Say "
                    "which value to find."
                )
            way = self.heading(row.place) or self._steady_way(row)
            row.said.append(f"constant speed {way}")
            return ""
        idle = not any(said[:1] in "FPQXv" for said in row.said) and row.place == "floor"
        if idle and self.asks and {ask.key for ask in self.asks} == {"N"} and not found.end:
            return ""  # It just stands there, and the floor carries it.
        if idle:
            raise self.refuse(
                "Nothing here makes the block move or slow down. Give a force or a speed.",
                "5 kg on floor, μ = 0.2, F = 20 N right",
            )
        if wants is None:
            return ""
        stops = found.end == "0" and found.start not in ("", "0")
        if found.time and found.distance:
            raise self.refuse(
                "Both a distance and a time are given, which is one value too many "
                "here. Say which value is not known, such as the friction."
            )
        if found.time:
            return f"; after {self.use(found.time, 'time')}"
        if found.distance and not (stops and self.asked("s")):
            return f"; after {self.use(found.distance, 'distance')}"
        if (
            self.asked("v", "t")
            and not (found.start and found.start != "0")
            and not self.asked("back")
        ):
            raise self.refuse(
                "Give the time or the distance after which you want the speed.",
                f"{self.block(row)}; after 3 s",
            )
        return ""

    def _single_condition(self, row: Row, found: Motion) -> str:
        """What is said about the motion, for a problem with something unknown in it."""
        way = self.heading(row.place)
        known = self.known_count(found)
        ask = self.asked("F", "T", "μ", "θ", "m")
        limit = ask.limit if ask else ""
        slip = self.has(SLIP)
        if found.acceleration and self.unknown == "f" and row.place == "floor" and not row.said:
            raise self.refuse("Give the force that moves it.")
        if found.acceleration:
            return self._accelerating(row, found, way)
        if found.steady and found.end == "0" and found.start and known >= 3 and not self.own:
            raise self.refuse(
                "It moves steadily at one time and comes to rest at another. Ask about one of them "
                "at a time."
            )
        if known >= 3 and not (found.steady and known == 3 and found.start == "0"):
            if row.place in ("slope", "hanging") and not way:
                if (
                    found.start == "0"
                    and self.unknown == "μ"
                    and row.place == "slope"
                    and not row.said
                ):
                    way = "down"
                else:
                    raise self.refuse("Say which way it moves: up or down.")
            return self.journey(found, way or "right")
        if self.unknown == "f":
            if (
                found.steady
                and way == "up"
                and row.place == "slope"
                and not any(said[:1] in "FPQX" for said in row.said)
            ):
                self.note(
                    "Carried along at a steady speed, it needs the same forces as standing still."
                )
                return "at rest"
            if found.steady:
                return f"constant speed {way or self._steady_way(row)}"
            return "at rest"
        if limit and self.unknown == "θ":
            return "about to slip down"
        if self.unknown == "θ":
            if found.steady:
                return f"constant speed {way or 'down'}"
            return "about to slip down"
        if (
            slip
            and (limit or not found.steady)
            or limit
            and self.unknown in ("F", "μ", "m")
            and not found.steady
        ):
            if self.unknown == "F" and limit and row.place == "slope" and self._both_limits():
                return "at rest"
            going = self.slipping_way(row, ask)
            if not going:
                return "at rest"
            if row.place == "hanging":
                return "constant speed up"
            if self.unknown == "μ" and limit and not slip:
                return "at rest"
            return f"about to slip {going}"
        if found.steady:
            going = way or self._steady_way(row)
            return f"constant speed {going}"
        if (
            self.has(AT_REST)
            or row.place == "hanging"
            and self.has(r"\bhang\w*|\bhung\b|\bsuspended\b")
        ):
            if row.place == "floor" and self.unknown == "F":
                raise self.refuse(
                    "Say whether the force is just enough to move it, or how it moves.",
                    "20 kg on floor, μ = 0.3, F = ? N right, about to slip right",
                )
            return "at rest"
        if (
            self.has(r"\b(?:to )?(?:move|push|pull|slide|drag|start) (?:<B0>|it)\b")
            and self.unknown == "F"
            and row.place in ("floor", "slope")
        ):
            self.note("The force was taken as the one that is just enough to move it.")
            return f"about to slip {'right' if row.place == 'floor' else 'up'}"
        raise self.refuse(
            "Say how it moves: at rest, at constant speed, about to slip, or with which "
            "acceleration.",
            f"{self.block(row, mass_unknown=self.unknown == 'm', friction_unknown=self.unknown == 'μ')}, "
            f"constant speed",
        )

    def _both_limits(self) -> bool:
        return (
            self.has(r"\b(?:min\w*|least|smallest)\b")
            and self.has(r"\b(?:max\w*|greatest|largest)\b")
            or self.has(r"\brange of|between what")
        )

    def _steady_way(self, row: Row) -> str:
        if row.place == "floor":
            return "left" if any("left" in said for said in row.said) else "right"
        if row.place == "hanging":
            pulled = any(said[:1] in "FPQX" for said in row.said)
            return "up" if pulled else "down"
        if any(said[:1] in "FPQX" for said in row.said):
            raise self.refuse("Say whether it moves up or down the slope.")
        return "down"

    def _accelerating(self, row: Row, found: Motion, way: str) -> str:
        shown = self.use(found.acceleration, "acceleration")
        value = self.quantity(found.acceleration).value or 0.0
        if found.slowing:
            if row.place == "hanging" and way:
                turned = "down" if way == "up" else "up"
                self.note(
                    f"Moving {way}wards and slowing down means an acceleration {turned}wards."
                )
                return f"a = {shown} {turned}"
            if row.place in ("floor", "slope") and (way or row.place == "floor"):
                self.note(
                    f"Only the slowing down is given, so a stretch from "
                    f"{exact(10 * value)} m/s to {exact(9 * value)} m/s in 1 s "
                    "stands for it."
                )
                return (
                    f"goes {way or 'right'} with u = {exact(10 * value)} m/s v = "
                    f"{exact(9 * value)} m/s t = 1 s"
                )
        if not way:
            pulled = [said for said in row.said if said[:1] in "FPQX"]
            if row.place == "slope" and pulled:
                raise self.refuse("Say whether it accelerates up or down the slope.")
            if row.place == "hanging":
                raise self.refuse("Say whether it accelerates upwards or downwards.")
            way = "down"
        return f"a = {shown} {way}"
