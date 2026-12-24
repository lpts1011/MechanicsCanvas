"""Several things with one value: ``four passengers of 65 kg each`` are 260 kg, not 65 kg.

People in a lift or boxes on a lorry move as one load, so their masses are added up here, before
anything else looks at them. Blocks in a row stay apart: ``reading_bodies.py`` makes one body of
each. What was neither added up nor made into several bodies is remembered, and refused at the end
by ``left_alone``: a count that is overlooked gives a wrong answer without any sign of it.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import TYPE_CHECKING

from mechanicscanvas.formatting import exact

from .words import (
    COUNTS,
    MANY,
    NOUNS,
    ONE,
    PEOPLE,
    STOP,
    STRING,
    Crowd,
    Found,
    Quantity,
    Thing,
    Unread,
    every,
    match_start,
    search,
)

if TYPE_CHECKING:
    from .reading_numbers import Maker

_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50}
_ONES = {"one": 1, **{word: value for word, value in COUNTS.items() if value < 10}}
_MORE = {
    "half a dozen": 6, "a dozen": 12, "one dozen": 12, "two dozen": 24, "a pair of": 2, "a couple of": 2,
    "eleven": 11, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
    "eighteen": 18, "nineteen": 19,
}  # fmt: skip
_COUNT = (
    rf"(?:{'|'.join(_MORE)}|(?:<N\d+>|{MANY}) dozen|"
    rf"(?:{'|'.join(_TENS)})(?:[- ](?:{'|'.join(_ONES)}))?|{MANY}|<N\d+>)"
)
#: Words between a count and its noun: "three identical wooden".
_ADJ = rf"(?:(?!(?:{STOP}|{_COUNT})\b)[a-z][a-z'-]*,? |(?:equal|other|same) ){{0,3}}?"
#: Things that are counted without having a mass, and units.
_NOT = (
    rf"(?!(?:{STRING}|forces|tensions|times|seconds|minutes|hours|metres|meters|parts|sections|stages|"
    r"cases|sides|ends|pulleys|springs|wheels|points|surfaces|pieces of|is|has|was|its|this|us|"
    r"oscillations|swings|vibrations|cycles|bounces|periods|coefficients|decimals|figures|places|strands|floors|storeys|newtons|degrees|kilograms|grams|"
    r"tonnes|axes|marks|turns|masses of the|weighs|hangs|rests|sits|lies|stands|moves|carries|holds|pulls)\b)"
)
_PLURAL = rf"(?:{NOUNS}|people|crew members|{_NOT}(?!{STOP}\b)[a-z]{{2,}}s)"
_COUNTED = (
    rf"(?<![\w<-])(?:(?:the|its|his|her) )?(?P<c>{_COUNT}) (?:of the )?{_ADJ}(?P<n>{_PLURAL})\b"
)
_MASS = (
    r"(?P<m><M\d+>|(?:(?<=weighing )|(?<=weighs )|(?<=weigh )|(?<=weight )|(?<=weight of )|"
    r"(?<=weight is ))<F\d+>)"
)
#: The few words that may stand between "four passengers" and the mass of each of them.
_LINK = (
    r"(?:[ ,(=]|\b(?:each one|every one|each|all|who|which|that|are|is|were|have|has|having|with|whose|"
    r"of|(?-i:an?)|the|their|"
    r"average|mean|typical|same|equal|identical|about|roughly|approximately|around|mass|masses|weights?|"
    r"weighs?|weighing|being|individual|every)\b)*?"
)
#: "standing in the lift", between the two.
_PLACE = (
    r"(?P<p>,? (?:(?:who|which|that) )?(?:(?:are|is|were) )?(?:(?:standing|sitting|riding|travelling|"
    r"seated|placed|stacked|loaded|lying|packed|already) )?(?:in|inside|on|onto|into|aboard)(?: [a-z]+){0,3}?),?"
)
_EACH = (
    r"\b(?:each|every|average|mean|apiece|identical|equal|same|per|typical|"
    r"all(?= (?:of|with|having|weighing)\b))\b"
)
_TAIL = r"(?P<t>\)?,? ?(?:each|apiece|on (?:the )?average|per (?:person|passenger|head|[a-z]+))\b)?"
_TOGETHER = r"\)?,? ?(?:\(?in total|altogether|together|between them|combined|all told|in all)\b"
_WHOLE = r"\b(?:total|combined|together|altogether|joint|overall)\b"

#: What carries people or things, so that they move as one with it.
_CARRIER = (
    r"(?:lift|elevator|hoist|cage|car|van|truck|lorry|bus|minibus|taxi|jeep|tram|train|railcar|boat|raft|"
    r"canoe|kayak|barge|dinghy|ferry|sled|sledge|sleigh|toboggan|bobsleigh|bobsled|trolley|cart|wagon|"
    r"trailer|wheelbarrow|buggy|pram|cradle|platform|basket|balloon|gondola|cable car|cabin|capsule|"
    r"helicopter|pallet|bucket|skip|container|crate|box|tray|pan|scale-?pan|chair-?lift|tractor|"
    r"wheelchair|swing|hammock|spring|scaffold|bag|sack|rucksack|backpack|pickup|aeroplane|plane|"
    r"airplane|aircraft|glider|carriage|vehicle|roller coaster|rocket|tandem|motorbike|bicycle|scooter)"
)
_HOLDS = (
    r"(?:carr(?:y|ies|ying)|contain(?:s|ing)?|hold(?:s|ing)?|transport(?:s|ing)?|(?:is |are )?(?:loaded|laden|"
    r"filled|packed|stacked) with|bring(?:s|ing)?|tak(?:es|ing)|has|have|having|with|bear(?:s|ing)?|"
    r"support(?:s|ing)?|rais(?:es|ing)|and)"
)
#: These follow a vehicle; they do not ride on it.
_BEHIND = r"(?:trailers|wagons|waggons|carriages|coaches|caravans|trucks|trolleys|carts|sledges|cars|barges)"
_JOINED = r"\b(?:connect\w*|join\w*|coupl\w*|attach\w*|tied|link\w*|touch\w*|in contact|side by side|pulley)\b"
_PUSH = r"(?:push|pull|drag|haul|lift|tow|heave|shove|tug)\w*"


def _number(maker: Maker, word: str) -> int:
    """How many "three", "a dozen", "twenty-five" or "<N4>" are; 0 when it is no count."""
    small = word.lower()
    if small not in _MORE and small.endswith(" dozen"):
        return 12 * _number(maker, small.removesuffix(" dozen"))
    if small.startswith("<n"):
        value = maker.found[int(small[2:-1])].value or 0.0
        return int(value) if value == int(value) and 2 <= value <= 1000 else 0
    if small in _MORE:
        return _MORE[small]
    if small in COUNTS:
        return COUNTS[small]
    tens, _, ones = small.replace(" ", "-").partition("-")
    return _TENS.get(tens, 0) + _ONES.get(ones, 0)


def _is_count(maker: Maker, word: str) -> None:
    """The number only counts things, so nothing else has to use it."""
    if number := match_start(r"<N(\d+)>", word):
        maker.found[int(number[1])].use = "count"


def _one_of(noun: str) -> str:
    small = noun.lower()
    if small in ONE:
        return ONE[small]
    if small.endswith(("sses", "xes", "ches", "shes")):
        return small.removesuffix("es")
    return {"crew members": "person"}.get(small, small.removesuffix("s"))


def _person(noun: str) -> bool:
    return _one_of(noun) in PEOPLE


def add_up(maker: Maker) -> None:
    """Replace every load of several equal things by one thing with their whole mass."""
    maker.marked.sub(
        rf"\b(an?|the|his|her|their) (?:family|group|crew|team|party) of ({_COUNT})(?=,| (?:with|whose|each|who|"
        r"has|have|is|are|in|on)\b)",
        r"\2 people",
        re.I,
    )
    _told_directly(maker)
    _told_apart(maker)
    _same_all_along(maker)
    _not_added(maker)
    _several_pulls(maker)


# ----- Masses ----------------------------------------------------------------------------------------


def _told_directly(maker: Maker) -> None:
    """``carrying five crates, each 20 kg`` and ``six 25 kg bags``."""
    inside = rf"{_PLACE}(?= (?:each|with|whose|of|having|and|all)\b|,)(?={_LINK}{_EACH}){_LINK}"
    after = rf"{_COUNTED}(?:{_LINK}|{inside}){_MASS}{_TAIL}"
    before = (
        rf"(?<![\w<-])(?P<c>{_COUNT})(?: ?x)? {_ADJ}(?P<m><M\d+>)-? {_ADJ}(?P<n>{_PLURAL})\b"
        r"(?P<t>)(?P<p>)"
    )
    where = r"(?P<p>(?: (?:in|on|inside) (?:an? |the )?[a-z]+)?)"
    share = (
        rf"\b(?:the |an? )?(?P<t>average|mean) (?:mass|weight) of (?:each of )?(?:the )?{_COUNTED}{where}"
        rf"(?: (?:is|was|being|equals|=|of|as))* {_MASS}"
    )
    each = (
        rf"\b(?P<t>each) (?:one )?of (?:the )?{_COUNTED}{where}"
        rf"(?: (?:has|have|weighs|is|with|having|an?|mass|weight|of))* {_MASS}"
    )
    for shape in (share, each, after, before):
        while match := _next(maker, shape):
            _together(maker, match, shape is before)


def _next(maker: Maker, shape: str) -> Found | None:
    """The first match that has not been dealt with and really counts something."""
    seen = {crowd.mark for crowd in maker.crowds}
    for match in every(shape, maker.marked.text, re.I):
        count = _number(maker, match["c"])
        behind = maker.marked.text[match.end() :]
        if (
            count < 2
            or match["m"] in seen
            or maker.found[int(match["m"][2:-1])].value is None
            or search(_WHOLE, match[0], re.I)
            or match_start(_TOGETHER, behind, re.I)
            or search(r"\bone of (?:the )?$", maker.marked.text[: match.start("c")], re.I)
            or match.start("m") > match.start("n")
            and not search(_EACH, match[0], re.I)
            and search(
                r"^[^.;?!]*?(?:,|,? and|,? while) (?:(?:the )?other )?(?:an? |of |the )*(?:mass )?(?:<M\d|\d*m\b)",
                behind,
            )
        ):
            continue
        return match
    return None


def _together(maker: Maker, match: Found, direct: bool) -> None:
    """Add the masses up if they ride on something, or remember how many bodies there should be."""
    count = _number(maker, match["c"])
    text = maker.marked.text
    told = direct or bool(match["t"]) or search(_EACH, match[0], re.I) is not None
    _is_count(maker, match["c"])
    if not told or not _rides(text, match):
        maker.crowds.append(Crowd(count, match["n"].lower(), match["m"], told))
        if match["c"].startswith("<N") and count <= 12:
            word = next((word for word, value in COUNTS.items() if value == count), "")
            if word:
                maker.marked.put(match.start("c"), match.end("c"), word)
        return
    mark = _sum(maker, match["m"], count, match["n"])
    noun = _one_of(match["n"])
    article = "an" if noun[0] in "aeiou" else "a"
    maker.marked.put(
        match.start(),
        match.end(),
        f"{article} {noun} {'weighing' if mark[1] == 'F' else 'of mass'} {mark}{match['p'] or ''}",
    )


def _sum(maker: Maker, mark: str, count: int, noun: str) -> str:
    """The mark of the whole mass (or weight, or force) of ``count`` equal ones."""
    one = maker.found[int(mark[2:-1])]
    whole = float(f"{(one.value or 0.0) * count:.10g}")
    what = {"M": "mass", "F": "force"}[one.kind]
    one.use = f"{what} of each"
    maker.found.append(
        Quantity(one.kind, whole, one.start, one.end, each=one.value or 0.0, count=count)
    )
    made = maker.found[-1]
    maker.notes.append(f"{count} {noun.lower()} of {one.shown} each make {made.shown}.")
    maker.crowds.append(Crowd(count, noun.lower(), mark, True, done=True))
    return f"<{one.kind}{len(maker.found) - 1}>"


def _rides(text: str, match: Found) -> bool:
    """Whether the counted ones move as one load: in a lift, on a sledge, in a bucket."""
    start, end = match.start(), match.end()
    stop = max(text.rfind(mark, 0, start) for mark in ".;?!") + 1
    before = text[stop:start].lower()
    behind = text[end : end + 90].split(".")[0].lower()
    noun = match["n"].lower()
    spot = (
        rf"^,? ?(?:(?:who|which|that|and) )?(?:(?:is|are|were|stand|sit|ride|travel|lie) )?(?:[a-z]+ )?"
        rf"(?:in|inside|on|on top of|into|onto|aboard)(?: board)? "
        rf"(?:it\b|board|top\b|the\b|(?:an? )?(?:[a-z<>\d-]+ ){{0,3}}?{_CARRIER}\b)"
    )
    place = (match["p"] or "").lower()
    if search(r"\bstacked\b", text[max(0, stop - 1) :], re.I) and search(
        r"\bbetween\b", text, re.I
    ):
        return False
    if _person(noun):
        if search(
            rf"\b{_CARRIER}\b[^;]*\b(?:with|carrying|containing|holding|carries|holds|has) $",
            before,
        ):
            return True
        if match_start(
            rf",? ?(?:who )?(?:(?!(?:in|on|an?|the|of)\b)[a-z]+ ){{0,2}}?{_PUSH}\b(?! by)", behind
        ):
            return False  # Whoever pushes is no load.
        if search(_JOINED, f"{before[-60:]} {behind}"):
            return False
        return search(rf"\b{_CARRIER}s?\b", text, re.I) is not None
    if match_start(rf"{_BEHIND}$", noun) and not search(
        r"\b(?:carr|contain|transport|bear)\w* $", before
    ):
        return False
    if match_start(rf"[^<]{{0,60}}{_JOINED}", behind) or search(rf"{_JOINED}[^<]{{0,30}}$", before):
        return False
    hung = (
        rf"^,? ?(?:are |both )?(?:hang|hung|suspended)\w* (?:together )?(?:from|on|by) (?:an?|the|"
        rf"one) (?:[a-z]+ )?(?:{STRING}|hook|crane)\b"
    )
    if search(hung, behind) and not search(
        r"\b(?:below|beneath|under|each other|pulley|other end|ends|peg)\b", text, re.I
    ):
        return True
    raised = (
        r"^,? ?(?:are |is )?(?:(?:being|all) )?(?:lifted|raised|hoisted|lowered|hauled up|pulled up|held up)"
        r"(?: up)?(?: together| at once| at the same time| in one go)*(?: vertically)? (?:by|with|using|on) "
        r"(?:an?|the|one|its) (?:[a-z]+ ){0,2}?(?:crane|rope|cable|chain|winch|hoist|helicopter|forklift)\b"
    )
    if search(raised, behind) and not search(
        r"\b(?:below|beneath|under|each other|pulley)\b", text, re.I
    ):
        return True
    lifted = (
        r"\b(?:crane|winch|cable|rope|chain|forklift|magnet)\b[^<;]*"
        r"\b(?:lift|rais|lower|hoist|carr|hold)\w* $"
    )
    if search(lifted, before) and not search(r"\b(?:below|beneath|under|each other)\b", text, re.I):
        return True
    held = search(
        rf"\b(?P<v>{_CARRIER})\b(?P<b>[^;?]*?)\b{_HOLDS} (?:it |up |[a-z]+ing )?$", before
    )
    if held is None and stop > 1:
        # "The trolley is 20 kg. It carries ...".
        held = search(rf"^ ?(?:it|this|which) (?:[a-z]+ )?{_HOLDS} $", before)
    if held is not None and not search(rf"\b{_PUSH}\b[^<]*$", before[held.start() :]):
        return True
    if search(spot, place):
        return True
    ground = r"[^.]{0,30}\b(?:table|floor|slope|plane|incline|ramp|surface|ground|ice|road|track)\b"
    return bool(
        match_start(spot, behind)
        and search(rf"\b{_CARRIER}\b", text, re.I)
        and not match_start(ground, behind)
    )


def _told_apart(maker: Maker) -> None:
    """``There are five workers in the lift. Each worker has a mass of 80 kg.``"""
    owner = (
        r"(?: (?:one |man )?(?:of (?:them|the [a-z]+|these [a-z]+)|"
        rf"(?!(?:of|has|is|with|{_PUSH})\b)[a-z]+))?"
    )
    has = (
        r"(?:,? (?:has|have|having|weighs|weigh|is|was|with|of|an?|the|about|approximately|average|mean|"
        r"mass|weight|be|to|can|may|taken|as|being|=))*"
    )
    single = r"(?P<w>(?!(?:mass|weight|total|lift)\b)[a-z]+)"
    shapes = (
        rf"\b(?P<k>each|every){owner}{has} {_MASS}",
        rf"\b(?:their|whose|an?|the|with an?|and an?) (?P<k>average|mean) (?:mass|weight)"
        rf"(?: of (?:the |each |an? )?[a-z]+)?{has} {_MASS}",
        rf"\b(?:the |an? )?(?P<k>average|typical) [a-z]+{has} {_MASS}",
        rf"\b(?:the )?[a-z]+s (?:have|with) (?:an? |the )?(?P<k>average|mean|same|equal) "
        rf"(?:mass|masses|weight)(?: (?:of|is))? {_MASS}",
        rf"\b(?P<k>they) (?:have|weigh)(?: (?:an? |the )?(?:mass|masses|weight|average|mean|same|of))* "
        rf"{_MASS}(?= each)",
        rf"\b(?:allow(?:ing)?|assum(?:e|ing)|tak(?:e|ing)|at|using) (?P<k>){_MASS} "
        r"(?:each|apiece|per [a-z]+|for each [a-z]+)",
    )
    ones = (
        rf"\b(?:(?:assum\w+|suppos\w+|tak\w+)(?: that)? )?(?P<k>an?|each|every) {single}"
        rf"(?: (?:with|and|including) [a-z ]{{2,24}}?)?{has} {_MASS}",
        rf"\b(?:(?:assum\w+|suppos\w+|tak\w+|with)(?: that)? )?(?:the |an? )?(?P<k>average |mean )?(?:mass|weight) "
        rf"(?:of (?:an?|one|each|every)|per) {single}{has} {_MASS}",
    )
    bare = rf"{_COUNTED}(?P<p>)(?P<m>)(?P<t>)"
    for shape in (*shapes, *ones):
        for match in list(every(shape, maker.marked.text, re.I)):
            mark = match["m"]
            if (
                mark in {crowd.mark for crowd in maker.crowds}
                or maker.found[int(mark[2:-1])].count
                or maker.found[int(mark[2:-1])].value is None
                or mark not in maker.marked.text
                or match_start(_TOGETHER, maker.marked.text[match.end() :], re.I)
                or search(_WHOLE, match[0], re.I)
            ):
                continue
            place = maker.marked.text.find(match[0])
            groups = [
                one
                for one in every(bare, maker.marked.text, re.I)
                if _number(maker, one["c"]) > 1
                and not match_start(rf"{_LINK}<[MF]\d", maker.marked.text[one.end() :], re.I)
            ]
            named = [one for one in groups if _one_of(one["n"]) in match[0].lower()]
            if shape in ones:
                # "A child has a mass of 30 kg" says it of every child only when children were counted.
                groups = named = [one for one in groups if _one_of(one["n"]) == match["w"].lower()]
                if not groups:
                    continue
            earlier = [one for one in named or groups if one.start() < place] or named or groups
            if not earlier:
                people = search(
                    r"\b(?:people|passengers|men|women|children|workers|crew|riders|persons)\b",
                    maker.marked.text,
                    re.I,
                )
                if people or match["k"].lower() in ("each", "every"):
                    maker.crowds.append(Crowd(0, "", mark, True))
                continue
            group = earlier[-1]
            count = _number(maker, group["c"])
            if not _rides(maker.marked.text, group):
                maker.crowds.append(Crowd(count, group["n"].lower(), mark, True))
                if count <= 5 and search(
                    rf"{_JOINED}|\b(?:tow|pull|haul|draw)\w*\b|\bpulley", maker.marked.text, re.I
                ):
                    _tell_early(maker, match, group)
                continue
            _merge(maker, match, group, count)


def _tell_early(maker: Maker, said: Found, group: Found) -> None:
    """``... two trailers. Each trailer has a mass of 400 kg.``: the same as ``two trailers of mass 400 kg each``."""
    text = maker.marked.text
    start = text.find(said[0])
    if start < 0 or group.end() > start:
        return
    end = start + len(said[0])
    joint = search(r",? (?:and|while|whereas) $", text[:start], re.I)
    ends = text[end : end + 1] in tuple(".;?!") or not text[end:].strip()
    before = text[:start].rstrip()
    if not ends or not (joint or not before or before[-1] in ".;?!"):
        return
    if joint:
        maker.marked.put(joint.start(), end, " ")
    else:
        maker.marked.put(start, min(end + 1, len(text)), " ")
    maker.marked.put(
        group.end(),
        group.end() + 1,
        f" of mass {said['m']} each{text[group.end() : group.end() + 1]}",
    )


def _same_all_along(maker: Maker) -> None:
    """Somebody who gets in or out makes another load, so one sum is not enough."""
    if not any(crowd.done for crowd in maker.crowds):
        return
    changes = search(
        r"\b(?:leaves?|left|gets? (?:out|off|in|on)|got (?:out|off|in|on)|steps? (?:out|off|in|on)|exits?|enters?|"
        r"(?:is|are) (?:then |now )?(?:added|removed|unloaded|taken (?:off|out)|loaded on)|falls? off|joins? them)\b"
        r"(?! (?:side|hand|end))",
        maker.marked.text,
        re.I,
    )
    more = search(
        rf"\b(?:{_COUNT}|one|some|another|half) (?:more |of (?:them|the) )?[a-z<>\d]*",
        maker.marked.text,
        re.I,
    )
    if changes and more:
        raise Unread(
            f"The load changes here (“{changes[0]}”). Ask about one load at a time, with the number of people or "
            "things that are there then."
        )


def _not_added(maker: Maker) -> None:
    """Remember every other count, in case only one of the counted things is found in the end."""
    text = maker.marked.text
    if search(rf"{_WHOLE}|\bin all\b|\bbetween them\b", text, re.I):
        return
    for group in every(rf"{_COUNTED}(?P<p>)", text, re.I):
        count = _number(maker, group["c"])
        if count > 1 and _rides(text, group):
            maker.crowds.append(Crowd(count, group["n"].lower(), "", False))


def _merge(maker: Maker, said: Found, group: Found, count: int) -> None:
    """Give the counted ones their whole mass, and leave out the sentence that told the single one."""
    _is_count(maker, group["c"])
    mark = _sum(maker, said["m"], count, group["n"])
    noun = _one_of(group["n"])
    start = maker.marked.text.find(said[0])
    end = start + len(said[0])
    if tail := match_start(
        r" (?:each|apiece|per [a-z]+|on average)\b", maker.marked.text[end:], re.I
    ):
        end += tail.end()
    rest = maker.marked.text[end:]
    ends = not rest or rest.lstrip()[:1] in tuple(".;?!")
    before = maker.marked.text[:start].rstrip()
    whole = ends and (not before or before[-1] in ".;?!")
    article = "an" if noun[0] in "aeiou" else "a"
    named = f"{article} {noun} {'weighing' if mark[1] == 'F' else 'of mass'} {mark}"
    changes: list[tuple[int, int, str]] = [
        (group.start(), group.end(), named),
        (start, end + (rest.find(rest.lstrip()[:1]) + 1 if whole and rest.strip() else 0), " "),
    ]
    for a, b, new in sorted(changes, reverse=True):
        maker.marked.put(a, b, new)


# ----- Forces ----------------------------------------------------------------------------------------


def _several_pulls(maker: Maker) -> None:
    """``Six dogs each pull with 50 N``. Up to four pulls are drawn one by one, more are added up."""
    text = maker.marked.text
    stops = [0, *(m.end() for m in every(r"[.?!;](?=\s|$)", text)), len(text)]
    for start, end in reversed(list(zip(stops, stops[1:], strict=False))):
        sentence = text[start:end]
        forces = list(every(r"<F\d+>", sentence))
        shared = search(r"\b(?:each|every|apiece|all)\b", sentence, re.I)
        pulls = search(
            rf"\b(?:{_PUSH}|exert\w*|appl\w+|forces?|thrusts?|tensions?)\b", sentence, re.I
        )
        group = next(
            (one for one in every(_COUNTED, sentence, re.I) if _number(maker, one["c"]) > 1), None
        )
        away = 0
        if group is None and (
            one := search(
                r"\b(?:each|every)(?: (?:one|of them|of the)\b)? ?([a-z]+)", sentence, re.I
            )
        ):
            # "Ten students pull a bus. Each student pulls with 400 N."
            earlier = [g for g in every(_COUNTED, text[:start], re.I) if _number(maker, g["c"]) > 4]
            earlier = [
                g
                for g in earlier
                if _one_of(g["n"]) == _one_of(one[1])
                or match_start(rf"(?:{_PUSH}|exert\w*)$", one[1], re.I)
                and match_start(
                    rf" (?:[a-z]+ ){{0,2}}?(?:{_PUSH}|exert\w*)\b", text[g.end() :], re.I
                )
            ]
            if earlier:
                group, away = earlier[-1], start
        if group is None or len(forces) != 1 or not pulls or search(r"\bweigh", sentence, re.I):
            continue
        noun = group["n"].lower()
        if search(r"\b(?:resist|friction|drag\b|brak)", sentence, re.I) or match_start(
            _BEHIND, noun
        ):
            continue  # "a resistance of 200 N on each of the wagons": bodies, not pulls.
        count = _number(maker, group["c"])
        mark = forces[0][0]
        value = maker.found[int(mark[2:-1])].value
        if value is None or search(
            rf"{_WHOLE} (?:driving |forward )?(?:force|pull|push|thrust|tension)|<F\d+>{_TOGETHER}",
            sentence,
            re.I,
        ):
            continue
        _is_count(maker, group["c"])
        word = next((word for word, number in COUNTS.items() if number == count), "several")
        if count <= 4 or not shared or "°" in text or search(r"<A\d+>", text):
            if group["c"].startswith("<N"):
                maker.marked.put(
                    start - away + group.start("c"), start - away + group.end("c"), word
                )
            continue
        made = _sum(maker, mark, count, "pulls")
        maker.marked.put(start + forces[0].start(), start + forces[0].end(), made)
        maker.marked.put(start - away + group.start(), start - away + group.end(), "they")
        start = maker.marked.text.find(made)
        start = max((m.end() for m in every(r"[.?!;] ", maker.marked.text[:start])), default=0)
        sentence = maker.marked.text[start:]
        for each in reversed(list(every(r",? ?\b(?:each|apiece)\b", sentence.split(".")[0], re.I))):
            maker.marked.put(start + each.start(), start + each.end(), "")


# ----- The last look ------------------------------------------------------------------------------------


def left_alone(
    crowds: list[Crowd],
    things: list[Thing],
    quantity: Callable[[str], Quantity],
    g: float,
    *,
    failed: bool = False,
) -> str:
    """What to tell the reader about a count that was not taken into account, or nothing."""
    for crowd in crowds:
        if crowd.done:
            continue
        if not crowd.mark:
            alike = [t for t in things if t.noun == _one_of(crowd.noun) and t.mass is not None]
            weighed = sum(
                t.mass is not None
                and (t.noun == _one_of(crowd.noun) or not match_start(rf"{_CARRIER}$", t.noun))
                for t in things
            )
            if (
                len(alike) == 1
                and alike[0].mass is not None
                and not alike[0].mass.count
                and weighed < crowd.count
            ):
                return (
                    f"The question speaks of {crowd.count} {crowd.noun} and {alike[0].mass.shown}. Say whether "
                    "that is the mass of each one or of all of them together."
                )
            continue
        one = quantity(crowd.mark)
        size = (one.value or 0.0) / (g if one.kind == "F" else 1.0)
        same = sum(
            thing.mass is not None
            and thing.mass.value is not None
            and abs(thing.mass.value - size) <= 1e-4 * size
            for thing in things
        )
        if same >= (crowd.count or 2) or not same and not (failed and crowd.told and crowd.count):
            continue
        who = f"{crowd.count} {crowd.noun}" if crowd.count else "several"
        if not crowd.told:
            return (
                f"The question speaks of {who} and {one.shown}. Say whether that is the mass of each one "
                "or of all of them together."
            )
        if not crowd.count:
            return f"{one.shown} is the mass of each one, but the question does not say how many there are."
        whole = (
            f"{exact(float(f'{(one.value or 0.0) * crowd.count:.10g}'))} {one.shown.split()[-1]}"
        )
        return (
            f"{one.shown} is the mass of each of the {who}, and I could not tell how they are held together. "
            f"Give the total, {whole}, or say how they are joined."
        )
    return ""
