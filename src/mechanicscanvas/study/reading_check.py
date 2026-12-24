"""The last look: does the finished reading say what the text says?

Everything here compares the solved problem with the marked text and does not ask how the text was
read. Whatever contradicts the text refuses the reading, because a wrong answer that looks right is
the worst this program can give. Whatever was only left out is quoted in a note.

- numbers: every number of the text, in digits or words, was understood with the value it has there;
- shares: a force is on as many bodies as the text says, and on those it names;
- rubs: a coefficient of friction belongs to the surfaces of its own sentence;
- masses: every body that has a mass in the text is in the problem;
- motion: at rest, steady, speeding up or slowing down, as the text has it;
- left out: a clause with physics in it that shows nowhere is quoted.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from itertools import combinations

from mechanicscanvas.domain.problem import PULLEY, Block, Place, Problem, start_direction
from mechanicscanvas.domain.special import Carried, Knot, Lift, Movable, Stack

from .notation import Case
from .reading_numerals import spoken
from .reading_requests import CUE, SLOPE, SURFACE, QuestionError
from .reading_scene import REMOVED, STEADY
from .solution import Solution
from .words import (
    COUNTS,
    NOUN,
    NOUNS,
    ONE,
    Quantity,
    Thing,
    Words,
    every,
    listed,
    match_start,
    own_words,
    search,
    sentences,
    swap,
)


@dataclass(frozen=True, slots=True)
class Told:
    """One problem that was read, with the part of the text it belongs to."""

    text: str
    solution: Solution
    #: The masses that were added up or worked out on the way are explained in these.
    notes: tuple[str, ...] = ()
    #: Whether another moment was meant than the one the text starts with.
    later: bool = False

    @property
    def case(self) -> Case:
        return self.solution.case


def look_again(
    words: Words, told: Sequence[Told], notes: Sequence[str], used: dict[int, str], partly: bool
) -> list[str]:
    """What was left out, for the reader to see. Raises QuestionError for a contradiction."""
    look = _Look(words, told, notes, dict(used), partly)
    look.numbers()
    look.ratios()
    for one in told:
        if isinstance(one.case, Problem):
            look.shares(one, one.case)
            look.lifted(one, one.case)
        look.rubs(one)
        look.motion(one)
    look.masses()
    look.both()
    return [*look.extra, *look.left_out()]


#: Generic words for a body, which say nothing about which one is meant.
_ANY = {"vehicle", "body", "object", "thing", "mass", "item"}
#: Factors between the units of a text and SI.
_UNITS = (1.0, 1e3, 1e-3, 1e-2, 1e6, 60.0, 3600.0, 1 / 3.6, 0.44704, 1e2)
_SAME = r"\b(?:each|every|both|all|apiece|per|equal|same|identical|respectively|also|likewise|too|as well)\b"


#: What compares one value with another, and by how much.
_FACTORS = {
    "twice": 2.0, "double": 2.0, "half": 0.5, "third": 1 / 3, "quarter": 0.25, "fifth": 0.2, "tenth": 0.1,
    "two times": 2.0, "three times": 3.0, "four times": 4.0, "five times": 5.0, "ten times": 10.0,
}  # fmt: skip
_RATIO = (
    r"\b(?P<w>(?:(?:a|one) )?(?:half|third|quarter|fifth|tenth)|twice|double|(?:two|three|four|five|ten) times|"
    r"\d+(?:\.\d+)? ?(?:%|per ?cent|times))(?: again)? "
    r"(?=(?:of (?:it|its|the|this|that|their|his|her|which|what)|as |the |that |its |larger|greater|more|bigger|"
    r"heavier|lighter|smaller|less)\b)"
)


def _close(one: float, two: float) -> bool:
    return abs(one - two) <= 2e-4 * max(abs(one), abs(two), 1e-9)


class _Look:
    def __init__(
        self,
        words: Words,
        told: Sequence[Told],
        notes: Sequence[str],
        used: dict[int, str],
        partly: bool,
    ) -> None:
        self.words = words
        self.told = told
        self.notes = notes
        self.used = used
        self.partly = partly
        self.original = words.marked.original
        #: The marked text; "<B?>" is an "it" that could not be settled.
        self.text = words.text.replace("<B?>", "it  ")
        self.extra: list[str] = []

    # ----- Numbers -----------------------------------------------------------------------------

    def numbers(self) -> None:
        """A number in words has to have become a quantity of the same value, or count something."""
        quantities = self.words.quantities
        for said in spoken(self.original):
            shown = self.original[said.start : said.end]
            behind = self.original[said.end : said.end + 60].lower()
            if said.part and match_start(r" (?:of )?(?:its|their|the|his|her|that|as)\b", behind):
                continue
            over = [q for q in quantities if q.start < said.end and said.start < q.end]
            if over:
                if any(self._has_value(q, said.value) for q in over):
                    continue
                if any(search(rf"^{re.escape(shown)}.", self.original[q.start :]) for q in over):
                    raise QuestionError(
                        f"I could not tell which number “{shown}” is. Write it in digits."
                    )
                continue
            if said.value <= 12 and said.words == 1 or said.dozen or said.part:
                continue
            if match_start(r"[ -](?:years?|days?|weeks?|months?|o'clock|people|members)\b", behind):
                continue
            raise QuestionError(
                f"I could not tell what “{shown}” is for, so I would rather not guess. Write it in digits, "
                "with its unit."
            )

    def ratios(self) -> None:
        """``Twice as heavy``, ``half of it``, ``20 % more``: a value made from another one has to exist."""
        text = self.original.lower()
        for match in every(_RATIO, text):
            word = match["w"]
            factor = _FACTORS.get(word) or _FACTORS.get(
                word.removeprefix("a ").removeprefix("one ")
            )
            if search(
                r"\b(?:carr|support|hold|bear|tak|shar)\w*(?: [a-z]+)? $|\bhow\b[^.]*$|\beach $",
                text[: match.start()],
            ):
                continue  # "Each spring supports half the load."
            start, end = match.start(), match.end() + 24
            made = [q for q in self.words.quantities if q.value]
            if any(q.start < end and start < q.end and (q.use or q.kind != "N") for q in made):
                continue
            if any(word in note.lower() for note in self.notes):
                continue
            if factor and any(
                one.kind == two.kind and _close(one.value or 0.0, (two.value or 0.0) * f)
                for one in made
                for two in made
                if one is not two
                for f in (factor, 1 / factor)
            ):
                continue
            if any(q.letter and search(r"\d", q.letter) for q in self.words.quantities):
                continue  # 2m, m/2.
            raise QuestionError(
                f"I could not tell what “{self.original[match.start() : match.end()].strip()}” is here. Write "
                "that value in numbers."
            )

    @staticmethod
    def _has_value(quantity: Quantity, value: float) -> bool:
        if quantity.value is None or quantity.kind in "AN" or not value:
            return True
        size = quantity.each or quantity.value
        return any(
            _close(size, value * factor) or _close(quantity.value, value * factor)
            for factor in _UNITS
        ) or bool(quantity.count and _close(quantity.count, value))

    # ----- Which body has which value --------------------------------------------------------------

    def _sentence(self, mark: str) -> str:
        """The sentence of the marked text with this mark."""
        text = self.words.text
        return next((text[a:b] for a, b in sentences(text) if mark in text[a:b]), "")

    def _named(self, noun: str) -> list[Thing]:
        one = _single(noun)
        return [thing for thing in self.words.things if _single(thing.noun) == one]

    def _near(self, mark: str) -> tuple[str, str]:
        """The words before and after a force up to its neighbours, as they were typed."""
        text = self.words.text
        place = text.find(mark)
        start = max((b for _, b in sentences(text) if b <= place), default=0)
        stop = next((b for _, b in sentences(text) if b > place), len(text))
        first = place - len(cut_at_values(text[start:place], last=True))
        final = place + len(mark) + len(cut_at_values(text[place + len(mark) : stop], last=False))
        one, two = (
            self.words.marked.span(first, place),
            self.words.marked.span(place + len(mark), final),
        )
        return self.original[one[0] : one[1]].lower(), self.original[two[0] : two[1]].lower()

    def _things_of(self, mark: str, *, drag: bool) -> list[Thing] | None:
        """The bodies that a force is said to be on, or None when the text does not say."""
        sentence = self._sentence(mark)
        before, _, after = sentence.partition(mark)
        before = cut_at_values(before, last=True)
        after = cut_at_values(after, last=False)
        things = self.words.things
        near = " # ".join(self._near(mark))
        nouns = "|".join({_single(thing.noun) for thing in things} | _ANY)
        shared = search(
            rf"\b(?:each|every|both|all)(?: one)?(?: of)?(?: the| its| these)?(?: (?:{'|'.join(COUNTS)}))?"
            rf"(?: [a-z]+)?? ({nouns})(?:e?s)?\b",
            near,
        ) or search(rf"\b(?:per|for each) ({nouns})\b|\bon the ({nouns})e?s\b", near)
        if shared and drag:
            noun = next(group for group in shared.groups() if group)
            owners = self._named(noun)
            return owners if owners else list(things) if noun in _ANY else None
        if search(rf"{_SAME}|<B\*>", f"{near} {before}{after}"):
            whole = drag and search(r"\b(?:each|every|both)\b", near)
            return list(things) if whole else None
        on = match_start(
            r",?(?: (?:acts?|acting|is|are|exerted|also|which|that))* (?:on|to|for) (?:the )?<B(\d)>(?! and)",
            after,
        ) or search(
            r"\b(?:on|of|for) (?:the )?<B(\d)> (?:is|are|=|of|totals|amounts to)(?: [a-z]+)? ?$",
            before,
        )
        if on and int(on[1]) < len(things):
            return [things[int(on[1])]]
        return None

    def shares(self, one: Told, case: Problem) -> None:
        """Every force acts on as many bodies as the text says, and on the ones it names."""
        if len(case.blocks) < 2:
            self._two_owners(one, case)
            return
        sizes: Counter[float] = Counter()
        for block in case.blocks:
            sizes.update(float(drag.size) for drag in block.drags)
            sizes.update(float(force.size) for force in block.forces)
        for size, times in sizes.items():
            marks = [
                mark
                for mark in dict.fromkeys(listed(r"<F\d+>", one.text))
                if (q := self.words.quantity(mark)).value is not None and _close(q.value, size)
            ]
            if not marks or any(self.words.quantity(mark).per for mark in marks):
                continue
            drag = any(_close(float(d.size), size) for b in case.blocks for d in b.drags)
            named = [self._things_of(mark, drag=drag) for mark in marks]
            masses = [
                block.mass
                for block in case.blocks
                for part in (
                    *(drag.size for drag in block.drags),
                    *(force.size for force in block.forces),
                )
                if _close(float(part), size)
            ]
            if all(owners is not None for owners in named):
                wanted = [
                    thing.mass.value if thing.mass is not None else None
                    for owners in named
                    for thing in owners or ()
                ]
                known = all(mass is not None for mass in wanted) and self._plain(case)
                if known and not _same_sizes(masses, [mass or 0.0 for mass in wanted]):
                    self._misplaced(marks[0])
                if times != len(wanted) and known:
                    self._misplaced(marks[0])
            elif times > len(marks) and not any(
                search(_SAME, self._sentence(mark)) for mark in marks
            ):
                self._misplaced(marks[0])

    def _two_owners(self, one: Told, case: Problem) -> None:
        """``500 N on the tractor and 3000 N on the plough`` are not both on one body."""
        if len(case.blocks[0].drags) < 2:
            return
        owners = set()
        for mark in dict.fromkeys(listed(r"<F\d+>", one.text)):
            before, after = self._near(mark)
            on = search(
                r"\b(?:on|of) (?:the |its |an? )?([a-z]+)(?: (?:is|of|are))?(?: only| about)? ?$",
                before,
            ) or match_start(r"(?: (?:acts?|acting))? on (?:the |its |an? )?([a-z]+)", after)
            on = (
                search(
                    r"\b(?:the|an?|and) ([a-z]+) (?:has|experiences|meets|feels|suffers|encounters|one)\b"
                    r"[^.;]{0,30}$",
                    before,
                )
                or on
            )
            if on and not search(rf"^{SURFACE}$|^(?:resistance|friction|force|drag)$", on[1]):
                owners.add(_single(on[1]))
        if len(owners) > 1:
            raise QuestionError(
                f"There are forces on {' and on '.join(f'the {o}' for o in sorted(owners))}, but I found only one "
                "body. Give each its mass."
            )

    def lifted(self, one: Told, case: Problem) -> None:
        """``She pulls it up with 100 N`` is no force along the floor."""
        for mark in dict.fromkeys(listed(r"<F\d+>", one.text)):
            size = self.words.quantity(mark).value
            before, after = self._near(mark)
            up = search(
                r"\b(?:pull|push|lift|press)\w*(?: (?!the\b|a\b|an\b|along\b)[a-z]+){0,2} (?:up|down)(?:wards?)?\b"
                r"(?! (?:the|a|an|along|to)\b)",
                f"{before} # {after}",
            )
            if size is None or not up or "pulley" in one.text or "°" in f"{before}{after}":
                continue
            if any(
                block.place is Place.FLOOR
                and force.direction in ("right", "left")
                and not force.angle
                and _close(float(force.size), size)
                for block in case.blocks
                for force in block.forces
            ):
                raise QuestionError(
                    f"The question says “{up[0].strip()}”, but I read the {self.words.quantity(mark).shown} as "
                    "pointing along the floor. Say which way it points."
                )

    def _plain(self, case: Problem) -> bool:
        """Whether every block is just one body of the text, with nothing added to it."""
        masses = [t.mass.value for t in self.words.things if t.mass and t.mass.value is not None]
        return all(any(_close(block.mass, mass) for mass in masses) for block in case.blocks)

    def _misplaced(self, mark: str) -> None:
        raise QuestionError(
            f"I could not tell on which bodies the {self.words.quantity(mark).shown} force acts. Say it for "
            "each of them, one by one."
        )

    # ----- Friction ---------------------------------------------------------------------------------

    def rubs(self, one: Told) -> None:
        """A coefficient belongs to the two surfaces that its own words name."""
        case = one.case
        for mark in dict.fromkeys(listed(r"<K\d+>", one.text)):
            size = self.words.quantity(mark).value
            sentence = self._sentence(mark)
            if size is None or not sentence:
                continue
            before, _, after = sentence.partition(mark)
            # The words after the last coefficient and before the next one speak about this one.
            near = f"{cut_at_values(before, last=True, kinds='K')} {cut_at_values(after, last=False, kinds='K')}"
            if search(r"\b(?:all|both|every|each|any)\b|\bbetween (?:them|<B\*>)\b.*\band\b", near):
                continue
            pair = search(
                r"\bbetween (?:the )?(?:two )?(?:<B\*>|<B\d>,? and (?:the )?<B\d>|blocks|boxes|them\b|bodies)",
                near,
            )
            ground = search(
                rf"\b(?:with|and|on|of|between)(?: the| a)? (?:[a-z]+ ){{0,2}}?{SURFACE}\b|"
                rf"\b{SURFACE}\b,? (?:for which|on which|where|whose)\b",
                near,
            )
            if isinstance(case, Stack):
                inside = any(v is not None and _close(v, size) for v in (case.static, case.kinetic))
                below = any(_close(v, size) for v in (case.floor_static, case.floor_kinetic))
                if pair and not ground and not inside or ground and not pair and not below:
                    raise QuestionError(
                        f"I could not tell which surfaces μ = {size:g} belongs to. Say “between the two "
                        "blocks” or “between the lower block and the floor”."
                    )
            elif isinstance(case, Problem) and len(case.blocks) > 1:
                owner = search(
                    rf"\bbetween (?:the )?<B(\d)> and (?:the |"
                    rf"its )?(?:[a-z]+ ){{0,2}}?(?:{SURFACE}|slope|plane|incline)\b",
                    near,
                )
                if (
                    owner is None
                    or search(r"<B\d>.*<B\d>", near)
                    or int(owner[1]) >= len(self.words.things)
                ):
                    continue
                mass = self.words.things[int(owner[1])].mass
                rough = [
                    block.mass
                    for block in case.blocks
                    if _close(block.static, size) or _close(block.kinetic, size)
                ]
                known = mass is not None and rough and self._plain(case)
                if known and mass is not None and mass.value is not None:
                    at = mass.value
                    if all(not _close(m, at) for m in rough):
                        raise QuestionError(
                            f"I could not tell which block μ = {size:g} belongs to. Say it for each block."
                        )

    # ----- Masses -------------------------------------------------------------------------------------

    def masses(self) -> None:
        """Every body with a mass is in one of the problems, alone or added to others."""
        there: list[float] = []
        for one in self.told:
            there += _masses(one.case)
        told = [
            thing.mass
            for thing in self.words.things
            if thing.mass is not None and thing.mass.value is not None
        ]
        if not told or not there or self.partly:
            return
        sizes = [quantity.value or 0.0 for quantity in told]
        said = " ".join(self.notes)
        for n, quantity in enumerate(told):
            size = sizes[n]
            if any(_close(size, mass) for mass in there) or quantity.shown in said:
                continue
            others = sizes[:n] + sizes[n + 1 :]
            if any(
                _close(size + sum(some), mass)
                for count in range(1, len(others) + 1)
                for some in combinations(others, count)
                for mass in there
            ):
                continue
            number = self.words.quantities.index(quantity)
            if number in self.used:
                if not any(isinstance(one.case, Problem) and one.case.tie for one in self.told):
                    self.extra.append(
                        f"The mass of {quantity.shown} plays no part in what is worked out."
                    )
                continue
            raise QuestionError(
                f"I could not find a place for the mass of {quantity.shown}. Say how it is joined to the rest."
            )

    # ----- Motion -------------------------------------------------------------------------------------

    def motion(self, one: Told) -> None:
        """What the text says about the motion shows in the solution."""
        case, text = one.case, one.text
        # What only a question or a condition says is no information.
        plain = " ".join(text[a:b] for a, b in sentences(text) if not CUE.search(text[a:b].strip()))
        if isinstance(case, Problem) and (
            said := search(
                r"\brelative to (?:the |an? |its |this |that )?(?!ground|floor|earth|road|horizontal|table|"
                r"vertical|surface|water|observer|shore)(?:[a-z]+|<B\d>)",
                text,
            )
        ):
            raise QuestionError(
                f"“{self._typed(said[0])}” compares two bodies that both move, which this app cannot do."
            )
        if not isinstance(case, Problem) or one.later:
            return
        surfaces = {
            said[1]
            for said in every(
                rf"\b(smooth|frictionless|rough) (?:[a-z]+ ){{0,1}}?{SURFACE}\b", text
            )
        }
        if len(case.blocks) == 1 and "rough" in surfaces and len(surfaces) > 1:
            raise QuestionError(
                "It moves over a smooth and over a rough surface here. Ask about one of them at a time."
            )
        a = next((x.value for x in one.solution.answers if x.key == "a"), None)
        moving = a is not None and abs(a) > 1e-9
        upright = search(
            r"\b(?:accelerat\w*|mov(?:es|ing)|ris(?:es|ing)|falls?|falling)(?: (?:it|<B\d>))?(?: [a-z]+)? "
            r"(?:vertically|upwards?|downwards?)\b(?! (?:along|the|a|an)\b)",
            text,
        )
        slides = search(r"\b(?:slid|fall|slip|drop)\w* (?:vertically )?down(?:wards?)?\b", plain)
        slides = slides or next(
            (
                ask
                for a, b in sentences(text)
                if (ask := search(r"\b(?:slides?|falls?|drops?) down(?:wards?)?\b", text[a:b]))
            ),
            None,
        )
        upright = upright or slides
        if upright and all(block.place is Place.FLOOR for block in case.blocks):
            raise QuestionError(
                f"The question says “{self._typed(upright[0])}”, but I read a level floor. Say what lifts it or "
                "lets it down."
            )
        rests = search(
            r"\b(?:is|are|remains?|stays?|kept|lies|sits|held|stands?) (?:completely |still )?(?:at rest|stationary|"
            r"motionless|in (?:static )?equilibrium)\b(?! (?:and|when|until|initially|before|on|at first|then|"
            r"after|for|as|if|at the|relative))",
            plain,
        )
        if (
            moving
            and rests
            and not search(
                rf"\bthen\b|\breleased?\b|\bwhen\b|\bif\b|\binitially\b|\buntil\b|\bnow\b|\bbefore\b|\bstarts?\b|"
                rf"\bsuddenly\b|\bapplied\b|{REMOVED}",
                text,
            )
        ):
            raise QuestionError(
                f"The question says “{self._typed(rests[0])}”, but what I read would speed up. Say what "
                "holds it, or what moves."
            )
        slows = search(
            r"\b(?:decelerat(?:es|ing)|slows? down|slowing|is slowed|retard(?:s|ing)|"
            r"brings? (?:it|<B\d>) to (?:rest|a (?:stop|halt)))\b",
            plain,
        )
        if (
            slows
            and a is not None
            and len(case.blocks) == 1
            and (way := start_direction(case))
            and moving
            and not search(r"\bthen\b|\bafter\b|\bbefore\b|\bwhen\b", plain)
        ):
            back = next((x.detail for x in one.solution.answers if x.key == "a"), "")
            heading = case.blocks[0].heading or (case.given.heading if case.given else "")
            if heading and way and heading in back.split():
                raise QuestionError(
                    f"The question says “{self._typed(slows[0])}”, but what I read would speed up."
                )

    def _typed(self, said: str) -> str:
        """Marked words as the reader typed them."""
        place = self.text.find(said)
        if place < 0:
            return swap(r"<[^>]*>", "it", said)
        start, end = self.words.marked.span(place, place + len(said))
        return swap(r"\s+", " ", self.original[start:end]).strip()

    # ----- What was left out ------------------------------------------------------------------------------

    def both(self) -> None:
        """``Find both coefficients``, ``in each stage``: more than one answer is wanted."""
        asked = search(
            r"\bboth (?:the )?(?:coefficients|accelerations|speeds|angles|distances|times|parts|cases|stages|"
            r"phases|situations|masses)\b|"
            r"\b(?:in|for|during|on) (?:each|either) (?:part|case|stage|phase|situation)\b",
            " ".join(
                self.words.text[a:b]
                for a, b in sentences(self.words.text)
                if CUE.search(self.words.text[a:b].strip())
            ),
        )
        asked = asked or search(r"\bcompare\b[^.]*\bwith (?:that|the one)\b", self.words.text)
        found = sum(len(one.solution.asked) for one in self.told)
        again = search(
            r"(?<=[.?!] )and (?:what )?(?:when|if|while|during|once|after|as soon as)\b[^.?!]*\?|"
            r"(?<=\? )[^?]*\. [^.?]*\bnow\b[^.?]*\?",
            self.text,
        )
        if again and len(self.told) < 2:
            self.extra.append(
                f"“{self._typed(again[0])}” is a second situation. Only one of the two is worked out."
            )
        if asked and found < 2:
            self.extra.append(
                f"The question says “{self._typed(asked[0])}”, but only one of them is worked out."
            )

    def left_out(self) -> list[str]:
        """Every clause with physics in it that shows nowhere, quoted."""
        facts = _Facts(self.told, self.words, self.notes)
        text = self.words.text
        notes: list[str] = []
        for start, end in sentences(text):
            place = start
            for piece in re.split(_CLAUSE, text[start:end]):
                here = text.find(piece, place)
                place = here + len(piece)
                if not piece.strip() or self._shows(piece, facts):
                    continue
                a, b = self.words.marked.span(here, place)
                shown = swap(r"\s+", " ", self.original[a:b]).strip(" ,.;:?!")
                if shown:
                    notes.append(f"I did not use this: “{shown}”.")
        return notes

    def _shows(self, clause: str, facts: _Facts) -> bool:
        for mark in listed(r"<[A-Z]\d+>", clause):
            if mark[1] == "B":
                continue
            number = int(mark[2:-1])
            quantity = self.words.quantities[number]
            if mark[1] == "V" and quantity.value is None and number not in self.used:
                return False
            if number in self.used or self.words.quantities[number].use:
                return True
        if CUE.search(clause.strip()) or search(
            r"^\W*(?:\([a-z]\)|and\b|find\b)|\bin terms of\b|<K\d+>", clause
        ):
            return True
        clause = swap(
            r"\b(?:no|without|negligible|ignor\w+|neglect\w*|smooth|frictionless|not any)\b[^,.;]*"
            r"\b(?:friction|resistance|drag)\w*|\b(?:friction|resistance|drag)\w*[^,.;]*"
            r"\b(?:negligible|ignored|neglected|small|absent|not present|disregarded|discounted)\b|"
            r"\bgiven an? (?:[a-z]+ )?(?:push|kick|shove)\b|\b(?:and|or) \S{1,5} only\b",
            " ",
            clause,
        )
        return all(shown(facts) for pattern, shown in _TOPICS if search(pattern, clause))


_CLAUSE = r"[,;:]| but | while | until (?=<|the|it)| which | who | so that | after which | whereas "


class _Facts:
    """What all the problems together contain."""

    def __init__(self, told: Sequence[Told], words: Words, notes: Sequence[str]) -> None:
        self.told = told
        self.notes = " ".join([*notes, *(note for one in told for note in one.notes)])
        masses = [q for q in words.quantities if q.kind == "M" and q.end > q.start]
        #: How many bodies have a mass of their own in the text.
        self.weighed = len({q.start for q in masses} if len(words.things) > 1 else masses[:1])
        self.text = " ".join(one.text for one in told)
        cases = [one.case for one in told]
        self.rows = [case for case in cases if isinstance(case, Problem)]
        self.others = [case for case in cases if not isinstance(case, Problem)]
        self.blocks: list[Block] = [block for case in self.rows for block in case.blocks]
        self.unknown = {case.unknown.kind for case in self.rows if case.unknown is not None}
        self.answers = {a.key for one in told for a in one.solution.asked}

    @property
    def rough(self) -> bool:
        return (
            any(b.static or b.kinetic or b.drags for b in self.blocks)
            or bool(self.unknown & {"friction", "drag"})
            or any(isinstance(case, Stack | Carried) for case in self.others)
            or bool(self.answers & {"f", "μ"})
        )

    @property
    def held_back(self) -> bool:
        return self.rough or any(isinstance(case, Lift) for case in self.others)

    @property
    def speeds_change(self) -> bool:
        return any(
            a.key == "a" and (a.value is None or abs(a.value) > 1e-9)
            for one in self.told
            for a in one.solution.answers
        ) or any(isinstance(c, Lift | Carried | Stack | Movable) for c in self.others)

    @property
    def spring(self) -> bool:
        return any(case.start or case.end for case in self.rows) or any(
            force.spring for block in self.blocks for force in block.forces
        )

    @property
    def pulley(self) -> bool:
        return (
            any(PULLEY in case.joints for case in self.rows)
            or any(isinstance(case, Movable) for case in self.others)
            or len(self.blocks) == len(self.told)
            and any(block.forces for block in self.blocks)
        )

    @property
    def bodies(self) -> int:
        """How many bodies there are; loads that were added up count one by one."""
        return max(
            (
                2
                if isinstance(case, Stack | Carried | Movable)
                or isinstance(case, Lift)
                and case.lift_mass is not None
                else len(case.blocks)
                if isinstance(case, Problem)
                else 1
                for case in (one.case for one in self.told)
            ),
            default=0,
        ) + (1 if any(" + " in note for one in self.told for note in one.notes) else 0)

    @property
    def pulls(self) -> int:
        """How many forces act besides the weight, the ground and what joins the bodies."""
        counts = [sum(len(b.forces) + len(b.drags) for b in case.blocks) for case in self.rows]
        counts += [len(case.pulls) if isinstance(case, Knot) else 1 for case in self.others]
        return max(counts, default=0)

    @property
    def forces(self) -> int:
        """The same with the ropes and rods between the bodies."""
        ropes = [len(c.joints) + (c.start is not None) + (c.end is not None) for c in self.rows]
        return self.pulls + max(ropes, default=0)

    @property
    def rates(self) -> list[float | None]:
        return [
            answer.value
            for one in self.told
            for answer in one.solution.answers
            if answer.key == "a"
        ]

    @property
    def changes(self) -> bool:
        """Whether a value was changed on the way."""
        return search(r"chang|doubled|halved|new|second problem|has ended", self.notes) is not None

    @property
    def steady(self) -> bool:
        return (
            any(case.given is not None and case.given.kind == "steady" for case in self.rows)
            or any(rate is not None and abs(rate) < 1e-6 for rate in self.rates)
            or any(isinstance(case, Lift) and not case.acceleration for case in self.others)
            or any(isinstance(case, Movable | Stack) for case in self.others)
            or any(
                " steady" in note or "constant speed" in note
                for one in self.told
                for note in one.notes
            )
        )

    @property
    def still(self) -> bool:
        return (
            any(rate is not None and abs(rate) < 1e-6 for rate in self.rates)
            and not any(
                case.given is not None and case.given.kind == "steady" for case in self.rows
            )
            or any(isinstance(case, Knot | Movable | Lift) for case in self.others)
            or any(case.tie is not None or case.after is not None for case in self.rows)
            or any(case.journey is not None and not case.journey.start for case in self.rows)
            or not self.rates
            or any(
                case.given is not None and case.given.kind in ("rest", "slipping")
                for case in self.rows
            )
        )

    @property
    def slowing(self) -> bool:
        return bool(self.others) or any(
            case.journey is not None
            and (case.journey.start or 0.0) > (case.journey.end or 0.0)
            or any(b.speed for b in case.blocks)
            or case.given is not None
            and case.given.kind == "acceleration"
            and len(listed(r"slow|decel|retard|brak|\bto rest\b|\bstop", self.text)) > 1
            for case in self.rows
        )

    @property
    def pushed(self) -> bool:
        return (
            any(block.forces or block.drags for block in self.blocks)
            or bool(self.others)
            or self.pulley
            or self.spring
            or "force" in self.unknown
        )

    @property
    def moments(self) -> bool:
        return (
            len(self.told) > 1
            or any(one.later for one in self.told)
            or any(
                case.after is not None
                or case.journey is not None
                or any(b.speed for b in case.blocks)
                for case in self.rows
            )
        )


_WHO = rf"(?:{NOUN}|{NOUNS})"
_TOPICS: tuple[tuple[str, Callable[[_Facts], bool]], ...] = (
    # More bodies and more forces than there are.
    (
        rf"\b(?:second|another|further|extra|additional|identical|similar|third) (?:[a-z]+ ){{0,2}}?{_WHO}\b",
        lambda f: f.bodies > f.weighed,
    ),
    (
        rf"\b(?:an?|one|two|three|some|another) (?:[a-z]+ ){{0,2}}?{_WHO} (?:is |are |now |then |also )*"
        r"(?:sits?|stands?|lies?|rests?|sitting|standing|lying|placed|put|jumps?|climbs?|gets?|steps?) (?:[a-z]+ )?"
        r"(?:on|onto|in|into)(?: top of)? (?:it\b|<B\d>|them\b)",
        lambda f: f.bodies > f.weighed,
    ),
    (
        r"\b(?:second|another|further|extra|additional|third) (?:[a-z]+ ){0,2}?(?:force|push|pull)\b",
        lambda f: f.pulls > 1,
    ),
    (
        r"\b(?:second|another|further|extra|additional|third) (?:[a-z]+ ){0,2}?(?:rope|string|cord|cable)\b",
        lambda f: f.forces > 1,
    ),
    # Another moment, or a change on the way.
    (
        r"\b(?:doubles|halves|(?<!angle )is (?:then |now )?(?:doubled|halved|increased|reduced|"
        r"decreased|removed|changed)|"
        r"(?:increases|decreases|grows|drops|changes) (?:to|by|after|when|steadily|then))\b",
        lambda f: f.changes,
    ),
    (
        r"\b(?:then|later|after (?:that|this)|suddenly|halfway|afterwards|finally) "
        r"(?:it |<B\d> )?(?:enters|reaches|comes|goes|moves|slides|meets|hits|gets|runs|starts|stops|falls|breaks|"
        r"turns|slows|speeds)\b",
        lambda f: f.moments or f.pulley,
    ),
    (
        r"\b(?:half|part|patch|section|stretch|portion) (?:[a-z]+ ){0,4}?(?:is |are )?(?:smooth|rough|"
        r"frictionless|icy)\b|\b(?:smooth|rough|icy|frictionless) (?:part|patch|section|stretch|portion)\b",
        lambda f: f.moments and len(f.told) > 1,
    ),
    # What is said about the motion.
    (STEADY, lambda f: f.steady),
    (
        r"\b(?:remains?|stays?|is|are|stand|stands|kept|held) (?:completely |still |"
        r"again )?(?:at rest|stationary|motionless|"
        r"in (?:static )?equilibrium)\b",
        lambda f: f.still or search(r"\breleas|\blet go\b|\blets go\b", f.text) is not None,
    ),
    (r"\b(?:slowing|slows) down\b|\bdecelerat(?:es|ing)\b|\bloses speed\b", lambda f: f.slowing),
    (
        rf"(?<!\bon )(?<!\bup )(?<!\bdown )(?<!\balong )(?<!\bin )(?<!\bwith )(?<!\band )(?<!\bof )"
        rf"\b(?:the|this|that) (?:[a-z]+ )?(?:{SURFACE}|{SLOPE}|pulley|ceiling|wall)(?: itself|"
        rf" too| also| <B\d>)* (?:is |then |now )*"
        r"(?:accelerat|mov|slid|rotat|turn|ris|fall|tilt|shak|vibrat)\w*",
        lambda f: any(isinstance(case, Carried) for case in f.others),
    ),
    (
        r"\bpulley (?:itself )?(?:(?:has|of|with) (?:a |some )?(?:mass|moment|radius|friction)|"
        r"is (?:rough|heavy|not|accelerat|mov))",
        lambda f: False,
    ),
    (
        r"\bright angles to (?:the first|it|each other|the other)|\bperpendicular to (?:the first|each other)",
        lambda f: f.pulls > 1,
    ),
    (r"\bfriction(?!less)|\brough\b", lambda f: f.rough),
    (r"\bresist\w*|\bdrag force\b|\bair drag\b", lambda f: f.held_back),
    (r"\baccelerat\w*|\bdecelerat\w*|\bslow(?:s|ing) down|\bspeed(?:s|ing) up", lambda f: f.speeds_change),
    (r"\bspring\b(?![- ](?:balance|scale))", lambda f: f.spring),
    (r"\bpulleys?\b", lambda f: f.pulley),
    (r"\b(?:force|push(?:es|ed)?|pull(?:s|ed)?)\b", lambda f: f.pushed),
    (
        rf"\buntil\b|\bafterwards\b|{REMOVED}",
        lambda f: (
            f.moments
            or any(isinstance(case, Lift) for case in f.others)
            or any(case.given is not None and case.given.kind == "slipping" for case in f.rows)
        ),
    ),
    (r"\bonly\b(?! by| if| friction| when)|\brelative to\b(?! the (?:floor|ground))", lambda f: False),
)  # fmt: skip


def _single(noun: str) -> str:
    return ONE.get(noun, noun if noun.endswith("ss") else noun.removesuffix("s"))


def cut_at_values(text: str, *, last: bool, kinds: str = "F") -> str:
    """The words next to a value, up to the neighbouring value of the same kind."""
    pieces = re.split(rf"<[{kinds}]\d+>", text)
    if len(pieces) == 1:
        return text
    return own_words(pieces[-1])[1] if last else own_words(pieces[0])[0]


def _same_sizes(one: list[float], two: list[float]) -> bool:
    return len(one) == len(two) and all(
        _close(a, b) for a, b in zip(sorted(one), sorted(two), strict=True)
    )


def _masses(case: Case) -> list[float]:
    if isinstance(case, Problem):
        return [float(block.mass) for block in case.blocks]
    if isinstance(case, Stack):
        return [case.top, case.bottom]
    if isinstance(case, Movable):
        return [case.load, *([case.other.mass] if case.other else [])]
    if isinstance(case, Lift):
        return [m for m in (case.mass, case.lift_mass) if m is not None]
    return [case.mass] if case.mass is not None else []


__all__ = ["Told", "look_again"]
