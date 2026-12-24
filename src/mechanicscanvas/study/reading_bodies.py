"""The blocks, cars and people of a question, wherever they are mentioned."""

from __future__ import annotations

import re
from collections.abc import Callable

from mechanicscanvas.formatting import exact

from .reading_layout import mark_lists
from .reading_numbers import (
    Maker,
    forces_as_weights,
    masses_as_names,
    scales_to_forces,
    tidy,
    weights_to_masses,
)
from .reading_requests import TERMS
from .words import (
    ADJ,
    COUNTS,
    DET,
    NOUN,
    NOUNS,
    ONE,
    PEOPLE,
    ROD_WORDS,
    STOP,
    STRING,
    THINGS,
    Marked,
    Quantity,
    Thing,
    Unread,
    Words,
    every,
    listed,
    match_start,
    search,
    swap,
)

# ----- Bodies in the text ---------------------------------------------------------------------

_M = r"<M\d+>"
_ML = rf"{_M}(?:(?:, and |, | and | & )(?:an? |the |of mass )?{_M})*"
_BL = r"<B\d>(?:(?:, and |, | and | & )<B\d>)*"
_NOISE = (
    r"(?:inextensible|inelastic|unstretchable|non-stretchable|inextendable|massless|"
    r"weightless|thin|taut|"
    r"strong|ideal|(?<!how )(?<!so )small(?! as)|(?<!how )(?<!so )(?<!as )heavy|loaded|empty|wooden|"
    r"metal|steel|"
    r"plastic|(?<!how )(?<!so )large(?! as)|(?<!how )(?<!so )big|solid|identical(?= <M)|"
    r"toy|model(?! rocket)|rigid|perfectly|completely|very|perfect|straight(?! (?:up|down))|uniform(?! "
    r"(?:speed|velocity|acceleration|rate|motion|ly|rod|beam|plank|ladder))|"
    r"(?<!spring )(?<!force )(?<!stiffness )constant(?! (?:speed|velocity|rate|"
    r"acceleration|<|of|k\b))|"
    r"fixed(?= (?:smooth |frictionless )?pulley)|single(?= (?:fixed |smooth )?(?:pulley|"
    r"string|rope)))"
)


#: Words for a body that may already have been called something else.
_ANY = frozenset(
    [
        "mass",
        "block",
        "body",
        "object",
        "particle",
        "load",
        "weight",
        "box",
        "item",
        "thing",
        "vehicle",
        "crate",
        "package",
        "parcel",
    ]
) | {""}
_ALIKE = (
    frozenset(PEOPLE),
    frozenset(("sled", "sledge", "sleigh", "toboggan")),
    frozenset(("lift", "elevator", "cage", "hoist")),
    frozenset(("lorry", "truck", "van", "pickup")),
    frozenset(("trolley", "cart", "wagon", "waggon", "carriage", "coach", "truck")),
    frozenset(("trailer", "caravan")),
    frozenset(("car", "hatchback", "saloon", "taxi")),
    frozenset(("train", "locomotive", "engine")),
    frozenset(("ball", "sphere", "bob", "stone", "rock", "boulder")),
)


def _may_be(one: str, other: str) -> bool:
    """Whether "the 5 kg box" can be the crate of 5 kg. A car and a trailer are always two."""
    return (
        one == other
        or one in _ANY
        or other in _ANY
        or any(one in group and other in group for group in _ALIKE)
    )


class Bodies:
    """Finds the blocks of the question and puts ``<B0>`` wherever one is mentioned."""

    def __init__(self, marked: Marked, found: list[Quantity], names: list[str]) -> None:
        self.marked = marked
        self.found = found
        self.names = names
        self.things: list[Thing] = []

    def run(self) -> None:
        if search(r"\bspring\b", self.marked.text, re.I):
            # "How far does it stretch with 0.9 kg?"
            self.sub(rf"\b(with|for|under) ({_M})(?=[?.,])", r"\1 a mass of \2")
        self.named()
        self.people()
        self.plain()
        self.masses_of_named()
        self.several()
        self.single()
        self.one_and_other()
        self.compared()
        self.without_mass()
        self.springs()
        self.mentions()

    def sub(self, pattern: str, new: str | Callable[[re.Match[str]], str | None]) -> None:
        self.marked.sub(pattern, new)

    def quantity(self, mark: str) -> Quantity:
        return self.found[int(mark[2:-1])]

    def add(self, noun: str, mass: str | None = None, *, same: bool = False, name: str = "") -> str:
        """The mark of the body with this mass, made if there is none yet (or ``same``)."""
        quantity = self.quantity(mass) if mass else None
        if quantity is not None and not same:
            alike = [
                n
                for n, thing in enumerate(self.things)
                if thing.mass is not None
                and thing.mass.value == quantity.value
                and thing.mass.letter == quantity.letter
                and thing.mass.count == quantity.count
                and _may_be(thing.noun, ONE.get(noun.strip(), noun.strip()))
            ]
            if len(alike) == 1:
                quantity.use = "same"
                return f"<B{alike[0]}>"
            if alike:
                quantity.use = "same"
                return "<B?>"
        if len(self.things) >= 6:
            raise Unread("More than six blocks are too many for this app.")
        noun = noun.strip() or "block"
        thing = Thing(ONE.get(noun, noun), name, quantity)
        self.things.append(thing)
        if quantity is not None:
            quantity.use = f"mass of {thing.name or 'the ' + thing.noun}"
        return f"<B{len(self.things) - 1}>"

    def _each(self, noun: str, masses: list[str]) -> str:
        """One body for every mass of a list: "masses of 5 kg and 5 kg" are two bodies."""
        made: list[str] = []
        for mass in masses:
            mark = self.add(noun, mass)
            made.append(self.add(noun, mass, same=True) if mark in made else mark)
        return " and ".join(made)

    def give(self, body: str, mass: str) -> None:
        thing = self.things[int(body[2])]
        quantity = self.quantity(mass)
        if thing.mass is not None and thing.mass is not quantity:
            if thing.mass.value == quantity.value and thing.mass.letter == quantity.letter:
                quantity.use = "same"
            return  # A changed mass stays unused, so that it is dealt with or reported.
        thing.mass = quantity
        quantity.use = f"mass of {thing.called if thing.name else 'the ' + thing.noun}"

    # ----- Names ------------------------------------------------------------------------------

    def named(self) -> None:
        nouns = f"(?:(?i:{NOUN}|{NOUNS}))"
        # Numbered blocks: "block 1", "crates 1 and 2".
        for match in list(
            every(rf"\b{nouns} <N(\d+)>(?:, <N(\d+)>)? and <N(\d+)>", self.marked.text)
        ):
            numbers = [int(n) for n in match.groups() if n]
            if [self.found[n].value for n in numbers] != [1.0, 2.0, 3.0][: len(numbers)]:
                continue
            for n in numbers:
                self.found[n].use = "count"
            marks = " and ".join(f"№{k + 1}" for k in range(len(numbers)))
            self.marked.sub(re.escape(match[0]), marks)
        for match in list(every(rf"\b({nouns}) <N(\d+)>", self.marked.text)):
            value = self.found[int(match[2])].value
            if value in (1.0, 2.0, 3.0) and match[1].lower() not in ONE:
                label = f"№{int(value)}"
                self.found[int(match[2])].use = "count"
                self.marked.sub(rf"\b{nouns} <N{match[2]}>", label)
        for label in sorted(set(listed(r"№\d", self.marked.text))):
            mark = self.add("block")
            self.things[int(mark[2])].label = label
            self.marked.sub(label, mark)
        kinds = {}
        for name in self.names:
            kind = search(
                rf"\b({nouns}),? \(?(?:[a-z]+ )?(?:[A-Z](?:, and |, | and ))*{name}\b",
                self.marked.text,
            )
            kinds[name] = kind[1].lower() if kind else "block"
        for name in self.names:
            mark = self.add(kinds[name], name=name)
            self.marked.sub(rf"\bm_\{{?{name}\}}?(?!\w)", f"mass of {mark}")
            if name == "A":
                self.marked.sub(r"(?<![<\w'])A(?![\w>'])", self._article(mark))
            else:
                self.marked.sub(rf"(?<![<\w']){name}(?![\w>])", mark)

    def _article(self, mark: str) -> Callable[[re.Match[str]], str | None]:
        """At the start of a sentence, "A" may be the article: "A force acts on B"."""
        verbs = (
            r"is|has|had|and|or|hangs?|hits?|reaches|does|moves?|rests?|lies|sits|on|to|"
            r"by|will|can|starts?|"
            r"descends?|rises|falls|accelerates?|was|begins?|exerts?|slides?|just|stays?|"
            r"remains?|of|with|"
            r"when|against|in|after|before|leaves|strikes|loses|being|only|directly|"
            r"travels|weighs|at|from|"
            r"towards|comes|over|up|down|must|should|than|using|as|for|so|via|passes|"
            r"below|above|pulls|pushes"
        )

        def choose(match: re.Match[str]) -> str | None:
            text = self.marked.text
            before, after = text[: match.start()].rstrip(), text[match.end() :]
            starts = not before or before[-1] in ".?!:;)"
            if starts and not match_start(rf"\s(?:{verbs})\b|\s?[,.;)]", after):
                return None
            return mark

        return choose

    def people(self) -> None:
        """``Ben (55 kg) stands on a scale``: a name that has a mass is a person."""
        names = {
            match[1]
            for match in every(
                rf"\b([A-Z][a-z]{{2,11}})(?: \((?:of )?(?:mass )?(?:of |= ?)?{_M}\)|,? (?:who )?(?:has|"
                rf"with|of|is) "
                rf"(?:a )?mass (?:of )?{_M}|,? (?:who |whose )?(?:weighs|mass is) {_M})",
                self.marked.text,
            )
        }
        told = [
            name
            for name in names
            if name.lower() not in {*ONE, *THINGS, *PEOPLE}
            and not search(rf"\b{name.lower()}\b", self.marked.text)
        ]
        if len(told) > 1:
            # Two people: each keeps its own name.
            for name in sorted(told, key=self.marked.text.find):
                mark = self.add("person", name=name if len(name) <= 4 else "")
                self.sub(rf"\b{name}\b", mark)
            return
        for name in names:
            small = name.lower()
            if (
                small in ONE
                or small in THINGS
                or small in PEOPLE
                or search(rf"\b{small}\b", self.marked.text)
            ):
                continue
            self.sub(rf"\b{name}\b(?!')", "the person")
            self.sub(rf"\b{name}(?=')", "the person")

    def plain(self) -> None:
        """Lower case and no words that change nothing."""
        # A line of trucks and a straight line are no ropes.
        self.marked.sub(
            r"\bstraight (up|down)(?:wards?)?\b(?! (?:the|an?|this|its) )",
            r"vertically \1wards",
            re.I,
        )
        self.marked.sub(
            r"\bin (?:a |one |the same )?(?:straight |single )?lines?\b", "in a row", re.I
        )
        self.marked.sub(
            r"\b(?:straight[- ])?lines? of (motion|action|travel)\b", r"direction of \1", re.I
        )
        self.marked.sub(r"\b(?:along (?:a|the)|in a) (?:straight )?line\b(?! of)", "in a row", re.I)
        self.marked.text = swap(
            r"(<[^>]*>|(?<![A-Za-z])[MT](?![A-Za-z']))|.",
            lambda m: m[1] or m[0].lower(),
            self.marked.text,
        )
        for thing in self.things:
            thing.noun = thing.noun.lower()
        self.sub(rf"\b{_NOISE},? ", "")
        self.sub(rf"\b{_NOISE},? ", "")
        self.sub(
            r"(?<!traffic )(?<!street )\blight,? (?=(?:and )?(?:smooth |movable |[a-z]+ )?"
            rf"(?:{STRING}|{ROD_WORDS}|pulleys?|springs?|platform|frame|scale)\b)",
            "",
        )
        self.sub(
            r"\b(?:and |, )?(?:of|with|has|having) (?:a )?negligible (?:mass|weight)(?: "
            r"and friction)?",
            "",
        )
        self.sub(
            r"\b(?:whose|the) mass(?:es)?(?: of [a-z ]{3,20}?)? (?:is|are|can be|may be) "
            r"(?:negligible|neglected|ignored)",
            "",
        )
        self.sub(r"\btow-?bar\b|\btow bar\b", "tow-bar")

    # ----- Masses -----------------------------------------------------------------------------

    def _pairs(self, bodies: str, masses: str, together: bool) -> bool:
        body = listed(r"<B\d>", bodies)
        mass = listed(_M, masses)
        if len(mass) == 1 and len(body) > 1:
            if not together:
                return False
            for one in body:
                self.give(one, mass[0])
            return True
        if len(body) != len(mass):
            raise Unread(f"There are {len(body)} blocks here but {len(mass)} masses.")
        for one, two in zip(body, mass, strict=True):
            self.give(one, two)
        return True

    def masses_of_named(self) -> None:
        if not self.things:
            return
        # "A and B are particles of masses 2 kg and 3 kg".
        self.sub(
            rf"({_BL}) are (?:two |three |both )?{ADJ}{{0,2}}{NOUNS} (?=(?:of|with|having|whose) (?:the )?mass)",
            r"\1 ",
        )
        nouns = f"(?:{NOUN}|{NOUNS})"
        self.sub(
            rf"\b(?:(?:{DET}|two|three|both) )?{ADJ}{{0,3}}{nouns},? "
            r"\(?(?:(?:called|labelled|labeled|named|marked) )?(?=<B)",
            "",
        )

        def owned(match: re.Match[str]) -> str | None:
            whole = match[0]
            together = bool(search(r"\b(?:each|equal|same|both)\b", whole))
            return match["b"] if self._pairs(match["b"], match["m"], together) else None

        verb = r"(?:of|has|have|had|having|with|whose|is|are|which has|that has|which have)"
        self.sub(
            rf"(?P<b>{_BL})\)?,? ?\(?(?:(?:each|both) )?(?:{verb} )*(?:(?:the|an?|their|"
            rf"each|its) )?"
            rf"(?:(?:same|equal|respective|total) )?mass(?:es)?(?: (?:of|is|are|=|equal "
            rf"to|each))* ?(?P<m>{_ML})\)?(?:,? respectively)?(?: each)?",
            owned,
        )
        self.sub(
            rf"(?:the )?mass(?:es)? of (?P<b>{_BL}) ?(?:is|are|=) (?:both )?(?P<m>{_ML})"
            r"(?:,? respectively)?",
            owned,
        )
        self.sub(rf"(?P<b><B\d>),? ?\(?(?:(?:of|is|weighs|=) )?(?P<m>{_M})\)?(?! {nouns})", owned)

        # "Crates X and Y, each of 8 kg".
        self.sub(
            rf"(?P<b><B\d>(?:(?:, and |, | and | & )<B\d>)+),? ?\(?(?:(?:are|of|weigh|weighing) )*"
            rf"(?:(?:each|both) (?:(?:of|is|weighs|weighing|weigh|are) )?(?P<m>{_M})\)?|(?P<m2>{_M}) each\b)",
            lambda m: m["b"] if self._pairs(m["b"], m["m"] or m["m2"], True) else None,
        )

        def before(match: re.Match[str]) -> str:
            self.give(match[2], match[1])
            return match[2]

        self.sub(rf"(?:{DET} )?({_M}),? (?:{ADJ}{{0,2}}{nouns},? )?\(?(<B\d>)\)?", before)

    def several(self) -> None:
        """``two blocks of mass 3 kg and 5 kg`` and its many relatives."""

        def many(match: re.Match[str]) -> str | None:
            masses = listed(_M, match["m"])
            noun = ONE.get(match["n"], match["n"])
            count = COUNTS.get((match["c"] or "").strip(), 0)
            together = search(r"\b(?:each|equal|same|identical|both)\b", match[0])
            if len(masses) == 1 and (together or count):
                if not together:
                    return None
                return " and ".join(self.add(noun, masses[0], same=True) for _ in range(count or 2))
            if count and count != len(masses):
                raise Unread(
                    f"The question speaks of {count} {match['n']}, but gives {len(masses)} masses."
                )
            if len(masses) == 1:
                return None
            bare = [n for n, t in enumerate(self.things) if t.mass is None and t.label]
            if len(bare) == len(masses) == len(self.things):
                # "Boxes with masses m₁ and m₂ ... box 1 ... box 2".
                for n, mass in zip(bare, masses, strict=True):
                    self.give(f"<B{n}>", mass)
                    self.things[n].noun = noun
                return " and ".join(f"<B{n}>" for n in bare)
            return self._each(noun, masses)

        verb = (
            r"(?:of|with|having|have|has|whose|which have|that have|are of|which are of|"
            r"weighing|and|are|are given|each of|each with|each having|each have|both of|both with)"
        )
        same = r"(?:(?:the|an?) )?(?:(?:same|equal|identical|respective|different|unequal) )?"
        self.sub(
            rf"\b(?:the )?(?P<c>two |three |four |five |six |both )?(?:equal |other )?"
            rf"{ADJ}{{0,3}}(?P<n>{NOUNS})\b[ ,(]*"
            rf"(?:{verb} )*{same}(?:mass(?:es)?)?(?: (?:of|are|is|=|equal to|each))* ?"
            rf"(?P<m>{_ML})\)?(?:,? respectively)?,?(?: each)?",
            many,
        )
        # "Two inflatable tubes in a line, each of mass 90 kg": any noun will do here.
        self.sub(
            rf"\b(?P<c>two |three |four |five |six ){ADJ}{{0,3}}(?P<n>(?!{STOP}\b)[a-z]{{3,}}s)\b"
            rf"(?: [a-z]+){{0,3}},? each (?:of|with|having|has|have) (?:a )?mass (?:of )?(?P<m>{_M})",
            many,
        )

        def counted(match: re.Match[str]) -> str:
            count = COUNTS[match[1]]
            return " and ".join(self.add(match[3], match[2], same=True) for _ in range(count))

        self.sub(
            rf"(?<![\w-])(two|three|four|five|six) (?:equal )?{ADJ}{{0,2}}({_M}) {ADJ}{{0,2}}({NOUNS})\b",
            counted,
        )

        def row(match: re.Match[str]) -> str:
            noun = ONE.get(match[2], match[2])
            return self._each(noun, listed(_M, match[1]))

        self.sub(
            rf"(?:\b(?:the|an?) )?({_M}(?:(?:, and |, | and )(?:the |an? )?{_M})+) {ADJ}{{0,2}}"
            rf"({NOUNS}|{NOUN})\b",
            row,
        )

        def apart(match: re.Match[str]) -> str | None:
            """``Two blocks are joined by a string. Their masses are 3 kg and 5 kg.``"""
            nouns = listed(rf"\b{NOUNS}\b", self.marked.text[: match.start()])
            nouns = [noun for noun in nouns if noun != "masses"] or nouns
            masses = listed(_M, match["m"])
            if len(masses) < 2 or any(self.quantity(mass).use for mass in masses):
                return None
            noun = ONE.get(nouns[-1], "block") if nouns else "mass"
            return self._each(noun, masses)

        self.sub(
            rf"\b(?:(?:the|their|with|have|having|whose|of) )*(?:respective )?masses"
            rf"(?: (?:of(?: the [a-z]+)?|are|is|=))* (?P<m>{_ML})(?:,? respectively)?",
            apart,
        )

    def single(self) -> None:
        nouns = f"(?:{NOUN})"

        def after(match: re.Match[str]) -> str | None:
            before = self.marked.text[: match.start()]
            verb = match[0][match.end("n") - match.start() :]
            relative = match_start(r"[ ,(]*(?:who|which|that) ", verb) is not None
            if match_start(r"[ ,(]*(?:(?:which|that|and|who|it) )?(?:has|had)\b", verb) and (
                # "The crate nearer the worker has mass 6 kg": not the worker.
                search(
                    r"\b(?:nearer|nearest|next to|closest to|closer to|near|from|to|on|"
                    r"by|beside) $",
                    before,
                )
                and not (relative and match["n"] in PEOPLE)
                or match["n"] not in (*THINGS, *PEOPLE)
                # "The novel has a mass of 1.2 kg": the subject of its sentence.
                and not search(r"(?:^|[.;?!,:)] ?|\b(?:and|while|whereas|but|if|where) )$", before)
            ):
                return None
            # "A 5 kg block ... and a 5 kg block" are two blocks, "the 5 kg block" is not another.
            new = match_start(r"(?:an|a|another) ", match[0]) is not None
            mark = self.add(self._noun(match["n"]), match["m"], same=new)
            self._tag(mark, match[0])
            return mark

        total = r"(?:(?:total|combined|overall|joint) )?"

        joined: list[tuple[str, str]] = []

        def together(match: re.Match[str]) -> str:
            """``Sled plus brother = 25 kg``: things that move as one are one body."""
            mark = self.add(self._noun(match["n"]), match["m"])
            joined.extend((noun, mark) for noun in (match["n"], match["o"]))
            return mark

        self.sub(
            rf"\b(?:the )?(?:(?:total|combined|overall|joint) )?(?:mass of )?(?:{DET} )?{ADJ}{{0,2}}"
            rf"(?P<n>{nouns}) ?(?:plus|\+|and|with|together with|including|on|in) (?:{DET} "
            rf")?{ADJ}{{0,2}}(?P<o>{nouns}|"
            rf"(?!{STOP}\b)[a-z]+)(?: together)?,? ?(?:=|(?:together|combined|altogether|in "
            rf"total),?(?: of| with a mass of)?|(?:is|are|equals|weighs?|(?:have|has|with|of) an?) "
            rf"(?:together |altogether )?(?:(?:total|combined|overall|joint) )?(?:mass )?(?:of |= )?)"
            rf" ?(?P<m>{_M})(?: (?:together|altogether|in total|combined))?",
            together,
        )
        for noun, mark in dict.fromkeys(joined):
            self.sub(rf"\b(?:{DET} ){ADJ}{{0,2}}{noun}\b", mark)
        of_mass = (
            rf"[ ,(]*(?:(?:(?:which|that|and|who|it) )?(?:(?:is )?of|has|having|with|"
            rf"whose|had) |(?<=[(,] )|(?<=\())(?:an? )?{total}"
            rf"mass(?: (?:of|is|=|equal to|actually|only|just|about))* ?\(?(?P<m>{_M})\)?"
        )
        self.sub(
            rf"\b(?:{DET} )?{ADJ}{{0,3}}(?P<n>{nouns}(?: of (?!mass)[a-z]+)?|"
            rf"(?!{STOP}\b)[a-z-]+){of_mass}",
            after,
        )
        self.sub(
            rf"\b(?:the )?{total}mass of (?:the |an? |its |each "
            rf")?{ADJ}{{0,3}}(?P<n>(?!{STOP}\b)[a-z-]+) (?:is|was|=|equals) (?P<m>{_M})",
            after,
        )
        self.sub(
            rf"\bthat of (?:the |its |an? )?{ADJ}{{0,2}}(?P<n>{nouns}) (?:is|was|=) (?P<m>{_M})",
            after,
        )
        self.sub(rf"\b(?:the )?{ADJ}{{0,3}}(?P<n>{nouns})'s mass (?:is|was|=) (?P<m>{_M})", after)
        self.sub(
            rf"\b(?:{DET} )?{ADJ}{{0,3}}(?P<n>{nouns}(?: of (?!mass)[a-z]+)?),? (?:\(|weighing |weighs |of |"
            rf"that weighs |which weighs )(?P<m>{_M})\)?(?! {ADJ}{{0,2}}{nouns}\b)",
            after,
        )
        self.sub(
            rf"(?<![a-z'-])(?:{DET} )?{ADJ}{{0,3}}(?P<m>{_M}),? "
            rf"(?P<a>{ADJ}{{0,3}}?)(?P<n>{nouns})\b(?! mass)",
            after,
        )

        # "The top block has a mass of 1 kg, the middle block 2 kg and the bottom block 3 kg."
        self.sub(rf"\bthe {ADJ}{{1,2}}(?P<n>{nouns}),? (?P<m>{_M})(?=[,.;]| and\b| while\b)", after)

        def loose(match: re.Match[str]) -> str:
            """``The crate on the floor has a mass of 20 kg``: the subject of the sentence."""
            before = self.marked.text[: match.start()]
            sentence = before[max(before.rfind(mark) for mark in ".;?!") + 1 :]
            owners = [
                m
                for m in every(rf"\b(?:{DET} )({ADJ}{{0,2}})({nouns})\b", sentence)
                if m[2] not in PEOPLE or not search(rf"\b(?:{'|'.join(THINGS)})\b", sentence)
            ]
            if owners and match["v"]:
                mark = self.add(owners[0][2], match["m"])
                self._tag(mark, owners[0][1])
                return f", {mark}"
            extra = search(r"\b(?:extra|further|additional|another|more) $", before) is not None
            return f"{match['v'] or ''}{self.add('mass', match['m'], same=extra)}"

        self.sub(
            rf"(?P<v>\b(?:has|having|with|had) )?\b(?:an? |the |its )?{total}mass "
            rf"(?:(?:of|is|=|m) )*(?P<m>{_M})",
            loose,
        )
        self.sub(rf"\b(?:an? |the )(?P<m>{_M}) (?:mass|one)\b(?P<v>)", loose)
        # Any other word after a mass is what has it: "a 68 kg rider while it slows".
        self.sub(
            rf"\b(?:an? |the )?(?P<m>{_M}) (?P<n>(?!{STOP}\b|mass)[a-z-]+)(?= (?:is|on|"
            rf"in|at|with|that|which|while|"
            r"when|from|hangs|rests|sits|lies|by|along|across|up|down|to)\b|[.,?])",
            after,
        )
        # "m₁ = 4 kg rests on the table": the letter was the name of the block.
        self.sub(
            rf"(?P<v>)(?P<m>{_M})(?= (?:is|rests?|hangs?|lies|sits|on|which|that|and|"
            rf"hanging|slides?|starts?|moves?|"
            r"will|descends?)\b)",
            loose,
        )

        def lone(match: re.Match[str]) -> str | None:
            """``connected over a pulley to m₂ = 4 kg.``: nothing else says what has this mass."""
            quantity = self.quantity(match[1])
            if quantity.use or not quantity.note:
                return None
            return self.add("mass", match[1])

        self.sub(rf"({_M})", lone)

    def _noun(self, words: str) -> str:
        """``bucket of water`` is a bucket."""
        return words.split(" of ")[0].split(" ")[-1]

    def _ends(self) -> None:
        """``with the 5 kg mass at the bottom``."""
        for match in every(
            r"<B(\d)>,? (?:is |being )?(?:at |on )(?:the )?(bottom|top)\b(?! of)", self.marked.text
        ):
            self.things[int(match[1])].tags.add({"bottom": "lower", "top": "upper"}[match[2]])

    def _front(self) -> None:
        """``The heavier sledge is in front.``"""
        for match in every(
            r"<B(\d)>,? (?:is |being |goes |comes )(?:(in|at) (?:the )?(front|back|rear)|(first|last|"
            r"ahead|behind)"
            r"(?! (?:the|<)))\b",
            self.marked.text,
        ):
            ahead = (match[3] or match[4]) in ("front", "first", "ahead")
            owner = int(match[1]) if ahead else 1 - int(match[1])
            self.things[owner].tags.add("front")

    def _tag(self, mark: str, words: str) -> None:
        if mark == "<B?>":
            return
        for tag in (
            "hanging",
            "suspended",
            "upper",
            "lower",
            "top",
            "bottom",
            "first",
            "second",
            "third",
            "dangling",
            "front",
            "rear",
            "leading",
        ):
            if search(rf"\b{tag}\b", words):
                self.things[int(mark[2])].tags.add(tag)

    def one_and_other(self) -> None:
        """``one of mass 3 kg and the other of mass 5 kg``."""
        nouns = listed(rf"\b{NOUNS}\b", self.marked.text)
        noun = ONE[nouns[0]] if nouns else (self.things[0].noun if self.things else "block")

        def made(match: re.Match[str]) -> str | None:
            if self.quantity(match["m"]).use:
                return None
            mark = self.add(noun, match["m"])
            self._tag(mark, match[0])
            return mark

        self.sub(
            r"\b(?:the )?(?:one|first|second|third|other|front|rear|back|last|upper|lower|top|bottom)"
            r"(?: of (?:them|these|which|the two))?(?: one)?(?: with (?:the |an? |her |"
            r"his )?[a-z]+)?,?(?: (?:which |that "
            r")?(?:of|has|with|having|is))*"
            rf"(?: (?:an? )?mass)?(?: (?:of|is|=))* (?P<m>{_M})(?: mass)?",
            made,
        )
        self.sub(rf"\b(?:(?:an?|the|another) )(?P<m>{_M})(?! [a-z]*(?:er|est)\b)(?: one\b)?", made)

    def compared(self) -> None:
        """``a trailer with half the mass of the car``: a mass given by another one."""
        for match in list(
            every(rf"<B(\d)>, (?:which|that) (?:is|weighs) (?P<m>{_M})", self.marked.text)
        ):
            if self.things[int(match[1])].mass is None:
                self.things[int(match[1])].mass = self.quantity(match["m"])
        factors = {
            "half": 0.5, "one third": 1 / 3, "a third": 1 / 3, "a quarter": 0.25, "one quarter": 0.25,
            "twice": 2.0, "double": 2.0, "three times": 3.0, "four times": 4.0, "five times": 5.0,
        }  # fmt: skip
        size = rf"(?P<f>{'|'.join(factors)})"
        than = rf"{size} (?:(?:as )?(?:heavy|massive) as|(?:of )?the mass of|that of|the weight of|of that of)"

        def made(noun: str, other: Thing, factor: float) -> str:
            mass = other.mass
            assert mass is not None
            if mass.value is None:
                shown = (
                    f"{exact(factor)}{mass.letter}"
                    if factor > 1
                    else f"{mass.letter}/{1 / factor:g}"
                )
                self.found.append(Quantity("M", None, mass.start, mass.end, letter=shown))
            else:
                value = float(f"{mass.value * factor:.10g}")
                self.found.append(Quantity("M", value, mass.start, mass.end))
            return self.add(noun, f"<M{len(self.found) - 1}>", same=True)

        for match in every(
            rf"(?:mass of )?<B(\d)> (?:has|is|having|with) {size} (?:(?:as )?(?:heavy|massive) as|"
            rf"(?:of )?the mass "
            r"of|that of|the weight of) <B(\d)>",
            self.marked.text,
        ):
            one, two = (self.things[int(match[n])] for n in (1, 3))
            if one.mass is None and two.mass is not None and two.mass.value is not None:
                value = float(f"{two.mass.value * factors[match['f']]:.10g}")
                one.mass = Quantity(
                    "M", value, two.mass.start, two.mass.end, use=f"mass of {one.called}"
                )
                self.found.append(one.mass)

        def named(match: re.Match[str]) -> str | None:
            owners = [t for t in self.things if t.noun == match["o"] and t.mass is not None]
            if len(owners) != 1:
                raise Unread(f"Give the mass of the {match['n']} as a number.")
            mark = made(match["n"], owners[0], factors[match["f"]])
            return f"{mark}{match['r']}"

        nouns = f"(?:{NOUN})"
        self.sub(
            rf"\b(?:{DET} ){ADJ}{{0,2}}(?P<n>{nouns}),? (?:(?:that|which|and|it) )?(?:has|is|with|of|"
            rf"having|weighs) "
            rf"{than} (?:the |its |an? )?{ADJ}{{0,2}}(?P<o>{nouns})(?P<r>)\b",
            named,
        )

        def whose(match: re.Match[str]) -> str | None:
            """``by a car whose mass is twice as large``: compared with the only one that is weighed."""
            owners = [t for t in self.things if t.mass is not None]
            if len(owners) != 1 or len(self.things) != 1 or match["n"] == owners[0].noun:
                return None
            return made(match["n"], owners[0], factors[match["f"]])

        self.sub(
            rf"\b(?:{DET} ){ADJ}{{0,2}}(?P<n>{nouns}),? (?:whose (?:mass|weight) is|(?:which|that) is) {size} "
            rf"(?:as (?:large|great|big|much|heavy|massive)|that large)\b(?! as)",
            whose,
        )
        pair = search(
            rf"\bone (?:of them |block |mass |box )?(?:is |has |having |with |being )?{than} the other\b",
            self.marked.text,
        )
        if pair is None or len(self.things) != 1 or self.things[0].mass is None:
            return
        text = self.marked.original.lower()
        light = search(r"\b(?:lighter|smaller|less massive)\b", text)
        heavy = search(r"\b(?:heavier|larger|bigger|more massive)\b", text)
        if bool(light) == bool(heavy):
            raise Unread("Say which of the two masses is given: the lighter or the heavier one.")
        factor = factors[pair["f"]]
        factor = max(factor, 1 / factor) if light else min(factor, 1 / factor)
        made(self.things[0].noun, self.things[0], factor)
        self.marked.put(*pair.span(), "")

    def _unknown_load(self) -> None:
        """``A 6 kg load and an unknown load hang from a rope``: the second body has no mass yet."""
        text = self.marked.text
        if (
            len(self.things) != 1
            or not search(r"\bpulley\b", text)
            or not search(r"\bmass\b", text)
        ):
            return
        noun = self.things[0].noun
        named = search(rf"\b(?:an?|the|another) (?:unknown|second unknown) ({NOUN})\b", text)
        if named:
            mark = self.add(named[1])
            self.sub(rf"\b(?:an?|the|another) (?:second )?unknown {named[1]}\b", mark)
            return
        two = search(rf"\btwo (?:unequal |different )?(?:{NOUNS})\b", text)
        other = search(
            rf"\b(?:the |and the )?other (?:one |{NOUN} )?(?=(?:is|has|which|rises|falls|goes|moves|descends)\b)",
            text,
        )
        if two and other and not search(rf"^[^.;,]*{_M}", text[other.end() :]):
            mark = self.add(noun)
            self.sub(
                r"\bfind the (?:lighter|heavier|unknown|other|second) mass\b",
                f"find the mass of {mark}",
            )
            self.sub(
                rf"\b(?:the )?other (?:one |{NOUN} )?(?=(?:is|has|which|rises|falls|goes|moves|descends)\b)",
                f"{mark} ",
            )

    def without_mass(self) -> None:
        """Bodies whose mass is asked for, or never needed."""
        text = self.marked.text
        self._unknown_load()
        towed = search(
            rf"\b{DET} {ADJ}{{0,2}}({NOUN})\b[^.<]{{0,60}}?\b(?:pull|tow|haul|drag|draw)\w* (?:along )?{DET} "
            rf"{ADJ}{{0,2}}({NOUN})\b",
            text,
        )
        if towed and len(self.things) < 2 and towed[1] != towed[2] and towed[1] not in PEOPLE:
            # "The resistance is 500 N on the tractor and 3 kN on the plough": two bodies, weighed or not.
            both = [
                noun
                for noun in towed.groups()
                if search(
                    rf"\bon {DET} {noun}\b|\b{DET} {noun} (?:has|experiences|meets|feels|one of)\b",
                    text,
                )
            ]
            if len(both) == 2 and search(r"<F\d+>[^.]*<F\d+>", text) and search(r"\bresist", text):
                for noun in both:
                    if noun not in {thing.noun for thing in self.things}:
                        self.add(noun)
                return
        hung = search(
            r"\b(?:what|the(?: [a-z]+)?(?: greatest| largest| maximum| smallest| least| "
            r"minimum)?) mass (?:that |which |"
            r"<B\d> )?(?:must|should|can|could|needs to|has to|may|would) (?:have to "
            r")?be (?:hung|attached|suspended|placed on the (?:hook|end))",
            text,
        )
        if hung:
            self.things[int(self.add("mass")[2])].tags.add("hanging")
            return
        other = search(rf"\b(?:a|the|another|second) (?:hanging|suspended) ({NOUN})\b", text)
        if other and len(self.things) == 1 and not self.things[0].tags & {"hanging", "suspended"}:
            mark = self.add(other[1])
            self.things[int(mark[2])].tags.add("hanging")
            self.sub(rf"\b(?:a|the|another|second) (?:hanging|suspended) {other[1]}\b", mark)
            return
        asked = search(
            rf"\bmass (?:of|must|should|can|does|that) (?:the |an? |its |this "
            rf")?({ADJ}{{0,2}})({NOUN})\b",
            text,
        )
        if self.things and asked and asked[2] not in {thing.noun for thing in self.things}:
            mark = self.add(asked[2])
            self._tag(mark, text)
            self.things[int(mark[2])].tags.discard("top")
            if search(rf"\b(?:hanging|suspended|dangling) {ADJ}{{0,2}}{asked[2]}", text):
                self.things[int(mark[2])].tags.add("hanging")
            else:
                self.things[int(mark[2])].tags -= {"hanging", "suspended", "dangling"}
            return
        if self.things:
            return
        if asked and search(rf"\bmass of (?:an? |the |its )?{ADJ}{{0,2}}{NOUN}\b", text):
            # "Find the mass of a block that needs ...": the block, not a thing called mass.
            self.sub(
                rf"\bmass of (?:the |an? |its |this ){ADJ}{{0,2}}{asked[2]}\b",
                f"mass of {self.add(asked[2])}",
            )
            return
        found = [
            m
            for m in every(rf"\b(?:{DET} )({ADJ}{{0,3}})({NOUN})\b", text)
            if m[2] not in PEOPLE and not (m[2] == "light" and "traffic" in m[1])
        ]
        if not found:
            found = list(every(rf"\b(?:{DET} )({ADJ}{{0,3}})({NOUN})\b", text))
        carriers = {
            "lorry",
            "truck",
            "cart",
            "van",
            "bus",
            "train",
            "car",
            "trolley",
            "vehicle",
            "table-top",
            "lift",
            "elevator",
            "hoist",
        }
        in_lift = search(r"\b(?:lift|elevator)\b", text) is not None
        people = [
            m for m in every(rf"\b(?:{DET} )({ADJ}{{0,3}})({NOUN})\b", text) if m[2] in PEOPLE
        ]
        free = [m for m in found if m[2] not in carriers] or (people if in_lift else []) or found
        if free:
            mark = self.add(free[0][2])
            self._tag(mark, free[0][1])

    # ----- Mentions ---------------------------------------------------------------------------

    def mentions(self) -> None:
        """``the crate``, ``the 3 kg block``, ``the hanging mass``, ``it`` and ``the blocks``."""
        things = self.things
        self.sub(r"(<B\d>),? it\b", r"\1")
        count = len(things)
        if count == 2:
            self._ends()
        group = f"{NOUNS}|system|pair"
        self.sub(r"\btension in it\b", "tension in the string")
        if count > 1:
            self.sub(
                rf"\b(?:the |both |all |these |all the |both the |either )?(?:two |three |"
                rf"four )?{ADJ}{{0,1}}(?:{group})\b(?! of mass)",
                self._several_mention,
            )
            parts = (
                rf"(?:{STRING}|{ROD_WORDS}|case|cases|surfaces?|sides?|ends?|parts?|"
                rf"faces?|directions?|contacts?|stages?|phases?|sections?|moments?|times?|journeys?|questions?)"
            )
            self.sub(
                rf"\b(?:each(?! other)|both|either)(?! (?:of )?(?:the |these )?{parts}\b)(?: (?:of|one of))?"
                rf"(?: (?:the|them|these))?(?: {NOUN})?\b",
                "<B*>",
            )
            self.sub(r"\b(?:they|them)\b|\bthe two(?= (?:are|is|will|move|have))", "<B*>")
        for n, thing in enumerate(things):
            if thing.label and thing.label[0] == "m":
                self.sub(rf"(?<![\w<]){thing.label}(?![\w₀-₉>])", f"<B{n}>")
        for n, thing in enumerate(things):
            mass = thing.mass
            if mass is None or not mass.letter:
                continue
            if len(things) > 1:
                self._called_by_letter(n, mass.letter)
            # A block may be called by the letter of its mass: "m₁ hangs over the edge".
            self.sub(
                rf"\b(value of|determine|calculate|"
                rf"is) {re.escape(mass.letter)}(?![\w₀-₉>])(?! (?:and|kg))",
                rf"\1 <B{n}>",
            )
            self.sub(
                rf"\b(must|should|find|for) {re.escape(mass.letter)}(?![\w₀-₉>])(?! and g)",
                rf"\1 <B{n}>",
            )
            self.sub(
                rf"(?<![\w<]){re.escape(mass.letter)}(?![\w₀-₉>]| (?:kg|and [a-z]\b))"
                r"(?= (?:is|hangs?|rests?|lies|sits|slides?|moves?|on|and|will|starts?|"
                r"accelerates?|descends?|falls))",
                f"<B{n}>",
            )
        nouns = [thing.noun for thing in things]
        self.sub(r"\btension in (?:it|this)\b", "tension in the string")
        if count == 1:
            own = things[0].noun
            words = PEOPLE if own in PEOPLE else (own, *THINGS)
            # A lorry that carries the box is not the box.
            others = {
                "lorry",
                "truck",
                "cart",
                "van",
                "bus",
                "train",
                "platform",
                "engine",
                "chair",
                "table-top",
                "machine",
                "tractor",
                "horse",
                "dog",
                "helicopter",
                "trolley",
                "boat",
                "light",
                "lift",
                "elevator",
                "hoist",
                "cage",
            }
            # Neither is anything that is introduced on its own: "a coin rests on a book".
            others |= set(listed(rf"\ban? (?:{ADJ}{{0,2}})({NOUN})\b", self.marked.text))
            if things[0].mass is None and not search(r"<B0>", self.marked.text[:80]):
                first = search(rf"\ban? {ADJ}{{0,3}}{re.escape(own)}\b", self.marked.text)
                if first:
                    self.marked.put(*first.span(), "<B0>")
            others_too = "|".join(
                sorted(
                    {re.escape(w) for w in words if w not in others - {own}}, key=len, reverse=True
                )
            )
            self.sub(
                rf"\b(?:the|this|that) (?!weight (?:of|that)\b)(?!(?:{ADJ})?(?:greatest|largest|maximum|minimum|"
                rf"smallest|least|unknown|total) mass){ADJ}{{0,3}}(?:{others_too})\b(?!-)"
                r"(?!(?<= mass) (?:of|that|which|the|can|needed|required|must|should|does|<B))",
                "<B0>",
            )
            if own not in PEOPLE:
                # "She pulls on the rope": whoever pulls the sled is not the sled.
                self.sub(r"\b(?:he|she)\b", "someone")
                self.sub(r"\bhim\b", "someone")
            # "A lorry accelerates. The crate on it ...": on the lorry, not on itself.
            self.sub(
                r"(<B0>,? (?:(?:is|lies|stands|rests|sits|placed|lying|standing|resting|sitting|"
                r"that|which) )*(?:on|in)) it\b",
                r"\1 <B?>",
            )
            self.sub(r"\b(?:it|he|she|him|himself|herself|itself)\b", "<B0>")
            return
        for noun in dict.fromkeys(nouns):
            owners = [n for n, thing in enumerate(things) if thing.noun == noun]
            if len(owners) == 1:
                self.sub(
                    rf"\b(?:the|this|that|its|an?|another) {ADJ}{{0,3}}{re.escape(noun)}\b(?!-)"
                    + (r"(?! of (?:<B|the |an? |one|each|[A-Z]\b))" if noun == "mass" else ""),
                    self._unless_tagged(owners[0]),
                )
                self.sub(rf"(?<=\bbetween ){re.escape(noun)}(?= and\b)", f"<B{owners[0]}>")
                self.sub(
                    rf"(?:(?<=> and )|(?<=>, )|(?<=> or )){re.escape(noun)}\b(?!-)",
                    f"<B{owners[0]}>",
                )
                self.sub(rf"(?<!unknown )\b{re.escape(noun)}(?= (?:and|or) <B)", f"<B{owners[0]}>")
        self.sub(rf"\bthe ({ADJ}{{1,2}})({NOUN}|one|end)\b", self._by_tag)
        for word, n in {"first": 0, "second": 1, "third": 2}.items():
            if n < len(things):
                self.sub(
                    rf"\bthe {word}\b(?= (?:and|or|one|on|is|has|to|hangs|rests)\b|[.,?])",
                    f"<B{n}>",
                )
        self._others()
        self._pronouns()
        if count == 2:
            self._front()

    def _called_by_letter(self, n: int, letter: str) -> None:
        """``F pushes on m₁`` speaks of a block; ``in terms of m₁`` speaks of a number."""
        text = self.marked.text
        spans = [match.span() for match in every(TERMS, text)]
        name = rf"(?<![\w<.]){re.escape(letter)}(?![\w₀-₉>/]| ?[=+(−-])"
        acts = (
            r"(?:exerts?|pushes|pulls|has|have|moves|slides|falls|rises|hits|reaches|lands|hangs)"
        )
        plain = rf"\b(?:on|pushes|pulls|against|to|by|from|for|between|above|below) {name}|{name}(?= {acts}\b)"
        subscripted = letter[-1] in "₀₁₂₃₄₅₆₇₈₉"
        for match in reversed(list(every(name if subscripted else plain, text))):
            start = match.end() - len(letter)
            if any(one <= start < two for one, two in spans):
                continue
            if search(
                r"\b(?:in terms of|function of|mass|masses|values? of)(?: [^.]{0,30})?$",
                text[:start],
            ):
                continue
            self.marked.put(start, match.end(), f"<B{n}>")

    def _several_mention(self, match: re.Match[str]) -> str | None:
        if search(r"\bpair of\b|\btwo$", match[0]) and not match[0].startswith("the two"):
            return None
        return "<B*>"

    def _unless_tagged(self, owner: int) -> Callable[[re.Match[str]], str | None]:
        def choose(match: re.Match[str]) -> str | None:
            if search(r"\b(?:other|second|another|lighter|heavier|smaller|larger)\b", match[0]):
                return None
            return f"<B{owner}>"

        return choose

    def _by_tag(self, match: re.Match[str]) -> str | None:
        words = match[1]
        things = self.things
        for tag in (
            "hanging",
            "suspended",
            "dangling",
            "upper",
            "lower",
            "top",
            "bottom",
            "front",
            "rear",
            "leading",
        ):
            if search(rf"\b{tag}\b", words):
                owners = [n for n, thing in enumerate(things) if tag in thing.tags]
                if not owners and tag in ("hanging", "suspended", "dangling"):
                    told = r"<B(\d)>,? (?:(?:which|that) )?(?:is |then )?(?:hangs|hanging|hung|suspended)\b"
                    owners = [int(n) for n in dict.fromkeys(listed(told, self.marked.text))]
                return f"<B{owners[0]}>" if len(owners) == 1 else f"<{tag}>"
        order = {"first": 0, "second": 1, "third": 2}
        for word, n in order.items():
            if search(rf"\b{word}\b", words) and n < len(things):
                return f"<B{n}>"
        masses = [
            float(t.mass.value) if t.mass and t.mass.value is not None else None for t in things
        ]
        if not masses or any(mass is None for mass in masses) or len(set(masses)) < len(masses):
            return None
        sizes = [mass for mass in masses if mass is not None]
        if search(r"\b(?:heavier|larger|bigger|heaviest|greater|more massive)\b", words):
            return f"<B{sizes.index(max(sizes))}>"
        if search(r"\b(?:lighter|smaller|lightest|smallest|less massive)\b", words):
            return f"<B{sizes.index(min(sizes))}>"
        return None

    def _one_or_other(self) -> None:
        """``One is on a table, the other one hangs``, ``the first lies on ..., the second hangs``."""
        if len(self.things) != 2:
            return
        verb = (
            r"(?= (?:is|lies|rests|hangs|stands|sits|slides|can|has|on|in|of (?:them|which|the [a-z]+|<B\*>) "
            r"(?:is|lies|rests|hangs|stands|sits|slides|can|has))\b)"
        )
        for n, word in enumerate(("first", "second")):
            self.sub(rf"\bthe {word}(?: one)?{verb}", f"<B{n}>")
        one, two = (thing.mass for thing in self.things)
        if one is None or two is None or one.value is None or one.value != two.value:
            return  # "One of them" could be either.
        first = search(
            rf"(?<!the other )(?<!each )(?<!no )(?<!another )(?<!this )(?<!that )\bone{verb}",
            self.marked.text,
        )
        rest = self.marked.text[first.end() :] if first else ""
        if first and search(r"\bthe other(?: one)?\b", rest):
            tail = match_start(r" of (?:them|which|the [a-z]+|<B\*>)", rest)
            self.marked.put(first.start(), first.end() + (tail.end() if tail else 0), "<B0>")

    def _others(self) -> None:
        """``the other`` is the one of two that was not just mentioned."""
        self._one_or_other()
        if len(self.things) != 2:
            return
        while match := search(
            rf"(?<!each )(?<!one an)\b(?:the )?other(?: (?:{NOUN}|one))?\b(?! (?:end|side|hand|resist|force|"
            rf"string|rope|cable|wire))",
            self.marked.text,
        ):
            before = listed(r"<B(\d)>", self.marked.text[: match.start()])
            if not before:
                return
            self.marked.put(match.start(), match.end(), f"<B{1 - int(before[-1])}>")

    def springs(self) -> None:
        """``It stretches 3 cm``, ``hung on it``: here "it" is the spring."""
        if not search(r"\bspring\b(?![- ](?:balance|scale|gauge|meter))", self.marked.text, re.I):
            return
        change = r"(?:stretch|extend|compress|squash|shorten|lengthen|elongat)"
        self.sub(rf"\b({change}\w*) it\b", r"\1 the spring")
        self.sub(rf"\bit(?= (?:will |would |then |now |is )*{change}(?:e?s|ed)?\b)", "the spring")
        self.sub(rf"\b(will|would|does|did) it(?= (?:then |now )?{change})", r"\1 the spring")
        self.sub(
            r"\bhow long (is|will|would) it\b(?! (?:take|before|until|last))",
            r"how long \1 the spring",
        )
        self.sub(
            r"\b((?:hung|hangs?|hanging|placed|put|attached|added|fixed|tied|suspended) (?:on|from|to|onto|"
            r"on to)(?: the (?:lower |bottom |free )?end of| top of)?|on top of) it\b",
            r"\1 the spring",
        )
        self.sub(
            r"\bits (?=(?:natural |new |total |unstretched )?(?:length|extension|stiffness|spring constant|"
            r"force constant))",
            "the spring's ",
        )

    def _pronouns(self) -> None:
        """``It`` is what the sentence before was about."""
        while match := search(r"\b(?:it|itself)\b", self.marked.text):
            before = self.marked.text[: match.start()]
            start = max(before.rfind(mark) for mark in ".;?!") + 1
            here = search(r"<B\d>", before[start:])
            if here is not None and start > 1 and search(r"\bon(?: top of)? $", before):
                # "A second book is placed on top of it": not on top of itself.
                last = listed(r"<B\d>", before[:start])
                if last and last[-1] != here[0]:
                    here = search(last[-1], before[:start])
                if not last and here is not None and before[start:].strip() != here[0]:
                    here = None  # "A lorry accelerates. The crate on it ...": on the lorry.
            elif here is None and start > 1:
                earlier = max(before[: start - 1].rfind(mark) for mark in ".;?!") + 1
                here = search(r"<B\d>", before[earlier:start])
            self.marked.put(match.start(), match.end(), here[0] if here else "<B?>")


def _keep_way(marked: Marked) -> None:
    """``A descending lift of mass 900 kg`` tells how it moves, not only what it is."""
    seen: set[str] = set()
    for match in list(every(r"<B\d>", marked.text)):
        if match[0] in seen:
            continue
        seen.add(match[0])
        start, end = marked.span(match.start(), match.end())
        way = match_start(
            rf"(?:an? |the )?(?:[a-z]+ )?(descending|ascending|rising|falling|sinking|climbing) {NOUN}\b",
            marked.original[start:end].lower(),
        )
        if way:
            place = marked.text.find(match[0])
            marked.put(place, place + len(match[0]), f"{match[0]} {way[1]}")


def mark_words(text: str) -> Words:
    """Mark every quantity and body of a question. Raises Unread for units it cannot use."""
    marked = Marked(text)
    labels = mark_lists(marked)
    tidy(marked)
    maker = Maker(marked)
    maker.run()
    weights_to_masses(maker)
    forces_as_weights(maker)
    scales_to_forces(maker)
    masses_as_names(maker)
    bodies = Bodies(marked, maker.found, maker.names)
    bodies.run()
    _keep_way(marked)
    marked.sub(r" {2,}", " ")
    marked.sub(r" (?=[,.;?!])", "")
    return Words(
        marked,
        maker.found,
        bodies.things,
        maker.g,
        maker.notes,
        maker.symbols,
        labels,
        maker.crowds,
        maker.vectors,
    )
