"""The first half of reading a question: from raw text to plain, marked words.

Every number with a unit becomes a mark such as ``<F3>`` (the third quantity, a force) and
every block, car or person becomes ``<B0>``. After that, ``question.py`` can look for short
phrases such as ``<B0> on a rough slope inclined at <A2>`` whatever the original wording was.
Each character remembers where it came from, so the page can underline what was understood.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from functools import lru_cache

from mechanicscanvas.domain.problem import ProblemError
from mechanicscanvas.formatting import exact

# ----- Patterns -----------------------------------------------------------------------------------

type Found = re.Match[str]


@lru_cache(maxsize=4096)
def pattern(text: str, flags: int = 0) -> re.Pattern[str]:
    """A compiled pattern. The cache of ``re`` itself is too small for all that are used here."""
    return re.compile(text, flags)


def search(text: str, where: str, flags: int = 0) -> Found | None:
    return pattern(text, flags).search(where)


def match_start(text: str, where: str, flags: int = 0) -> Found | None:
    return pattern(text, flags).match(where)


def every(text: str, where: str, flags: int = 0) -> Iterator[Found]:
    return pattern(text, flags).finditer(where)


def listed(text: str, where: str, flags: int = 0) -> list[str]:
    """All matches as text (of the only group, if there is one)."""
    return pattern(text, flags).findall(where)


def swap(text: str, new: str | Callable[[Found], str], where: str, flags: int = 0) -> str:
    return pattern(text, flags).sub(new, where)


def cut(text: str, where: str, flags: int = 0) -> list[str]:
    return pattern(text, flags).split(where)


# ----- Text that remembers where it came from ------------------------------------------------


class Marked:
    """Text that can be rewritten while every character keeps its place in the original."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.original = text
        self.spans = [(n, n + 1) for n in range(len(text))]

    def span(self, start: int, end: int) -> tuple[int, int]:
        """The part of the original that ``text[start:end]`` came from."""
        inside = self.spans[start:end]
        return (min(s for s, _ in inside), max(e for _, e in inside)) if inside else (0, 0)

    def put(self, start: int, end: int, new: str) -> None:
        where = self.span(start, end)
        self.text = self.text[:start] + new + self.text[end:]
        self.spans[start:end] = [where] * len(new)

    def sub(
        self, pattern: str, new: str | Callable[[re.Match[str]], str | None], flags: int = 0
    ) -> None:
        """Like ``re.sub``. A function may return None to leave a match as it is."""
        changes = []
        for match in every(pattern, self.text, flags):
            made = new(match) if callable(new) else match.expand(new)
            if made is not None and made != match[0]:
                changes.append((match.start(), match.end(), made))
        for start, end, made in reversed(changes):
            self.put(start, end, made)


def _words(text: str) -> tuple[str, ...]:
    return tuple(text.split())


# ----- Quantities ----------------------------------------------------------------------------


@dataclass(slots=True)
class Quantity:
    """A number with its unit (in SI), or a letter that stands for one."""

    kind: str
    value: float | None
    start: int
    end: int
    #: The letter it was given as: m, 2m, θ, μ, P.
    letter: str = ""
    #: s or k for a coefficient of static or kinetic friction.
    side: str = ""
    #: What it was used for. Empty means that nothing in the reading depends on it yet.
    use: str = ""
    note: str = ""
    #: "200 N per tonne": the kilograms that each such force belongs to. 0 for a plain force.
    per: float = 0.0
    #: "four passengers of 65 kg each": the value of each one and how many there are, when this is
    #: the whole of them. 0 for a plain value.
    each: float = 0.0
    count: int = 0

    @property
    def shown(self) -> str:
        """As the exact notation writes it."""
        if self.value is None:
            return self.letter
        return f"{exact(self.value)}{_AFTER[self.kind]}"


_AFTER = {
    "M": " kg",
    "F": " N",
    "L": " m",
    "T": " s",
    "V": " m/s",
    "C": " m/s²",
    "A": "°",
    "S": " N/m",
    "K": "",
    "N": "",
    "G": "",
    "X": "",
}

NUM = r"(?:\d+(?:\.\d+)?|\.\d+)(?:\s?/\s?\d+(?:\.\d+)?(?!\.?\d))?"
_PER_S2 = (
    r"m\s?/\s?s(?:ec)?\s?(?:\^\s?\{?2\}?|2|/\s?s(?:ec)?)|m\s?[.·]?\s?s\s?\^?\s?\{?-2\}?|"
    r"met(?:re|er)s? per second (?:squared|per second)|"
    r"met(?:re|er)s? per (?:square second|sec(?:ond)? ?(?:\^2|2|per sec))|m/\(s\^?2\)"
)
#: Unit patterns in the order they are tried, with their kind and their size in SI.
UNITS: tuple[tuple[str, str, float], ...] = (
    (r"N\s?/\s?kg|N\s?kg\s?\^?-1|newtons? per kilogram(?:me)?", "G", 1.0),
    (r"N\s?[·.]?\s?m\b(?!\s?\^?-1)|N\s?s\b|(?i:newton[- ]?(?:met(?:re|er)|second)s?)", "X", 1.0),
    (rf"(?i:{_PER_S2})", "C", 1.0),
    (r"cm\s?/\s?s\s?\^?2", "C", 0.01),
    (r"cm\s?/\s?s", "V", 0.01),
    (r"(?i:km\s?/\s?hr?|kmph|kph|km\s?h\s?\^?-1|kilomet(?:re|er)s? (?:per|an) hour)", "V", 1 / 3.6),
    (r"(?i:mph|miles? per hour)", "V", 0.44704),
    (r"(?i:m\s?/\s?s(?:ec)?|m\s?[.·]?\s?s\s?\^?\s?\{?-1\}?|met(?:re|er)s? per second)", "V", 1.0),
    (r"(?:kN\s?/\s?m|kN\s?m\s?\^?-1)", "S", 1e3),
    (r"N\s?/\s?cm", "S", 1e2),
    (r"N\s?/\s?mm", "S", 1e3),
    (r"N\s?/\s?m|N\s?m\s?\^?-1|(?i:newtons? per met(?:re|er))", "S", 1.0),
    (r"(?i:kgs?|kilo(?:gram(?:me)?)?s?)(?!\s?m(?:\s?/|\^|\s?s\b))", "M", 1.0),
    (r"(?i:tonnes?|metric tons?)|t", "M", 1e3),
    (r"(?i:grams?|grammes?)|g", "M", 1e-3),
    (r"kN|(?i:kilo ?newtons?)", "F", 1e3),
    (r"MN", "F", 1e6),
    (r"(?i:newtons?)|N", "F", 1.0),
    (r"(?i:millimet(?:re|er)s?)|mm", "L", 1e-3),
    (r"(?i:centimet(?:re|er)s?)|cm", "L", 1e-2),
    (r"(?i:kilomet(?:re|er)s?)|km", "L", 1e3),
    (r"(?i:met(?:re|er)s?)|m", "L", 1.0),
    (r"(?i:min(?:ute)?s?)", "T", 60.0),
    (r"(?i:milliseconds?)|ms", "T", 1e-3),
    (r"(?i:hours?|hrs?)", "T", 3600.0),
    (r"(?i:sec(?:ond)?s?)|s", "T", 1.0),
    (
        r"°\s?C|°\s?F|kPa|Pa|kJ|J|kW|W|rpm|(?i:hz|hertz|joules?|watts?|rad(?:ian)?s?|percent|per cent)|%",
        "X",
        1.0,
    ),
    (r"°", "A", 1.0),
    (
        r"(?i:lbs?f?|pounds?|ounces?|oz|slugs?|ft|foot|feet|inch(?:es)?|yards?|tons?|miles?)",
        "X",
        1.0,
    ),
)
UNIT = "|".join(f"(?:{pattern})" for pattern, _, _ in UNITS)
IMPERIAL = r"(?i:lbs?f?|pounds?|ounces?|oz|slugs?|ft|foot|feet|inch(?:es)?|yards?|tons?|miles?)"

COUNTS = {
    "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "twelve": 12,
}  # fmt: skip

#: The counts as a pattern: "two|three|...".
MANY = "|".join(COUNTS)

# ----- Vocabulary ----------------------------------------------------------------------------

PEOPLE = _words(
    "person man woman boy girl child student passenger painter worker gardener teacher "
    "climber gymnast acrobat astronaut skydiver sky-diver parachutist skier snowboarder "
    "skater cyclist driver runner athlete farmer builder mother father dad mum porter "
    "window-cleaner cleaner lady gentleman rider user visitor guest tourist teenager adult pupil "
    "player goalkeeper jumper sprinter swimmer employee waiter nurse soldier sailor fisherman "
    "dancer cyclist's motorcyclist jogger pilot diver firefighter fireman labourer laborer "
    "engineer physicist mover workman shopper somebody someone brother sister son daughter "
    "friend guy bloke chap lad lass dude fellow operator miner cowboy operative kid toddler baby "
    "janitor caretaker courier postman clerk grandmother grandfather "
    "uncle aunt neighbour neighbor roommate hiker mountaineer rock-climber stuntman abseiler "
    "caver rescuer paramedic surfer decorator technician crewman kayaker lifeguard "
)
THINGS = _words(
    "block box crate mass particle object body car trailer van truck lorry locomotive engine "
    "train carriage wagon waggon coach caravan cart trolley sled sledge toboggan sleigh book "
    "parcel package packet suitcase stone rock brick bucket pail load weight rocket balloon "
    "helicopter picture painting sign lamp light chandelier ball sphere puck coin "
    "refrigerator fridge sofa couch desk chest trunk cabinet cupboard bookcase wardrobe "
    "roller mower lawnmower bicycle bike motorcycle motorbike boat barge ship aeroplane "
    "airplane plane-body glider tile log slab disc disk ring bead platform cage container "
    "tractor vehicle bus tank bag sack basket barrel cube cylinder cone stationery pot "
    "plantpot flowerpot plant banner safe piano television tv table-top magnet eraser phone "
    "laptop case carton item specimen monkey dog cat horse elephant bob plumb-bob anchor "
    "beam-load girder pallet drum keg shell bullet toy buggy pram pushchair scooter "
    "skateboard surfboard snowmobile icebox ice-block tyre tire statue engine-block machine "
    "generator plough plow harrow baler canoe dinghy yacht tube bale lift elevator hoist pan "
    "scale-pan hanger hook-load vase birdfeeder feeder "
    "ornament decoration bauble mirror clock speaker kite capsule probe spacecraft spaceship "
    "lander module payload counterweight ingot casting stool chair hatchback saloon minibus "
    "jeep taxi pickup suv railcar tram tanker tugboat go-kart kart dumbbell barbell kettlebell "
    "hamper broom mop dresser freezer dishwasher washing-machine boulder wheelbarrow stretcher "
    "backpack rucksack satchel briefcase handbag toolbox carrier dolly skip ute limousine jet aircraft "
    "ambulance minivan racing-car coal-truck hockey-puck crate-load tray gondola cabin "
)
#: Things that carry or surround others; they only count as blocks when they have a mass.
_PLURALS = {
    "box": "boxes",
    "body": "bodies",
    "mass": "masses",
    "lorry": "lorries",
    "person": "people",
    "man": "men",
    "woman": "women",
    "child": "children",
    "bus": "buses",
    "toboggan": "toboggans",
}


def plural(noun: str) -> str:
    ending = "es" if noun.endswith(("s", "x", "z", "ch", "sh")) else "s"
    return _PLURALS.get(noun, noun + ending)


#: "A crane lifts two crates": here the plural is a verb.
_VERBS_TOO = ("lift", "hoist", "rock", "ship", "can")
ONE = {plural(noun): noun for noun in (*THINGS, *PEOPLE) if noun not in _VERBS_TOO}
NOUN = "(?:" + "|".join(sorted((*THINGS, *PEOPLE), key=len, reverse=True)) + ")"
NOUNS = "(?:" + "|".join(sorted(ONE, key=len, reverse=True)) + ")"

STRING = (
    r"(?:strings?|cords?|ropes?|cables?|threads?|wires?|chains?|twines?|tethers?|"
    r"lines?|vines?|straps?)"
)
ROD_WORDS = r"(?:tow-?bars?|tow bars?|rods?|couplings?|couplers?|bars?|drawbars?|tow-?hitch|hitch)"
#: Words that cannot be part of "a small red wooden block".
STOP = (
    r"(?:a|an|the|is|are|was|were|be|been|and|or|of|on|to|that|which|who|with|by|in|at|"
    r"from|has|have|had|it|its|into|onto|over|under|up|down|against|through|along|across|for|as|if|"
    r"when|while|then|"
    r"so|but|two|three|four|each|both|all|between|mass|masses|find|calculate|determine|what|how|"
    r"rests?|sits?|lies|lie|hangs?|slides?|moves?|pulls?|pushes|pulled|pushed|acts?|"
    r"applied|will|can|"
    r"connected|attached|joined|tied|having|whose|weighing|weighs?|carries|carrying|holds?|same|"
    r"equal|other|supports?|lifts?|raises?|drags?|tows?|towing|pulling|pushing|holding|dragging|"
    r"accelerates?|reads?|not|no|does|do|drives?|driving|suspended|placed|released|"
    r"stands?|standing|"
    r"exerts?|passes|passing|leaves|leaving|just|only|given|show|state|this|these|those|than|"
    r"underneath|beneath|below|above|behind|beside|near|off|out|after|before|until|because|also|"
    r"now|they|he|she|you|we|there|where|some|inside|outside|within|without|upon|atop|around|"
    r"about|past|since|still|again|must|should|would|could|may|might|them|plus|why|whether|"
    r"their|his|her|my|our|your)"
)
ADJ = rf"(?:(?!{STOP}\b)[a-z][a-z'-]*,? )"
DET = r"(?:the|an?|one|another|this|that|its|his|her|their|each|every|any)"

SPELLINGS = _words(
    "coefficient coefficients friction frictional frictionless horizontal horizontally "
    "vertical vertically acceleration accelerates accelerate accelerating accelerated "
    "deceleration calculate determine inclined incline inclination inextensible kinetic "
    "static dynamic pulley pulleys tension constant velocity connected attached suspended "
    "resistance magnitude reaction released stationary equilibrium elevator surface particle "
    "particles trailer spring extension stiffness maximum minimum parallel perpendicular "
    "respectively between newtons kilograms degrees seconds metres meters limiting supported "
)
KNOWN = frozenset(
    SPELLINGS
    + _words(
        "included includes including statics dynamics friction-free particular corrected attacked "
        "accelerations tensions extensions frictions resistances decelerates decelerating "
        "decelerated calculated calculates determined determines suspends suspend resistant "
        "reactions incline inclines extensible connect connects connecting supports springs "
        "velocities surfaces coefficient's constantly consistent consisting trailers elevators "
        "elevated statement stationery release releases parallels minimise maximise minimize "
        "maximize kilogram newton second degree metre meter magnitudes vertices attach attaches "
        "support supporting related limited position positive passenger particle's traveller "
        "limits between string strings pulled pulling pulls pushed pushes pushing sprung sting "
        "suspension tensioned second's inclination supported surfaced combined refined defined "
        "declined confined reclined reached relaxed replaced realised remaining removed contact "
        "contacts contacted constants collected corrects direct distance distances different "
        "difference denoted detached dropping dragged driving during maximal minimal minimise "
        "station started standing starting vertex released reducing masses forces kinetics "
        "fractional functional function motion reactions reading readings "
    )
)


def _distance(one: str, two: str, most: int) -> int:
    """How many letters differ, counting two swapped neighbours as one mistake."""
    if abs(len(one) - len(two)) > most:
        return most + 1
    before: list[int] = []
    row = list(range(len(two) + 1))
    for i, a in enumerate(one, start=1):
        older, before, row = before, row, [i]
        for j, b in enumerate(two, start=1):
            cost = min(before[j] + 1, row[j - 1] + 1, before[j - 1] + (a != b))
            if i > 1 and j > 1 and a == two[j - 2] and one[i - 2] == b:
                cost = min(cost, older[j - 2] + 1)
            row.append(cost)
    return row[-1]


def respell(match: re.Match[str]) -> str | None:
    word = match[0].lower()
    if word in KNOWN or word in ONE or word in THINGS or word in PEOPLE:
        return None
    most = 1 if len(word) < 9 else 2
    for right in SPELLINGS:
        if right[0] == word[0] and _distance(word, right, most) <= most:
            return right
    return None


# ----- Bodies --------------------------------------------------------------------------------


@dataclass(slots=True)
class Thing:
    """A block, car or person of the question."""

    noun: str
    name: str = ""
    mass: Quantity | None = None
    #: m₁ when the question calls the block by its mass.
    label: str = ""
    #: Words right before the noun: hanging, upper, first.
    tags: set[str] = field(default_factory=set)

    @property
    def called(self) -> str:
        """How to name it in a sentence for the reader."""
        if self.name:
            return self.name
        if self.mass is not None and self.mass.value is not None:
            return f"the {self.mass.shown} {self.noun}"
        return f"the {self.noun}"


@dataclass(slots=True)
class Crowd:
    """A value that holds for each of several: ``three crates of 20 kg each``."""

    #: How many there are; 0 when the question does not say.
    count: int
    noun: str
    #: The mark of the value of each one.
    mark: str
    #: Whether a word such as "each" or "average" says that it is the value of each one.
    told: bool
    #: Whether the values were added up.
    done: bool = False


class Unread(ProblemError):
    """Something in the text could not be understood."""


@dataclass(slots=True)
class Words:
    """The question after its quantities and bodies were marked."""

    marked: Marked
    quantities: list[Quantity]
    things: list[Thing]
    g: float | None = None
    notes: list[str] = field(default_factory=list)
    #: Letters that stand for forces: {"P": "<F3>"}.
    symbols: dict[str, str] = field(default_factory=dict)
    #: How the parts were labelled in the question: {"a": "1"}.
    labels: dict[str, str] = field(default_factory=dict)
    #: Values that hold for each of several things.
    crowds: list[Crowd] = field(default_factory=list)
    #: Forces given as (3i − 2j) N: the mark of each with its parts to the right and up.
    vectors: dict[str, tuple[float, float]] = field(default_factory=dict)

    @property
    def text(self) -> str:
        return self.marked.text

    def quantity(self, mark: str) -> Quantity:
        return self.quantities[int(swap(r"\D", "", mark))]


def own_words(between: str) -> tuple[str, str]:
    """Which words between two values belong to the first and which to the second.

    "... <F1> on the engine and <F2> on each wagon": what follows "and" speaks about the second.
    """
    joint = search(r",? (?:and|while|whereas|but)\b|[,;]", between, re.I)
    return (between[: joint.start()], between[joint.end() :]) if joint else (between, between)


# ----- Sentences ------------------------------------------------------------------------------


def sentences(text: str) -> list[tuple[int, int]]:
    """Start and end of every sentence. Numbers are marks by now, so a full stop ends one."""
    found = []
    start = 0
    for match in every(r"[.?!;](?=\s|$|\))|$", text):
        if text[start : match.end()].strip():
            found.append((start, match.end()))
        start = match.end()
    return found
