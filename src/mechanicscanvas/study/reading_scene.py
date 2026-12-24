"""One part of a question: what is said about motion, angles, friction and forces.

``Scene`` only answers small questions about the marked text. The modules that build on it know
the situations: ``reading_special.py`` lifts and stacks, ``reading_springs.py`` springs,
``reading_points.py`` ropes and forces that meet at a point, ``reading_rows.py``
blocks joined to each other, and ``reading_single.py`` one block on its own.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from mechanicscanvas.formatting import exact

from .reading_requests import CUE, SLOPE, SURFACE, Ask, QuestionError, asks_in
from .words import (
    ROD_WORDS,
    STRING,
    Quantity,
    Words,
    cut,
    every,
    listed,
    match_start,
    own_words,
    search,
    sentences,
    swap,
)

MOTION_EXAMPLE = "5 kg on floor, μ = ? — rope over pulley — 3 kg hanging, a = 2 m/s² down"
PULLEY_EXAMPLE = "4 kg on floor, μ = 0.2 — rope over pulley — 3 kg hanging"
ENGINES = (
    "car",
    "truck",
    "lorry",
    "van",
    "locomotive",
    "engine",
    "tractor",
    "train",
    "vehicle",
    "boat",
    "motorbike",
    "motorcycle",
    "hatchback",
    "saloon",
    "minibus",
    "bus",
    "jeep",
    "taxi",
    "pickup",
    "suv",
    "minivan",
    "ambulance",
    "limousine",
    "go-kart",
    "kart",
    "tugboat",
    "railcar",
    "tram",
    "snowmobile",
)


_FILLING = {
    "the", "of", "in", "on", "force", "forces", "magnitude", "size", "value", "is", "what", "its", "a", "an",
    "and", "how", "large", "at", "by", "to", "does", "do", "then", "also", "find", "both", "two", "each",
}  # fmt: skip


def _content(words: str) -> set[str]:
    """The words of a request that say what is meant."""
    return {
        word for word in listed(r"[a-z]{2,}", swap(r"<[^>]*>", "", words)) if word not in _FILLING
    }


def _shown(words: str) -> str:
    return swap(r"\s+", " ", swap(r"<[^>]*>", "…", words)).strip()


def journey_values(journey: str) -> dict[str, str]:
    return {m[1]: m[2] for m in every(r"([uvst]) = ([\d.]+)", journey)}


def journey_acceleration(values: dict[str, str]) -> float:
    """From any three of u, v, s and t."""
    u, v, s, t = (float(values[key]) if key in values else None for key in "uvst")
    if u is not None and v is not None and t:
        return (v - u) / t
    if u is not None and v is not None and s:
        return (v * v - u * u) / (2 * s)
    if u is not None and s is not None and t:
        return 2 * (s - u * t) / t**2
    if v is not None and s is not None and t:
        return 2 * (v * t - s) / t**2
    raise QuestionError("Give three of the start speed, end speed, distance and time.")


# ----- One part of the question --------------------------------------------------------------

MOVES = (
    r"(?:mov\w*|slid\w*|slips?|slipping|push\w*|pull\w*|drag\w*|project\w*|accelerat\w*|"
    r"decelerat\w*|travel\w*|"
    r"goes|going|driv\w*|climb\w*|lower\w*|haul\w*|tow\w*|ascend\w*|descend\w*|ski\w*|rid\w*|"
    r"launch\w*|sen[dt]|roll\w*|"
    r"mount\w*|winch\w*|run\w*|cycl\w*|crawl\w*|ris\w+|fall\w*|start\w*|creep\w*|"
    r"coast\w*|giv\w+|shov\w+|kick\w*|"
    r"freewheel\w*|cruis\w*|up and|steady speed|constant speed|constant velocity|speed|velocity|motion|<V\d+>|"
    r"<C\d+>|<F\d+>)"
)
STEADY = (
    r"(?:constant|steady|uniform|terminal) (?:speed|velocity|rate|pace|motion|<V\d+>|descent|ascent|climb|"
    r"rise|movement|phase)|(?:moving|descending|ascending|rising|sliding|driving|travelling) steadily|without "
    r"accelerat|zero acceleration|"
    r"(?:not|n't) accelerat\w+|without (?:changing|any change (?:in|of)) (?:its |the )?(?:speed|"
    r"velocity)|unaccelerated|uniform motion|speed (?:is |stays |remains "
    r")(?:constant|steady)|"
    r"(?:velocity|speed) (?:is |stays |remains )constant|no acceleration|"
    r"(?:speed|velocity) (?:does not|never) change|(?:speed|velocity) (?:stays|remains) (?:the same|unchanged)|"
    r"(?:same|unchang(?:ed|ing)) (?:speed|velocity)|neither speed\w* up nor slow"
)
_START = r"(?:slip|slid|mov|start|begin|break|budg)(?:e|es|ing|ping|s)?"
SLIP = (
    rf"(?:at|on) the (?:point|verge|brink|edge) of (?:{_START}|equilibrium|motion|losing)|"
    rf"about to {_START}|"
    r"limiting equilibrium|limiting friction|impending motion|"
    rf"\bjust (?:about to |on the point of )?(?:begin\w*|makes?|causes?|start\w*|slip\w*|slid\w*|mov\w*|"
    rf"prevent\w*|stop\w*|hold\w*|"
    r"sufficient|enough|large enough|strong enough|great enough|keep\w*|able|about|holds|on the)|"
    r"\b(?:begins?|starts?|starting|beginning) (?:to )?(?:slip|slid|mov)\w*|"
    r"\b(?:only|barely) just|\bbarely\b|\bset (?:it|<B\d>) (?:in motion|moving)|"
    r"\b(?:get|gets|start|starts|set) (?:<B[\d*]>|it|the [a-z]+) (?:to )?(?:mov|slid|start)\w*|"
    r"\bbefore (?:<B[\d*]>|it|slipping|sliding|the [a-z]+) ?(?:begins?|starts?|slips|"
    r"slides|moves|will|occurs)?|\b(?:overcome|begin moving|start moving|initiate)"
)
AT_REST = (
    r"(?<!from )(?<!to )(?<!instantaneous )\bat rest\b|\bin (?:static )?equilibrium|"
    r"\bstationary\b|\bmotionless|"
    r"\bparked\b|\b(?:does|do|will|is|are) not (?:to )?(?:move|slip|slide|fall|accelerate)|"
    r"\b(?:remains?|stays?|stay|remain|rests?) (?:still|at rest|in place|where|on)|"
    r"\b(?:prevented|stopped|kept) from (?:slid|slip|mov|fall)\w*|"
    r"\b(?:prevent|stop|keep)\w* (?:<B[\d*]>|it|them) (?:from )?(?:slid|slip|mov|"
    r"fall)\w*|without (?:<B[\d*]> )?"
    r"(?:slip|slid|mov|fall)\w*|\bheld\b|\bhold(?:s|ing)?\b|\bsupport(?:s|ed)?\b|\bkept\b|"
    r"\bnot to (?:slip|slide|move)|"
    r"\b(?:attached|tied|connected|fastened|fixed) to (?:an? |the )(?:wall|post|peg|hook|tree)"
)


#: The moment when a force ends.
REMOVED = (
    r"\b(?:force|push|pull|thrust|power|engines?|tension|<F\d+>)(?: [a-z<>\d]+){0,3} (?:is|are) "
    r"(?:now |then |suddenly )?"
    r"(?:removed|withdrawn|taken away|switched off|turned off|cut|shut off|released)|"
    r"(?:<F\d+>|\bforce)[^.;]{0,60}\b(?:and|but|then|which|it)(?: is| was)? (?:then |now |suddenly )?(?:is )?"
    r"(?:removed|withdrawn|taken away|switched off|turned off)\b|"
    r"<F\d+>[^.;]{0,60}\band (?:then )?(?:stops|ceases|ends)\b|"
    r"\b(?:force|push|pull|<F\d+>)[^.<]{0,20} (?:no longer acts|stops acting|ceases)|"
    rf"\b(?:{STRING})(?: [a-z]+){{0,2}} (?:breaks|snaps|parts|is cut|goes slack|comes loose|becomes slack)\b|"
    rf"\blets? go of (?:the |its |her |his )?(?:{STRING}|handle)|"
    r"\b(?:stops?|ceases?|stopped) (?:pushing|pulling|pedalling|towing)|"
    r"\b(?:hand-?|parking )?brakes? (?:suddenly |then )?(?:fails?|(?:is|are) (?:released|let off))\b|"
    r"<B\d> (?:comes loose|breaks (?:loose|free|away)|detaches|(?:is|becomes|gets) (?:suddenly )?"
    r"(?:detached|uncoupled|disconnected|unhitched|released from (?=<B)))\b|"
    r"\b(?:coupling|tow-?bar|tow bar|rod|hitch) (?:suddenly )?(?:breaks|snaps|fails)\b|"
    rf"\breleases the (?:{STRING}|handle)\b|\bcuts? (?:off )?the (?:{STRING}|engine|power)\b"
)


@dataclass(slots=True)
class Row:
    """One block while it is being put together."""

    index: int
    place: str = ""
    angle: str = ""
    smooth: bool = False
    rough: bool = False
    said: list[str] = field(default_factory=list)
    static: str = ""
    kinetic: str = ""
    both: str = ""


@dataclass(slots=True)
class Motion:
    """What the text says about speed, distance and time. Values are marks or "0"."""

    start: str = ""
    end: str = ""
    distance: str = ""
    time: str = ""
    acceleration: str = ""
    slowing: bool = False
    steady: bool = False
    ground: str = ""


class Scene:
    """Reads one part of a question from its marked text."""

    def __init__(self, words: Words, text: str, ask_from: int = 0) -> None:
        self.words = words
        self.text = swap(r"\s+", " ", text).strip()
        self.things = words.things
        self.used: dict[int, str] = {}
        self.notes: list[str] = []
        self.sentences = [self.text[a:b].strip() for a, b in sentences(self.text)]
        self.asks: list[Ask] = []
        self.yes_no = False
        #: The words of this part alone; what they say about the motion comes first.
        self.own = ""
        #: Requests that were not understood.
        self.missed: list[str] = []
        #: Whether this part is about the time after a force has ended.
        self.removed = False
        #: What is asked about the time after a force has ended, when more is asked besides.
        self.late: list[Ask] = []
        #: The marks that ``motion`` may look at. None: all of them.
        self.only: set[str] | None = None
        #: Whether a value of the common text was changed for this part.
        self.changed = False
        #: The bodies whose resultant force is wanted.
        self.net_on: list[int] = []
        #: What was asked for and cannot be worked out, and the answers that can.
        self.dropped: list[str] = []
        self.answers: dict[str, float | None] = {}
        #: Problems found besides the main one, with their labels.
        self.also: list[tuple[str, str]] = []
        self._find_asks(ask_from)
        if any(search(r"\bby how much\b", s) for s in self.sentences) and self.asked("T", "N", "F"):
            self.note("What is shown is the new value: take away the old one to get the change.")

    # ----- Small helpers -------------------------------------------------------------------

    def _find_asks(self, ask_from: int) -> None:
        place = 0
        for start, end in sentences(self.text):
            place = start
            if place < ask_from:
                continue
            sentence = self.text[start:end].strip()
            cue = CUE.search(swap(r"^\([a-z]+\) ", "", sentence))
            if cue is None:
                continue
            clean = swap(r"^\([a-z]+\) ", "", sentence)
            asked = asks_in(clean[cue.start() :])
            for n, one in enumerate(asked):
                for two in asked[:n]:
                    if (one.key, one.marks, one.side) == (two.key, two.marks, two.side) and not (
                        _content(one.words) & _content(two.words)
                    ):
                        self.note(
                            f"“{_shown(two.words)}” and “{_shown(one.words)}” were read as one request."
                        )
            self.asks += [
                ask
                for ask in asked
                if (ask.key, ask.marks, ask.side)
                not in {(o.key, o.marks, o.side) for o in self.asks}
            ]
            if (
                not asked
                and search(
                    r"^\W*(?:does|will|is|do|can|would|are|which way|what happens|in "
                    r"which direction|(?:show|prove|explain|describe|"
                    r"decide|determine|find|state)\b[^.]*\b(?:whether|if|that|what "
                    r"happens|why|the motion))\b",
                    clean[cue.start() :],
                )
                or match_start(r"what (?:happens|will happen)|which", clean[cue.start() :].strip())
            ):
                self.yes_no = self.yes_no or bool(
                    search(
                        r"mov|slid|slip|rest|accelerat|happen|stay|remain|equilibrium|fall|break|which",
                        clean[cue.start() :],
                    )
                )
            elif (
                not asked
                and len(clean[cue.start() :].split()) > 2
                and not search(r"\bdiagram\b", clean)
            ):
                self.missed.append(clean[cue.start() :].strip(" .?"))

    def has(self, pattern: str) -> bool:
        return search(pattern, self.text) is not None

    def find(self, pattern: str) -> re.Match[str] | None:
        return search(pattern, self.text)

    def quantity(self, mark: str) -> Quantity:
        return self.words.quantity(mark)

    def use(self, mark: str, meaning: str) -> str:
        """The value as the notation writes it, now that it has a meaning."""
        self.used[int(swap(r"\D", "", mark))] = meaning
        return self.quantity(mark).shown

    def note(self, text: str) -> None:
        if text not in self.notes:
            self.notes.append(text)

    def marks(self, kind: str, text: str | None = None) -> list[str]:
        """Marks of one kind in order, each once."""
        return list(dict.fromkeys(listed(rf"<{kind}\d+>", self.text if text is None else text)))

    def numbered(self, kind: str) -> list[str]:
        return [
            mark
            for mark in self.marks(kind)
            if self.quantity(mark).value is not None
            and (self.only is None or kind not in "VCLT" or mark in self.only)
        ]

    def asked(self, *keys: str) -> Ask | None:
        return next((ask for ask in self.asks if ask.key in keys), None)

    def sentence_of(self, mark: str) -> str:
        return next((s for s in self.sentences if mark in s), "")

    def around(self, mark: str) -> tuple[str, str]:
        """The text of its sentence before and after the first mention of a mark."""
        before, _, after = self.sentence_of(mark).partition(mark)
        return before, after

    def near(self, mark: str) -> str:
        """The words of a sentence that speak about one value: up to the next one of its kind."""
        before, after = self.around(mark)
        kind = rf"<{mark[1]}\d+>"
        after = cut(r"[,;]? (?:and|while|but) (?=(?:the |any |there is )?(?:no )?friction)", after)[
            0
        ]
        return f"{cut(kind, before)[-1]} {cut(kind, after)[0]}"

    def after_removal(self) -> bool:
        """Whether the questions are about the time after a force has ended."""
        gone = search(REMOVED, self.text)
        if search(
            rf"\b(?:{STRING})(?: [a-z]+){{0,2}} (?:breaks|snaps|parts|(?:will|can|would|may) (?:break|snap))"
            r"[^.]{0,30}\b(?:if|when|at|under|once|above)\b[^.]{0,60}(?:tension|force|<F\d+>|exceed)",
            self.text,
        ):
            return False  # How strong the rope is, not something that happens.
        if gone is None or search(
            rf"\b(?:before|until|when|if) [^.]{{0,40}}(?:{REMOVED})", self.own
        ):
            return False
        if self.own and not search(REMOVED, self.own):
            still = search(
                r"\b(?:while|whilst|when|as) [^.]{0,30}\b(?:acts?|acting|applied|on|pull\w*|push\w*)\b|"
                r"\bduring the (?:first|<T\d>)|\b(?:in|at the end of|after) (?:the |these |those )?(?:first )?<T\d+>",
                self.own,
            )
            over = search(
                r"\b(?:after(?:wards)?|then|further|later|once|stops?|rest|total|altogether|whole|more|"
                r"slows?|decelerat\w*|retardation|deceleration|again|another|before (?:it|<B\d>))\b",
                self.own,
            )
            if still or not over and self.asked("a", "v", "T"):
                return False
        if any(
            search(rf"\b(?:before|until) [^.]{{0,40}}(?:{REMOVED})", ask.words) for ask in self.asks
        ) or (search(rf"\b(?:before|until) [^.]{{0,40}}(?:{REMOVED})", self.sentences[-1])):
            return False
        if match_start(r" (?:from rest|and (?:slides|moves|accelerates))", self.text[gone.end() :]):
            return False  # "He lets go of the crate": it only starts to move there.
        first = [
            ask
            for ask in self.asks
            if search(r"\b(?:before(?:hand)?|at first|initially|originally|earlier)\b", ask.words)
        ]
        if first and len(first) < len(self.asks):
            # "Find the tension before and the acceleration afterwards."
            self.late = [ask for ask in self.asks if ask not in first]
            self.asks = first
            return False
        late = [ask for ask in self.asks if self.text.rfind(ask.words) > gone.start()]
        if self.own and any(ask.words in self.own for ask in late):
            self.asks = late
        if late and len(late) < len(self.asks):
            self.asks = [ask for ask in self.asks if ask not in late]
            self.late = late
            return False
        return bool(late)

    def original_sentence(self, mark: str) -> str:
        """The sentence of the question as it was typed, in lower case."""
        whole = self.words.marked.original
        place = self.quantity(mark).start
        # A line break only ends a sentence before a label or an empty line: pasted text is full of them.
        ends = r"[.?!;](?=\s|$)|\n(?=\s*(?:\(?[A-Za-z0-9]{1,3}[).]\s|[•*-]\s|\n))"
        start = max((m.end() for m in every(ends, whole) if m.end() <= place), default=0)
        stop = search(rf"{ends}|$", whole[place:])
        return swap(r"\s+", " ", whole[start : place + (stop.start() if stop else 0)]).lower()

    def clause_typed(self, mark: str) -> str:
        """The words around a value up to its neighbours of the same kind, as they were typed."""
        text = self.words.text
        place = text.find(mark)
        if place < 0:
            return self.original_sentence(mark)
        start, stop = next((a, b) for a, b in sentences(text) if a <= place < b)
        kind = rf"<{mark[1]}\d+>"
        before, after = cut(kind, text[start:place]), cut(kind, text[place + len(mark) : stop])
        first = place - len(own_words(before[-1])[1] if len(before) > 1 else before[0])
        final = place + len(mark) + len(own_words(after[0])[0] if len(after) > 1 else after[0])
        a, b = self.words.marked.span(first, final)
        return swap(r"\s+", " ", self.words.marked.original[a:b]).lower()

    def for_each(self, mark: str) -> bool:
        """Whether a value holds for each of several bodies: "200 N on each truck"."""
        return bool(self.quantity(mark).per) or bool(
            search(r"\b(?:each|every|both|apiece|per)\b", self.original_sentence(mark))
        )

    def refuse(self, message: str, example: str = "") -> QuestionError:
        return QuestionError(message, example=example)

    def mass(self, index: int, usual: str = "m") -> str:
        thing = self.things[index]
        if thing.mass is None:
            return usual
        return self.use(
            f"<M{self.words.quantities.index(thing.mass)}>", f"mass of {self.name(index)}"
        )

    def name(self, index: int) -> str:
        thing = self.things[index]
        return thing.name or f"the {thing.noun}"

    def head(self, index: int, unknown: bool = False) -> str:
        """``A = 5 kg``: the start of a block in the notation."""
        name = self.things[index].name
        mass = "? kg" if unknown else self.mass(index)
        return f"{name} = {mass}" if name else mass

    # ----- Motion --------------------------------------------------------------------------

    def _stage(self) -> str:
        """``During the first part``: the words of the common text about that part of the motion."""
        asked = search(
            r"\b(first|second|last|final|later) (?:part|stage|phase|section)\b", self.own
        )
        apart = search(r"\b(?:after (?:that|this)|then|afterwards|later)\b", self.text)
        if asked is None or apart is None or self.marks("C", self.own) or search(STEADY, self.own):
            return ""
        return self.text[: apart.start()] if asked[1] == "first" else self.text[apart.end() :]

    def motion(self, *, lengths: bool = True) -> Motion:
        found = Motion(steady=self.has(STEADY))
        text = self.text
        own = self._stage() or self.own
        own_marks = self.marks("C", own)
        own_steady = search(STEADY, own) is not None
        if self.changed and not own_steady and not own_marks:
            found.steady = False  # It moved steadily only before the change.
        own_changes = (
            search(r"\bslow|\bdecelerat|\baccelerat|\bspeed(?:s|ing) up|\bbrak", own) is not None
        )
        if own_marks or own_changes and not own_steady and self.numbered("C"):
            found.steady = own_steady
        if search(
            r"\bfrom rest\b|\b(?:starts?|starting|initially|is|are|was|and) (?:at|in) "
            r"rest(?= and| when|,| "
            r"initially)|\binitially (?:at rest|stationary)|\breleased\b|\blet go\b|"
            r"\b(?:sets off|set off|pulls away|moves off|drives off)\b(?! (?:at|with))|"
            r"\bfrom a standing start|\bstationary\b|\bstarts? (?:its )?motion|\bdropped\b",
            text,
        ):
            found.start = "0"
        if search(
            r"\b(?:to|comes? to|coming to|brought to|come to|came to|bring\w* "
            r"[^.]{0,16}to|before coming to) "
            r"(?:an? )?(?:instantaneous |complete |momentary )?(?:rest|stop|halt|standstill)\b|"
            r"\bstopp?(?:s|ed)? (?:after|in|within|over|across|by|<B)|\bbefore (?:<B\d> )?stop\w*|\buntil "
            r"(?:<B\d> )?stops|\bstopping (?:distance|time)|\bstops\b(?! <B)|"
            r"\b(?:is|was|are) at (?:rest|a standstill) (?:again )?after\b|\bbefore (?:it )?stopping\b",
            text,
        ):
            found.end = "0"
        self._speeds(found)
        if self.changed and not own_steady and found.steady and not own_marks:
            found.steady = False
            steady = next((m for m in self.numbered("V") if m not in (found.start, found.end)), "")
            found.start = found.start or steady
        if lengths:
            self._lengths(found)
        self._times(found)
        if (
            found.end not in ("", "0")
            and not found.start
            and (found.distance or found.time)
            and not found.acceleration
            and search(r"\b(?:lifted|raised|hoisted|picked up|takes off|starts?|set off)\b", text)
            and not search(r"\balready moving|\binitial", text)
        ):
            found.start = "0"
            self.note("It was taken as starting from rest.")
        if found.ground and not found.distance and len(self.things) == 1 and self.slope_angles():
            self._height(found.ground, found)
            found.ground = ""
        for mark in self.numbered("C"):
            if (own_marks and mark not in own_marks) or (own_steady and not own_marks):
                self.used[int(mark[2:-1])] = "acceleration at another moment"
                continue
            before, after = self.around(mark)
            if self._to_show(mark):
                self.use(mark, "acceleration to show")
                self.note(
                    f"The value {self.quantity(mark).shown} is what has to be shown, so "
                    f"it is not used."
                )
                continue
            if (
                found.acceleration
                and self.quantity(found.acceleration).value != self.quantity(mark).value
            ):
                raise self.refuse(
                    "There are two different accelerations here. Ask about one of them at a time."
                )
            if (
                found.steady
                and not own_changes
                and search(r"\bthen\b|\bbefore\b|\bafter|\buntil\b|\bfinally\b", self.text)
                and search(STEADY, swap(r"<C\d+>", "", self.text))
            ):
                raise self.refuse(
                    "It moves steadily at one time and speeds up or slows down at another. Ask about "
                    "one of them at a time."
                )
            found.acceleration = mark
            found.slowing = bool(
                search(r"decelerat|slow|retard|brak", f"{before[-70:]} {after[:20]}")
            )
        return found

    def shown_forces(self, marks: list[str]) -> list[str]:
        """The forces that are given, without those that are only to be shown: "show that T = 20 N"."""
        for mark in [m for m in marks if self._to_show(m)]:
            self.use(mark, "force to show")
            self.note(
                f"The value {self.quantity(mark).shown} is what has to be shown, so it is not used."
            )
        return [m for m in marks if not self._to_show(m)]

    def _to_show(self, mark: str) -> bool:
        """``Show that a = 2 m/s²``, but not ``show what the scale reads when it falls at 2 m/s``."""
        said = self._request_before(mark)
        said = swap(r"\b(?:if|when|while|as|once|after|with|for)\b[^,<]*,", " ", said)
        told = search(r"\b(?:show|prove|verify|confirm)\b(?P<r>.*)$", said)
        return told is not None and not search(r"\b(?:if|when|while|what|how|whether)\b", told["r"])

    def _request_before(self, mark: str) -> str:
        before, _ = self.around(mark)
        cue = CUE.search(before)
        return before[cue.start() :] if cue else ""

    def _speeds(self, found: Motion) -> None:
        pair = self.find(
            r"from (?:a speed of )?(<V\d+>) to (?:a speed of )?(<V\d+>)|"
            r"\bpass\w* [^.<]{0,30}(<V\d+>),? and [^.<]{0,40}(<V\d+>)"
        )
        if pair:
            found.start, found.end = pair[1] or pair[3], pair[2] or pair[4]
            return
        for mark in self.numbered("V"):
            before, after = self.around(mark)
            near = before[-60:]
            value = self.quantity(mark).value
            if self._to_show(mark):
                self.use(mark, "speed to show")
                self.note(
                    f"The value {self.quantity(mark).shown} is what has to be shown, so "
                    f"it is not used."
                )
                continue
            if search(
                r"(?:constant|steady|uniform|terminal)(?: (?:speed|velocity|rate))?(?: of| at)? ?$",
                near,
            ):
                found.steady = True
                self.use(mark, "steady speed")
                continue
            role = self._speed_role(before, after, found)
            old = getattr(found, role)
            if old and old != "0" and self.quantity(old).value != value:
                raise self.refuse(
                    "Two different speeds are given, and it is not clear which comes first."
                )
            setattr(found, role, mark)

    def _speed_role(self, whole: str, after: str, found: Motion) -> str:
        """Whether a speed is the one at the start or the one at the end."""
        near = whole[-60:]
        size = (
            r"(?: (?:an?|its|the))?(?: (?:final|initial|constant))?(?: (?:speed|"
            r"velocity)(?: of| is)?)? ?$"
        )
        if search(rf"\bfrom{size}", near) or search(r"\binitial\w*[^.<]{0,24}$", near):
            return "start"
        if search(
            r"\b(?:released?|let go|launched|starts?|started|pushed off|sent off|set off|given|gets|leaves|left|"
            r"thrown|flicked)(?: (?!from rest)[a-z]+){0,4}? (?:(?:with|at) )?(?:an? |the )?(?:initial )?"
            r"(?:speed|velocity)(?: of)? $",
            near,
        ):
            return "start"
        if search(
            r"\b(?:sent|set|pushed|launched|kicked|slid)(?: off| away)? (?:with|at) $|"
            r"\breach\w* the [a-z]+(?: [a-z]+)? (?:with|at)(?: an?)?(?: (?:speed|velocity) of)? $",
            near,
        ):
            return "start"
        if (
            found.start not in ("", "0")
            and not found.end
            and search(r"\b(?:after|when|once)\b[^.<]*<[LT]\d+>[^.<]{0,60}$", whole)
        ):
            return "end"
        if search(
            rf"\b(?:to|reach\w*|attain\w*|acquir\w*|gain\w*|achiev\w*|until|final){size}", near
        ):
            return "end"
        if (
            len(self.numbered("V")) == 1
            and "0" in (found.start, found.end)
            and found.start != found.end
        ):
            # The other end of the motion is at rest, unless something is let go while moving.
            return "end" if found.start == "0" else "start"
        if search(
            r"\b(?:reach\w*|attain\w*|acquir\w*|gain\w*|achiev\w*|final|increas\w*|"
            r"decreas\w*|reduc\w*|slow\w*)[^.<]{0,28}$",
            near,
        ):
            return "end"
        moving = search(r"\b(?:at|with|travel\w*|mov\w*|project\w*)\b[^.<]{0,20}$", near)
        if (
            match_start(r" (?:after|at the (?:bottom|end|foot)|in <T|within <T)", after)
            and not moving
        ):
            return "end"
        return "start"

    def _lengths(self, found: Motion) -> None:
        for mark in self.numbered("L"):
            before, after = self.around(mark)
            near = before[-60:]
            if int(mark[2:-1]) in self.used:
                continue
            if match_start(
                r" ?(?:above|from|off|over) (?:the |a )?(?:horizontal )?(?:ground|floor|surface|table\b(?! edge))",
                after,
            ) or search(
                r"(?:height|distance)[^.]{0,20} above the (?:ground|floor)[^.]{0,8}$", near
            ):
                found.ground = mark
                continue
            if search(
                r"\b(?:string|rope|cord|cable|tow-bar)[^.<]{0,20}(?:length|is|of)[^.<]{0,10}$", near
            ) or match_start(r"[- ]?(?:long )?(?:string|rope|cord|cable)", after):
                self.use(mark, "length of the rope")
                self.note(
                    f"The rope's length, {self.quantity(mark).shown}, makes no "
                    f"difference to the forces."
                )
                continue
            if (
                match_start(r" ?(?:high|tall)\b", after)
                or search(r"\bheight (?:of|is|=)?[^.<]{0,12}$", near)
                or search(
                    r"\bvertical(?:ly)? (?:distance|height|drop|by|through)[^.<]{0,10}$", near
                )
            ):
                self._height(mark, found)
                continue
            if match_start(
                r"(?: ?,? ?(?:from|away from|beyond) (?:<B|the (?:edge|pulley|wall)))|"
                r"-? ?wide|-? ?thick",
                after,
            ):
                continue
            if found.distance and self.quantity(found.distance).value != self.quantity(mark).value:
                raise self.refuse(
                    "Two different distances are given. Ask about one of them at a time."
                )
            found.distance = mark

    def _height(self, mark: str, found: Motion) -> None:
        """A height on a slope is turned into the distance along it."""
        angles = [a for a in self.marks("A") if self.angle_role(a) == "slope"]
        if len(angles) != 1 or self.quantity(angles[0]).value is None:
            found.distance = mark
            return
        steep = self.quantity(angles[0]).value or 0.0
        height = self.quantity(mark)
        assert height.value is not None
        along = float(f"{height.value / math.sin(math.radians(steep)):.10g}")
        where = self.words.quantities
        where.append(Quantity("L", along, height.start, height.end))
        self.use(mark, "height of the slope")
        found.distance = f"<L{len(where) - 1}>"
        self.used[len(where) - 1] = "distance along the slope"
        self.note(
            f"A height of {height.shown} on this slope is {along:.4g} m along it: s = "
            f"h/sin {exact(steep)}°."
        )

    def _times(self, found: Motion) -> None:
        for mark in self.numbered("T"):
            if found.time and self.quantity(found.time).value != self.quantity(mark).value:
                raise self.refuse("Two different times are given. Ask about one of them at a time.")
            found.time = mark

    def journey(self, found: Motion, way: str) -> str:
        """``goes right with u = 0 m/s v = 20 m/s t = 8 s`` when three of the four are known."""
        parts: list[str] = []
        if found.start and found.end and found.distance and found.time:
            u, v = (
                0.0 if m == "0" else self.quantity(m).value or 0.0 for m in (found.start, found.end)
            )
            size, time = (self.quantity(m).value or 0.0 for m in (found.distance, found.time))
            if abs((u + v) / 2 * time - size) > 0.03 * size:
                raise self.refuse(
                    "The speeds, the distance and the time do not fit one steady acceleration. Leave out the "
                    "one that belongs to another moment."
                )
            self.use(found.time, "time taken")
        for letter, value, meaning in (
            ("u", found.start, "speed at the start"),
            ("v", found.end, "speed at the end"),
            ("s", found.distance, "distance"),
            ("t", found.time, "time taken"),
        ):
            if value and len(parts) < 3:
                shown = "0 m/s" if value == "0" else self.use(value, meaning)
                parts.append(f"{letter} = {shown}")
        if len(parts) < 3:
            return ""
        return f"goes {way} with {' '.join(parts)}"

    def known_count(self, found: Motion) -> int:
        return sum(bool(v) for v in (found.start, found.end, found.distance, found.time))

    # ----- Angles --------------------------------------------------------------------------

    def angle_role(self, mark: str) -> str:
        """What an angle belongs to: slope, force (from the horizontal) or force:slope."""
        before, after = self.around(mark)
        level = rf"(?:horizontal|level|flat) {SLOPE}"
        after = swap(level, "horizontal", after)
        surface = rf"(?:rough |smooth |frictionless |inclined |line of greatest )*{SLOPE}"
        if match_start(
            rf" ?,? ?(?:to|with|from|above|below|up from|relative to) (?:the |a "
            rf")?(?:direction of the )?{surface}\b",
            after,
        ):
            return "force:slope"
        if match_start(
            r",? ?(?:(?:to|with|from|on)(?: either side of| both sides of| each side of)?|either side of|"
            r"on (?:either|each) side,?)(?: of| to)? "
            r"(?:the |its |his |her |their )?(?:direction(?: of (?:motion|travel|movement)|"
            r" in which| it)|line of motion|"
            r"path|course|cent(?:re|er) ?line|way (?:it|<B\d>) (?:mov|go)|forward direction|canal|banks?|bow)\b",
            after,
        ):
            return "force"
        if match_start(
            rf"[- ](?:rough |smooth |frictionless |icy |snowy |snow-covered |inclined |"
            rf"slippery )*(?:{SLOPE}|incline|"
            r"inclination|angle of inclination)\b",
            after,
        ):
            return "slope"
        if search(
            rf"\b(?:handles?|{STRING}(?! of greatest)|leash|arm|force|push|pull|{ROD_WORDS})\b"
            rf"(?:(?!\b{SLOPE}\b)[^.<]){{0,40}}\b(?:slopes(?= (?:at|down|up|upwards?|downwards?))|sloping|"
            r"inclined|tilted|angled|slanting|slants|leans|points?|pointing|rises|rising)\b[^.<]{0,24}$",
            before,
        ):
            return "force"
        if search(r"angle between [^.]{0,60}$", before) and not search(
            rf"between [^.]*{SLOPE}[^.]*$", before
        ):
            return "between"
        nouns = (
            (
                "slope",
                rf"\b(?:{SLOPE}s?\b|tilted|raised|inclination|sloping\b|surfaces? "
                rf"(?=(?:which |that )?(?:is )?(?:inclin|"
                r"tilt|slop))|(?:track|road|table|floor|surface|book|tray|bed|street) "
                r"(?:which |that )?(?:is )?(?:now |then |slowly |"
                r"gradually )?(?:inclin|tilt|slop|rais|makes|at an? (?:angle|incline))\w*)",
            ),
            (
                "force",
                r"\b(?:forces?|push\w*|pull\w*|drag\w*|ropes?|strings?|cables?|cords?|"
                r"wires?|chains?|straps?|"
                r"handles?|tension|thrust|directed|exert\w*|acts?|acting|applied|applies|"
                r"tow\w*|leash|lead|hauled|sling|threads?)\b|<F\d+>",
            ),
        )
        for text in (before, self._earlier(mark)):
            best = (-1, "")
            for role, pattern in nouns:
                for match in every(pattern, text):
                    best = max(best, (match.start(), role))
            if best[1]:
                return best[1]
        return "slope" if self.has(rf"\b{SLOPE}\b") else "force"

    def _earlier(self, mark: str) -> str:
        """The sentence before the one with the mark."""
        for n, sentence in enumerate(self.sentences):
            if mark in sentence:
                return self.sentences[n - 1] if n else ""
        return ""

    def slope_angles(self) -> list[str]:
        """Angles of slopes, without repeats of the same value."""
        found: list[str] = []
        for mark in self.marks("A"):
            if self.angle_role(mark) != "slope":
                continue
            quantity = self.quantity(mark)
            same = [
                m
                for m in found
                if self.quantity(m).value == quantity.value and quantity.value is not None
            ]
            if same:
                self.use(mark, "angle of the slope")
                continue
            found.append(mark)
        return found

    # ----- Friction ------------------------------------------------------------------------

    def frictions(self, rows: list[Row]) -> None:
        """Give every row its coefficients, and find out which surfaces are smooth."""
        single = len(rows) == 1
        ground = [row for row in rows if row.place in ("floor", "slope", "wall")]
        for mark in self.marks("K"):
            quantity = self.quantity(mark)
            if quantity.value is None and self._only_asked(mark):
                continue
            before, after = self.around(mark)
            owners = ground
            if not single:
                near = match_start(
                    r"(?: ?\(?(?:static|kinetic)\)?)?(?: and <K\d+>(?: ?\(?(?:static|kinetic)\)?)?)? ?"
                    r"(?:for|under|on|between) (<B\d>)(?!,? and <B\d>(?! and the))",
                    after,
                )
                names = [int(n) for n in listed(r"<B(\d)>", before)]
                if near:
                    owners = [row for row in ground if row.index == int(near[1][2])]
                elif names and "<B*>" not in cut(r"<K\d+>", before)[-1]:
                    pairs = search(
                        r"(<K\d+>)(?:,| and)+ ?(<K\d+>)[^.]*respectively", self.sentence_of(mark)
                    )
                    recent = cut(r"<K\d+>", before)[-1]
                    pair = search(
                        r"\b(?:between|for|on|under|of) <B(\d)>(?: and (?!<B)|[^<]*$)", recent
                    )
                    if pairs and len(set(names)) == 2:
                        names = [names[0] if mark == pairs[1] else names[1]]
                    elif pair:
                        names = [int(pair[1])]
                    elif search(r"<B\d>,? and <B\d>", recent):
                        pass
                    else:
                        names = names[-1:]
                    owners = [row for row in ground if row.index in names]
            if not owners:
                raise self.refuse("It is not clear which block this friction belongs to.")
            shown = self.use(
                mark,
                {"s": "coefficient of static friction", "k": "coefficient of kinetic friction"}.get(
                    quantity.side, "coefficient of friction"
                ),
            )
            for row in owners:
                slot = {"s": "static", "k": "kinetic", "": "both"}[quantity.side]
                if getattr(row, slot) not in ("", shown):
                    raise self.refuse(
                        "Two different coefficients of friction are given for one surface."
                    )
                setattr(row, slot, shown)
        surfaces = rf"(?:{SURFACE}|{SLOPE}|faces?|surfaces|wall|inclined|contact|planes|slopes)"
        smooth = self.has(
            rf"\b(?:smooth|frictionless)(?: [a-z]+)?(?: [a-z]+)? {surfaces}\b|\b{surfaces} "
            rf"(?:is|are|that is|"
            r"which is|being|was) (?:assumed (?:to be )?)?(?:smooth|frictionless)|"
            rf"\b(?:smooth|frictionless) {surfaces}|(?:all|both|the) (?:surfaces|"
            rf"contacts) are smooth|"
            r"\b(?:ignor\w+|neglect\w*|no|without|negligible) (?:any |all |the |effects "
            r"of |forces? of )*friction|"
            r"friction (?:is |can be |may be |force is )?(?:negligible|ignored|neglected|absent)|"
            r"\bfriction\b(?!less)(?:(?!\bpulley|\bcoefficient)[^.<;]|<B[\d*]>){0,70}?\b(?:is|are|be|being|as)"
            r"(?: so \w+ as to be| completely| safely| also)* (?:negligible|ignored|neglected|absent)|"
            r"assume (?:it is |there is )?(?:no friction|frictionless|smooth)"
        )
        rough = (
            self.has(
                rf"\brough(?: [a-z]+)?(?: [a-z]+)? {surfaces}\b|\b{surfaces} (?:is|are) "
                rf"rough|\brough\b"
            )
            or self.has(r"\bfriction\b(?!less)")
            and not smooth
        )
        for row in ground:
            given = bool(row.static or row.kinetic or row.both)
            row.smooth = smooth and not given
            row.rough = rough and not given

    def _only_asked(self, mark: str) -> bool:
        """``The coefficient of friction is μ. Find μ``: the letter is the unknown."""
        ask = self.asked("μ")
        return ask is not None and (mark in ask.marks or not self.has(r"in terms of"))

    def friction_text(self, row: Row, unknown: bool = False) -> list[str]:
        if unknown:
            return ["μ = ?"]
        if row.static and row.kinetic:
            return [f"μs = {row.static}", f"μk = {row.kinetic}"]
        one = row.both or row.static or row.kinetic
        return [f"μ = {one}"] if one else []

    def assume_smooth(self, rows: Iterable[Row]) -> None:
        rows = list(rows)
        some = any(row.static or row.kinetic or row.both for row in rows)
        for row in rows:
            if some and row.rough and not row.said:
                self.note(f"No friction was given for {self.name(row.index)}, so none was used.")
                continue
            if row.place in ("floor", "slope", "wall") and not (
                row.smooth or row.static or row.kinetic or row.both
            ):
                if row.rough and not any(
                    match_start("resistance|friction|braking", s) for s in row.said
                ):
                    raise self.refuse(
                        "The question speaks of friction but gives no coefficient. Add "
                        "one, such as μ = 0.2, or ask for it."
                    )
                if not any(
                    "resistance" in s or "friction" in s or "braking" in s for s in row.said
                ):
                    self.note("No friction was mentioned, so the surface was taken as smooth.")

    # ----- Forces --------------------------------------------------------------------------

    def force_role(self, mark: str) -> str:
        """resistance, friction, braking, tension, normal or applied: the nearest word decides."""
        before, after = self.around(mark)
        kinds = (
            ("friction", r"\bfriction(?:al)?\b"),
            (
                "resistance",
                r"resist\w*|\bdrag\b(?! force of the)|oppos(?:e|es|ed|ing)\b|retard\w*|air resistance",
            ),
            ("braking", r"\bbrak\w*"),
            ("tension", r"\btensions?\b"),
            (
                "normal",
                r"(?<=normal )(?:reaction |contact )?force\b|(?<=reaction )force\b|\bscales?\b|"
                r"\breading\b|\breads?\b|\bnormal\b|\breaction\b|apparent weight",
            ),
            (
                "applied",
                r"\bforce\b|\bpush\w*|\bpull\w*|\bthrust\b|\bdriv\w+|\btow\w*|\beffort\b|"
                r"\bdrag(?:s|ged)\b|\bexert\w*|\bapplie[ds]\b|\bupward",
            ),
        )
        early = match_start(
            r"[- ]?(?:of |to |due to )?(?:the |a )?(?:constant |total |air |average |"
            r"kinetic |static )*(friction|resist|drag|brak|oppos(?!ite)|retard)",
            after,
        )
        if early:
            return {"friction": "friction", "brak": "braking"}.get(early[1], "resistance")
        if search(
            r"\b(?:newton-?\s?met(?:er|re)|force-?\s?met(?:er|re)|spring (?:balance|scale)|dynamometer)\b",
            before,
        ):
            return "applied"
        held = search(
            r"\b(friction|drag|resistance|air|water|wind|grass|ground|road|snow|brakes?)\b[^.<,;]{0,40}"
            r"\b(?:push\w*|pull\w*|act\w*|exert\w*|hold\w*|work\w*) (?:it |<B[\d*]> |on it |on <B[\d*]> )?"
            r"(?:back|backwards?|against|in the opposite direction|the other way|opposite)\b[^.;]{0,40}$",
            before,
        )
        if held:
            return {"friction": "friction", "brake": "braking", "brakes": "braking"}.get(
                held[1], "resistance"
            )
        if match_start(
            r" (?:(?:horizontal|vertical|applied|external|pushing|pulling|driving|steady|constant|sideways) )*"
            r"(?:force|push|pull)\b(?! (?:of|due|from|caused|that|which|against|oppos|resist))",
            after,
        ) and not search(
            r"\b(?:friction\w*|resist\w*|drag|brak\w*)[^.,<]{0,30}(?:of|is|was|by|=)(?: an?)? ?$",
            before,
        ):
            return "applied"
        best = (-1, "applied")
        for role, pattern in kinds:
            for match in every(pattern, before):
                best = max(best, (match.start(), role))
        # "a frictional force of", "resistance forces of": the word before "force" counts.
        near = search(
            r"\b(friction(?:al)?|resist\w+|brak\w+|drag|oppos(?:ing|es|ed)|retard\w*|air "
            r"resistance)(?: to motion)? forces?\b(?:(?!\bforce|\bpush|\bpull)[^<]|<[BF][\d*]+>)*$",
            before,
        )
        if near:
            word = near[1]
            return (
                "friction"
                if word.startswith("friction")
                else "braking"
                if word.startswith("brak")
                else "resistance"
            )
        if (
            best[1] == "applied"
            and search(r"\bbrak\w*", before)
            and not search(r"\b(?:driv|push|pull|engine)\w*", before[before.find("brak") :])
        ):
            return "braking"
        if best[1] == "applied" and search(
            r"\bforces? (?:opposing|resisting|of resistance)(?:[^<]|<B[\d*]>)*$", before
        ):
            return "resistance"
        return best[1]

    def force_angle(self, mark: str, place: str, count: int, pushing: bool) -> str:
        """The angle of a force as the notation writes it, with a leading space, or nothing."""
        found = [a for a in self.marks("A") if self.angle_role(a).startswith("force")]
        if not found:
            if self.asked("θ") is None and search(
                r"\bat an? (?:unknown |certain |small |given )?angle\b(?! (?:of|to|with|between|<A))|"
                r"\bat an angle (?:to|with|above|below) the horizontal(?! of)|\bslant(?:ing|ed)|"
                r"\bpulls? diagonally|"
                r"\b(?:isn't|is not|not) (?:quite |exactly )?horizontal\b",
                self.sentence_of(mark),
            ):
                raise self.refuse("Give the angle of the force, such as 30° above the horizontal.")
            return ""
        if count > 1:
            found = [a for a in found if a in self.sentence_of(mark)]
            if not found:
                return ""
        found = self._own_angles(mark, found)
        if not found:
            return ""
        values = {self.quantity(a).shown for a in found}
        if len(values) > 1:
            raise self.refuse("Two angles are given for the force. Keep one of them.")
        angle = found[0]
        role = self.angle_role(angle)
        before, after = self.around(angle)
        shown = ""
        for one in found:
            shown = self.use(one, "angle of the force")
        near = f"{before[-50:]} {after[:60]}"
        vertical = bool(
            match_start(
                r" ?,? ?(?:to|with|from|off|of)? ?(?:the )?(?:upward |downward )?vertical", after
            )
        )
        below = bool(
            search(
                r"\bbelow\b|\bdownwards?\b|\bdown (?:from|to) the horizontal|\binto (?:the\b|it\b|<B)|"
                r"depression",
                near,
            )
            or search(r"\bpush\w* (?:[a-z]+ ){0,4}(?:down|downwards?)\b", self.sentence_of(angle))
        )
        above = bool(
            search(
                r"\babove\b|\bupwards?\b|\bup from\b|elevation|\blifts?\b|\braised\b|"
                r"\bover the horizontal",
                near,
            )
        )
        if place == "slope":
            if role == "force:slope":
                return f" at {shown} {'below' if below else 'above'} the slope"
            if vertical:
                return f" at {shown} to the vertical"
            return (
                f" at {shown} {'below ' if below else 'above ' if above else 'to '}the horizontal"
            )
        if not below and not above:
            rope = search(
                rf"\b{STRING}\b|\bpull\w*|\bdrag\w*|\btow\w*|\bhaul\w*|\bleash\b|"
                rf"\bstraps?\b|\btension\b",
                f"{self.sentence_of(mark)} {self.sentence_of(angle)}",
            )
            if pushing and not rope:
                below = True
                self.note(
                    f"A push at {shown} was taken as pointing downwards, into the "
                    f"surface. If it points up, change “below” to “above”."
                )
            elif not rope:
                self.note(
                    f"The force at {shown} was taken as pointing upwards, away from the surface."
                )
        return (
            f" at "
            f"{shown}{' to the vertical' if vertical and not below else ''}{' below' if below else ''}"
            + ("" if below or vertical else " above")
        )

    def _own_angles(self, mark: str, found: list[str]) -> list[str]:
        """Of several forces in one sentence, each takes the angle next to it."""
        sentence = self.sentence_of(mark)
        pulls = [
            m
            for m in self.marks("F", sentence)
            if self.force_role(m) in ("applied", "tension") and self.sentence_of(m) == sentence
        ]
        here = [a for a in found if a in sentence]
        if (
            len(pulls) < 2
            or not here
            or search(r"\b(?:both|each|all|same angle)\b|\bforces of\b", sentence)
            or len({self.quantity(a).shown for a in here}) == len(here) == 1
            and match_start(r"[^<]*<A", sentence)
        ):
            return found
        place = {m: sentence.find(m) for m in pulls}
        own = []
        for angle in here:
            at = sentence.find(angle)
            earlier = [m for m in pulls if place[m] < at]
            owner = max(earlier, key=lambda m: place[m]) if earlier else pulls[0]
            if owner == mark:
                own.append(angle)
        return own

    def _clause_of(self, before: str, after: str) -> str:
        """The words about one of several forces in a sentence."""
        if not search(r"<F\d+>", before + after):
            return f"{before[-90:]} {after[:80]}"
        if search(r"<F\d+>", before):
            before = own_words(cut(r"<F\d+>", before)[-1])[1]
        if search(r"<F\d+>", after):
            after = own_words(cut(r"<F\d+>", after)[0])[0]
        apart = r"<F\d+>|; |,? (?:and|while|but) (?=an? |the |another )|, (?=an? |the |another )"
        return f"{cut(apart, before)[-1][-90:]} {cut(apart, after)[0][:80]}"

    def way_on(self, place: str, mark: str) -> str:
        """The direction of one applied force."""
        sentence = self.sentence_of(mark) if mark else self.text
        before, _, after = sentence.partition(mark) if mark else (sentence, "", "")
        near = self._clause_of(before, after)
        if place == "floor":
            aimed = any(
                self.angle_role(a) == "force" and self.quantity(a).value not in (0, 90)
                for a in self.marks("A", sentence)
            )
            if aimed:
                near = swap(r"\bdown(?:wards?)?\b|\bupwards?\b|\bup\b", "", near)
            if search(
                r"\bvertical(?:ly)? (?:upwards?|force upwards?)|\bupward (?:force|pull)|"
                r"\blifts? up|\b(?:straight|directly|vertically) up(?:wards?)?\b|\bpull\w* (?:<B\d> "
                r")?(?:upwards?|up(?= by| with| on|[,.]|$))\b|"
                r"\bvertical (?:rope|string|cable|cord|chain|pull|tension)|"
                r"\b(?:lift|rais)\w* [^.]{0,30}\bvertical (?:force|pull)|\bvertical (?:force|pull)[^.]{0,30}\blift",
                near,
            ) and not search(r"horizontal", near):
                return "up"
            if search(
                r"\bvertical(?:ly)? downwards?|\bdownward (?:force|push)|\bpress\w* down|"
                r"\b(?:straight|directly) down(?:wards?)?\b|"
                r"\b(?:push|lean|bear)\w* (?:<B\d> |it )?(?:vertically |"
                r"straight )?down(?:wards?)?\b(?! (?:at|the|a)\b)",
                near,
            ):
                return "down"
            if search(r"\bvertical(?:ly)?\b(?! (?:wall|component))", near) and not search(
                r"\bhorizontal|<A\d+>", near
            ):
                raise self.refuse("Say whether the vertical force points up or down.")
            sides = (
                r"\b(to the left|leftwards?|left(?= (?:with|by)\b|[,.]? ?$)|west|westwards?|"
                r"backwards?|in (?:the |an )?opposite "
                r"direction|to its left|against (?:its|the|the direction of(?: its| the)?) (?:motion|movement)|"
                r"opposite to (?:its|the|the direction of(?: its| the)?) (?:motion|movement))\b|"
                r"\b(to the right|rightwards?|right(?= (?:with|by)\b|[,.]? ?$)|east|eastwards?|"
                r"forwards?|to its right)\b"
            )
            behind = search(sides, cut(r"<F\d+>|,| and | while ", after)[0])
            ahead = search(sides, cut(r"<F\d+>|,| and | while ", before)[-1])
            side = behind or ahead
            if self.has(r"\bpulley") and len(self.things) > 1:
                # The pulley is drawn to the right of the table.
                if search(r"\baway from the pulley", sentence):
                    return "left"
                if search(r"\btowards? the pulley", sentence):
                    return "right"
                raise self.refuse(
                    "Say whether the force points towards the pulley or away from it.",
                    "4 kg on floor, F = 10 N left — rope over pulley — 3 kg hanging",
                )
            return "left" if side and side[1] else "right"
        if place == "slope":
            flat = r"\bhorizontal(?:ly)?\b(?! (?:to|surface|floor|table))"
            tilted = any(self.angle_role(a) == "force" and a in sentence for a in self.marks("A"))
            if (
                search(
                    rf"(?<!the ){flat}|\bhorizontal (?:force|push|pull|<F)",
                    swap(
                        r"(?:to|with|above|below|from) the horizontal(?! force| push| pull)",
                        "",
                        near,
                    ),
                )
                and not tilted
            ):
                return "horizontal"
            held = (
                r"(?:prevent|stop|keep|slid\w+|slipp\w+|mov\w+|from|accelerat\w+) [^.,]{0,30}down"
            )
            clear = swap(held, "", near)
            if search(r"\bforwards?\b", clear) and not search(r"\b(?:up|down)", clear):
                return self._heading("slope", self.text) or "up"
            down = search(r"\bdown (?:the|a|an|this|along)|\bdownhill|\bdown\b", clear)
            up = search(r"\bup\b|\bupwards?\b|\buphill|\bupslope", near)
            if down and not up:
                return "down"
            if not up and not self.has(rf"{MOVES} [^.]{{0,40}}\bup\b"):
                self.note("The force along the slope was taken as pointing up it.")
            return "up"
        if mark and len(self.things) == 1 and self.has(r"\bpulley\b"):
            return "up"  # Whoever pulls the rope down lifts the load.
        if (
            mark
            and self.force_role(mark) == "tension"
            and not search(r"\bbelow\b|\bpulls? down", near)
        ):
            return "up"  # A rope only pulls, whichever way the load goes.
        if search(r"\bdown(?:wards?)?\b", near):
            return "down"
        pulls = (
            r"\bup(?:wards?)?\b|\blift|\brais|\bhoist|\bpull|\bhold|\bsupport|\btension|\bthrust|"
            r"\bcable|\brope"
        )
        if (
            len(self.things) > 1
            and self.has(r"\bpulley")
            and mark
            and not search(r"\bup(?:wards?)?\b", near)
        ):
            raise self.refuse("Say whether the force on the hanging block points up or down.")
        if mark and len(self.things) > 1 and not search(pulls, self.text):
            raise self.refuse("Say whether the force on the hanging block points up or down.")
        return "up"

    def applied(self, row: Row, marks: list[str]) -> None:
        """Write the known pushes, pulls and resistances of one block."""
        plain = [m for m in marks if self.force_role(m) in ("applied", "tension")]
        if len(plain) > 1 and row.place == "floor":
            ways = {self.way_on("floor", mark) for mark in plain}
            if len(ways) == 1 and not self.has(r"\bsame (?:direction|way|side)\b|\bboth\b"):
                self.note("The forces were taken as pointing the same way.")
        against = (
            plain[1]
            if row.place == "floor"
            and len(plain) == 2
            and {self.way_on("floor", mark) for mark in plain} == {"right"}
            and self.has(
                r"\b(?:in|from) opposite (?:directions|ways|sides)\b|\bopposite to each other\b|"
                r"\bagainst each other\b|\bin the opposite direction"
            )
            else ""
        )
        for mark in marks:
            role = self.force_role(mark)
            if role in ("applied", "tension"):
                before, after = self.around(mark)
                pushing = bool(
                    search(r"\bpush\w*|\bshov\w*|\bhandle\b|\bpress\w*", f"{before} {after}")
                )
                way = "left" if mark == against else self.way_on(row.place, mark)
                angle = (
                    ""
                    if way == "horizontal"
                    else self.force_angle(mark, row.place, len(plain), pushing)
                )
                letter = self.quantity(mark).letter
                name = letter if letter in ("P", "Q", "X") else "F"
                row.said.append(
                    f"{name} = {self.use(mark, 'force on ' + self.name(row.index))} "
                    f"{way}{angle}".rstrip()
                )
            elif role in ("friction", "resistance", "braking"):
                row.said.append(f"{role} = {self._drag_size(mark, role, row)}")
            else:
                raise self.refuse(
                    f"I could not use the {self.quantity(mark).shown} given for the normal force."
                )

    def _drag_size(self, mark: str, role: str, row: Row) -> str:
        """The size of a resistance, worked out when it is given for every tonne or kilogram."""
        shown = self.use(mark, f"{role} on {self.name(row.index)}")
        quantity = self.quantity(mark)
        if not quantity.per:
            return shown
        mass = self.things[row.index].mass
        if mass is None or mass.value is None or quantity.value is None:
            raise self.refuse(
                f"The {role} is given per kilogram, so the mass of {self.name(row.index)} has "
                "to be a number."
            )
        whole = float(f"{quantity.value * mass.value / quantity.per:.10g}")
        unit = "tonne" if quantity.per == 1000 else "kilogram"
        self.note(
            f"{shown} for every {unit} of {mass.shown} makes a {role} of {exact(whole)} N on "
            f"{self.name(row.index)}."
        )
        return f"{exact(whole)} N"

    # ----- Direction of motion -------------------------------------------------------------

    def heading(self, place: str) -> str:
        """The way a single block goes, or an empty text if nothing says so."""
        if (
            self.own
            and place != "floor"
            and not search(r"\bback\b|\breturns?\b|\bagain\b", self.own)
        ):
            here = self._heading(place, self.own)
            if here:
                return here
        return self._heading(place, self.text)

    def _heading(self, place: str, said: str) -> str:
        text = swap(
            r"\bup to\b|(?<!steady )(?<!constant )(?<!uniform )\b(?:start\w*|speed\w*|"
            r"set|pick\w*|get|gets|slow\w*) (?:up|down)\b|"
            r"\bdown to\b",
            " ",
            said,
        )
        if place == "floor":
            left = r"(?:mov|slid|travel|accelerat)\w* [^.]{0,30}(?:to the left|leftwards|west)\b"
            return "left" if search(left, text) else "right"
        if place == "hanging":
            # The way of a force is not the way of the motion.
            text = swap(
                rf"\bpull\w* (?:vertically |straight )?down(?:wards?)? (?:on |at )?(?:the |an? |its |one )?"
                rf"(?:other |free )?(?:end|{STRING})\b",
                "pulls",
                text,
            )
            text = swap(
                r"\b(?:up|down)wards? (?:lift|force|thrust|pull|push|tension)\b", "force", text
            )
            up = bool(
                search(
                    r"\bupwards?\b|\brais\w+|\bris\w+|\blift\w*|\bhoist\w*|\bascend\w*|"
                    r"\bhaul\w* up|\bpull\w* up|\blaunch\w*|\bclimb\w*|\btakes? off|\bup\b",
                    text,
                )
            )
            down = bool(
                search(
                    r"\bdownwards?\b|\blower\w*|\bdescen\w*|\bfall\w*|\bdrop\w*|\bdown\b|"
                    r"\bsink\w*|\bfell\b",
                    text,
                )
            )
            if up and down:
                moving = listed(
                    r"(?:mov|travel|go|accelerat|is)\w* (?:vertically )?(up|down)", text
                )
                if len(set(moving)) == 1:
                    return str(moving[0])
                return ""
            return "up" if up else "down" if down else ""
        kind = rf"{MOVES}(?:(?!\bdown\b|\bup\b)[^.]){{0,80}}?\b"
        up = bool(
            search(
                rf"{kind}up\b|\bclimb(?:s|ing|ed)? (?:<B|an?|the)|\bascending\b|\buphill\b|\bupwards\b|"
                rf"\bup (?:the|a|an) [^.]{{0,40}}(?:{STEADY})",
                text,
            )
        )
        down = bool(search(rf"{kind}down\b|\bdownhill\b|\bdownwards\b", text))
        if up != down:
            return "up" if up else "down"
        return ""

    def slipping_way(self, row: Row, ask: Ask | None) -> str:
        """Which way a block on a slope is about to go."""
        if row.place == "floor":
            return "left" if any(search(r"\bleft\b", said) for said in row.said) else "right"
        text = self.text
        hold = search(
            r"(?:prevent|stop|keep)\w* (?:<B\d>|it) (?:from )?(?:slid|slip|mov|fall)\w*|"
            r"\b(?:from|against) "
            r"(?:slid|slip|fall)\w* (?:down|back)|(?:slip|slid|mov|fall)\w* (?:back "
            r")?down|\bnot slip down|"
            r"\bhold\w*\b|\bsupport\w*\b|\bat rest\b|\bin equilibrium\b|\bkeep\w* <B\d> "
            r"(?:at|in|still|station)",
            text,
        )
        up = search(
            r"(?:mov|slid|slip|start|push|pull|motion|begin)\w* (?:<B\d> )?(?:[a-z]+ "
            r"){0,3}?up\b|\bup the\b[^.]{0,20}(?:point|verge)|\bupwards?\b",
            text,
        )
        point = search(rf"(?:{SLIP})[^.]{{0,24}}?\b(up|down)\b", text)
        if point:
            return point[1]
        if not any(said[:1] in "FPQX" for said in row.said):
            return "down"
        limit = ask.limit if ask else ""
        if hold and not up:
            return "up" if limit == "max" else "down"
        if up and not hold:
            return "up"
        if limit == "max":
            return "up"
        return ""

    # ----- What to find --------------------------------------------------------------------

    def finds(self, unknown: str = "", *, drop: tuple[str, ...] = ()) -> list[str]:
        """The keys for ``find``, in the order of the question."""
        names = {"res": "f"}
        keys = []
        for ask in self.asks:
            key = names.get(ask.key, ask.key)
            if ask.key == "res" and unknown == "res":
                key = "R"
            if key not in keys and key not in drop:
                keys.append(key)
        return keys
