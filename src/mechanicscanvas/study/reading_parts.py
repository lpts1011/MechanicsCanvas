"""The parts of a question, and values that change from one part to the next."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .reading_requests import CUE, QuestionError, asks_in
from .reading_scene import REMOVED, STEADY
from .words import STRING, Quantity, Words, cut, every, listed, match_start, search, sentences, swap

# ----- Parts ------------------------------------------------------------------------------------------

_LABEL = re.compile(
    r"(?:(?<=[\s.?!:;])|^)(?:part )?\(?((?<=\()(?:[a-h]|i{1,3}|iv|vi?)|[a-h](?=\)))\)[.:]? ?"
)
CHANGE = (
    r"\b(?:increas\w+|decreas\w+|reduc\w+|chang\w+|rais\w+|lower(?:s|ed)|replac\w+|now|"
    r"instead|repeat|becomes|adjusted|doubled|halved|tripled|were)\b"
)
#: "The 2 kg block is replaced by one of 4 kg": another body in the place of the first.
EXCHANGED = (
    r"<B(\d)>,? (?:is |was |has been |were |now |then |being )*(?:replaced|exchanged|swapped|substituted)"
    r"(?: [a-z]+){0,3} <B(\d)>|"
    r"<B(\d)>[^.<]{0,24} (?:instead|in place) of <B(\d)>"
)
#: "An extra 1 kg is added to B".
ADDED = (
    r"(?:an? )?\b(?:extra|further|additional|another|second) <B(\d)>,? (?:(?:is|are|was) )?(?:then |now )?"
    r"(?:added|placed|put|attached|hung|loaded|fixed)(?: [a-z]+){0,4}? <B(\d)>|"
    r"\b(?:adds?|adding|puts?|places?|placing) (?:an? )?(?:extra |further |additional |another )?<B(\d)>"
    r"(?: [a-z]+){0,4}? <B(\d)>"
)
#: "The mass is doubled": a change without a new number.
FACTORS = {"halved": 0.5, "doubled": 2.0, "trebled": 3.0, "tripled": 3.0, "quadrupled": 4.0}
SCALED = rf"\b(?:{'|'.join(FACTORS)})\b"
_LATER = (
    r"^(?:repeat|later|now|then|instead|next|suppose|subsequently|afterwards|the (?:force|"
    r"push|pull|surface|worker|string|rope)[^.]{0,30} (?:is|are) (?:now|then|"
)
_LATER += (
    r"increased|reduced|removed|doubled|changed))\b|\bnow\b|\bis then\b|\bthen "
    r"(?:pulled|pushed|raised|used|applied|attached|moves)\b|"
    r"\bthen\b(?! (?:find|calculate|determine|work|use|state|hence|show|what|how|write|prove|the ))"
)


@dataclass(slots=True)
class Part:
    label: str
    text: str


def split_parts(text: str) -> tuple[str, list[Part]]:
    """The common start of a question and its parts, labelled or not."""
    found = list(_LABEL.finditer(text))
    labels = [match[1] for match in found]
    if found and labels[0] in ("a", "i"):
        stem = text[: found[0].start()].strip()
        parts = []
        for match, following in zip(found, [*found[1:], None], strict=True):
            body = text[match.end() : following.start() if following else len(text)].strip()
            pieces = _pieces(body) if body else []
            if len(pieces) > 1 and all(has_request(" ".join(piece)) for piece in pieces):
                # "(a) ... find the force. The force is now 20 N. Find ...": two in one label.
                parts += [
                    Part(match[1] if n == 0 else f"{match[1]}{n + 1}", " ".join(piece))
                    for n, piece in enumerate(pieces)
                ]
            elif body:
                parts.append(Part(match[1], body))
        stem = _requests_without_verb(stem, parts)
        if parts:
            return stem, parts
    pieces = _pieces(text)
    if len(pieces) == 1:
        return "", [Part("", text)]
    first = pieces[0]
    stem_part = [s for s in first if not CUE.search(s)]
    asks = [s for s in first if CUE.search(s)]
    parts = [Part("1", " ".join(asks))]
    parts += [Part(str(n), " ".join(piece)) for n, piece in enumerate(pieces[1:], start=2)]
    return " ".join(stem_part), parts


def _pieces(text: str) -> list[list[str]]:
    """``Find ... Later ... State ...``: a new situation after a request is a new piece."""
    pieces: list[list[str]] = [[]]
    asked = False
    for start, end in sentences(text):
        sentence = text[start:end].strip()
        request = CUE.search(sentence) is not None
        when = (
            search(
                rf"\b(?:when|if|once|while|for <B\d> to|to give)\b[^.]*(?:{STEADY}|<C\d+>)",
                sentence,
            )
            if request
            else None
        )
        changed = search(CHANGE, sentence) and search(rf"<[MFAK]\d+>|{SCALED}", sentence)
        changed = changed or search(EXCHANGED, sentence) or search(ADDED, sentence)
        # What hangs from a spring is exchanged, or gets company.
        changed = changed or (
            search(r"\bspring\b", text)
            and search(r"<[BL]\d+>", sentence)
            and search(
                r"\b(?:add\w*|replac\w+|removed|taken off|swapped|further|instead)\b", sentence
            )
        )
        if asked and (search(_LATER, sentence) or when or changed or search(REMOVED, sentence)):
            pieces.append([])
            asked = False
        asked = asked or request
        pieces[-1].append(sentence)
    return pieces


def has_request(text: str) -> bool:
    """Whether any sentence of the text asks for something."""
    return any(CUE.search(text[start:end].strip()) for start, end in sentences(text))


def _requests_without_verb(stem: str, parts: list[Part]) -> str:
    """``Calculate: (a) the acceleration (b) the tension``: every part gets its own verb."""
    last = sentences(stem)[-1][0] if stem else 0
    last += len(stem[last:]) - len(stem[last:].lstrip())
    tail = stem[last:]
    cue = CUE.search(tail)
    leads = cue is None or not asks_in(tail[cue.start() :])
    for part in parts:
        part.text = swap(r"\s?= ?\?", ".", part.text)
        part.text = swap(r"(?:,? and|,|;)$", "", part.text)
        if part.text[-1:] not in tuple(".?!"):
            part.text += "."
        if leads and not has_request(part.text) and asks_in(f"find {part.text}"):
            part.text = f"find {part.text}"
    if cue is None or not leads or search(r"\b(?:if|when|whether)\b", tail[cue.start() :]):
        return stem
    # "Derive expressions, in terms of m and g, for": only the letters matter for the parts.
    terms = search(r"\bin terms of [^.]*?(?=,? (?:for|the|an?)\b|[.:]?$)", tail[cue.start() :])
    said = f"{stem[: last + cue.start()].strip()}{' ' + terms[0] + '.' if terms else ''}"
    return said.strip()


def changed_text(words: Words, stem: str, part: str) -> tuple[str, str] | None:
    """Put a changed value into the common text: ``(b) The push is increased to 100 N``."""
    if not search(CHANGE, part) and (
        not search(r"\b(?:smooth|frictionless|no friction)\b", part) or not search(r"<K\d+>", stem)
    ):
        return None
    if search(SCALED, part):
        return _scaled(words, stem, part)
    if search(
        r"\b(?:smooth|frictionless|no friction|friction is (?:removed|negligible))\b", part
    ) and search(r"<K\d+>|rough", stem):
        kept = [stem[a:b] for a, b in sentences(stem) if not search(r"<K\d+>", stem[a:b])]
        return swap(r"\brough\b", "smooth", " ".join(kept)) + " the surface is smooth.", part
    text = stem
    rest = part
    done = False
    for mark in dict.fromkeys(listed(r"<[MFAK]\d+>", part)):
        new = words.quantity(mark)
        if new.value is None or mark in stem:
            continue
        old = [
            m
            for m in dict.fromkeys(listed(rf"<{mark[1]}\d+>", stem))
            if words.quantity(m).value is not None and words.quantity(m).side == new.side
        ]
        if mark[1] == "M":
            old = _replaced_mass(words, part, mark)
        elif mark[1] == "F" and len(old) > 1:
            about = search(
                r"\b(push|pull|force|tension|resist\w*|friction|brak\w*)\b[^<]{0,40}" + mark, part
            )
            word = about[1][:5] if about else ""
            old = [m for m in old if word and search(rf"\b{word}\w*\b[^<]{{0,30}}{m}", stem)]
        elif mark[1] == "A" and len(old) > 1:
            old = []
        if not old and mark[1] in "FAK":
            done = True  # The value is new, and replaces the one that was asked for before.
            continue
        if mark[1] == "F" and len(old) == 1 and _resists(text, old[0]) != _resists(part, mark):
            # A new pull does not replace the resistance that is known.
            done = True
            continue
        if len(old) != 1:
            return None
        text = text.replace(old[0], mark)
        rest = rest.replace(mark, "", 1)
        done = True
    return (text, rest) if done else None


def _scaled(words: Words, stem: str, part: str) -> tuple[str, str] | None:
    """``If the resistance were halved``: the value of the common text times a factor."""
    match = search(
        rf"\b(mass|weight|force|push|pull|thrust|tension|resist\w*|friction\w*|drag|coefficient|angle)\b"
        rf"[^.<]{{0,40}}?\b({'|'.join(FACTORS)})\b",
        part,
    )
    if match is None:
        return None
    word, factor = match[1], FACTORS[match[2]]
    if search(r"\b(?:resist|friction|drag)\w*[^.<]{0,12}$", part[: match.start(2)]):
        word = "resist"
    kind = {"mass": "M", "weight": "M", "coefficient": "K", "angle": "A"}.get(word, "F")
    holds = search(r"resist|friction|drag", word) is not None
    marks = [
        mark
        for mark in dict.fromkeys(listed(rf"<{kind}\d+>", stem))
        if words.quantity(mark).value is not None and (kind != "F" or _resists(stem, mark) == holds)
    ]
    things = [thing for thing in words.things if thing.mass is not None]
    if kind == "M" and len(things) == 1 and things[0].mass is not None:
        marks = [f"<M{words.quantities.index(things[0].mass)}>"]
    if len(marks) != 1 or kind == "M":
        raise QuestionError(
            f"Something is {match[2]} in one part. Write its new value there, such as F = 20 N."
        )
    old = words.quantity(marks[0])
    value = float(f"{(old.value or 0.0) * factor:.10g}")
    words.quantities.append(
        Quantity(old.kind, value, old.start, old.end, side=old.side, use="changed value")
    )
    return stem.replace(marks[0], f"<{kind}{len(words.quantities) - 1}>"), part


def _resists(text: str, mark: str) -> bool:
    """Whether a force of the text is one that holds back."""
    start = text.find(mark)
    before = text[max(text.rfind(end, 0, start) for end in ".;?!,") + 1 : start]
    words = listed(r"\b(resist|friction|drag|brak|push|pull|force|tension|tow|driv)", before)
    held = [n for n, word in enumerate(words) if word in ("resist", "friction", "drag", "brak")]
    acts = [n for n, word in enumerate(words) if word in ("push", "pull", "tension", "tow", "driv")]
    return bool(held) and (not acts or held[-1] > acts[-1])


def force_moved(stem: str, part: str) -> tuple[str, str] | None:
    """``... if the force is applied to the 5 kg block instead``: the same force on another block."""
    new = search(
        r"\b(?:force|push|pull|<F\d+>)(?: [a-z]+){0,3} (?:applied to|acts on|acting on|exerted on|on|"
        r"to) (<B\d>)|\b(?:push|pull)\w*(?: (?!on\b)[a-z]+,?){0,6} (?:on )?(<B\d>)",
        part,
    )
    if new is None or not search(r"\b(?:instead|now|opposite|other)\b", part):
        return None
    forces = set(listed(r"<F\d+>", stem))
    old = list(
        every(
            r"\b(?:applied to|acts on|acting on|exerted on|pushes|pulls|push on|pull on) (<B\d>)",
            stem,
        )
    )
    target = new[1] or new[2]
    if len(forces) != 1 or len({match[1] for match in old}) != 1 or old[0][1] == target:
        return None
    place = old[-1]
    moved = stem[: place.start(1)] + target + stem[place.end(1) :]
    # "... pushes A towards B" becomes "pushes B".
    moved = swap(rf"({target})(?:,? (?:towards|against|into) <B\d>)", r"\1", moved)
    rest = part[: new.start()] + "it" + part[new.end() :]
    return moved, swap(r" (?:if|when) it\b[^.?]*", "", rest)


def letters_settled(words: Words, stem: str, part: str) -> tuple[str, str]:
    """``(b) Now suppose F = 20 N``: from here on the letter has this value."""
    for match in every(r"(<F\d+>) = (<F\d+>)", part):
        letter, value = match[1], match[2]
        if words.quantity(letter).value is None or words.quantity(letter).letter:
            stem = stem.replace(letter, value)
            part = part.replace(f"{letter} = {value}", f"the force is {value}").replace(
                letter, value
            )
    return stem, part


def _replaced_mass(words: Words, part: str, mark: str) -> list[str]:
    """Which mass is replaced: ``the 3 kg block is replaced by one of 7 kg``."""
    match = search(
        r"<B(\d)>[^.]{0,40}(?:replaced|changed|increased|reduced|becomes)[^.]*" + mark, part
    )
    if match and int(match[1]) < len(words.things):
        thing = words.things[int(match[1])]
        if thing.mass is not None:
            return [f"<M{words.quantities.index(thing.mass)}>"]
    return []


def without_chatter(text: str) -> str:
    """Drop phrases that only say what is left out."""
    out = (
        r"\b(?:and )?(?:ignor\w+|neglect\w*|disregard\w+|assum\w+ no|there is no|you may "
        r"ignore|you can ignore)(?: any| all| the| other)*"
        r"(?: effects? (?:of|due to))?(?: any| the)? ?(?:air |wind |other |external "
        r")?(?:resistances?|drag)(?: forces?)?(?: to motion)?(?: due to air)?"
        r",? (?:and|or) (?:the )?(?:mass|weight)(?:es|s)? of (?:the |any )?(?:[a-z]+ ){0,2}?"
        r"(?:springs?|ropes?|strings?|cords?|cables?|pulleys?|threads?|chains?|rods?)\b",
        r"\b(?:ignor\w+|neglect\w*|disregard\w+) (?:the |any )?(?:mass|weight)(?:es|s)? of (?:the |any )?"
        r"(?:[a-z]+ ){0,2}?(?:springs?|ropes?|strings?|cords?|cables?|pulleys?|threads?|chains?|rods?)\b",
        r"\b(?:and )?(?:ignor\w+|neglect\w*|disregard\w+|assum\w+ no|there is no|you may "
        r"ignore|you can ignore)(?: any| all| the| other)*"
        r"(?: effects? (?:of|due to))?(?: any| the)? ?(?:air |wind |other |external "
        r")?(?:resistances?|drag)(?: forces?)?(?: to motion)?(?: due to air)?",
        r"\b(?:the |all |any |other )*(?:air |wind )?(?:resistances?|drag)(?: forces?)?(?: to motion)?"
        r"(?: (?:can|may|should|could|is to|are to) be| is| are)? ?(?:negligible|ignored|neglected)",
        r"\b(?:the |any )?(?:buoyan\w+|upthrust)(?: force)?(?: of (?:the )?[a-z]+)? (?:can|may|should|"
        r"is|to) (?:be )?"
        r"(?:negligible|ignored|neglected)",
        r"\b(?:ignor\w+|neglect\w*)(?: any| the)? (?:buoyan\w+|upthrust)(?: force)?",
        r"\bwithout (?:any )?air resistance",
        r"\bin the absence of air resistance",
        r"\b(?:by )?(?:modell?ing|treating|considering|regarding) [^.,]{0,60}?\bas (?:an? )?"
        r"(?:particles?|point mass(?:es)?|constant|smooth pulley)?,?",
        r"\(?\blet [^.]{0,40} be the (?:tension|acceleration|normal|reaction|contact|force in)"
        r"[^.()]*\.?\)?\.?",
        r"\b(?:the [a-z<>\d* ]{1,30}|it) (?:may|can|should|is to) be modelled as (?:an? "
        r")?particles?\b",
    )
    for pattern in out:
        text = swap(pattern, " ", text)
    # "... can be ignored, and so can the friction between the block and the table."
    text = swap(
        r"((?:(?:can|may|is to|should) be (?:ignored|neglected|disregarded)|is negligible),? and) so (?:can|may|is) "
        r"((?:the |any )?friction [^.;]*)",
        r"\1 \2 is negligible",
        text,
    )
    # Friction in the pulley says nothing about the table.
    text = swap(
        r"\b(?:and )?(?:ignor\w+|neglect\w*|disregard\w+) (?:the |any |all )?friction (?:in|at|of|on) the pulleys?\b|"
        r"\b(?:the |any )?friction (?:in|at|of|on) the pulleys? (?:(?:can|may|is to|should) be|is|being) "
        r"(?:ignored|neglected|negligible|disregarded)",
        " ",
        text,
    )
    gone = r"(?:disregarded|discounted|omitted|overlooked|left out|not present|not (?:to be )?considered)"
    text = swap(rf"(\bfriction\b[^.<;]{{0,60}}\b(?:is|are|be) ){gone}\b", r"\1negligible", text)
    text = _landing(text)
    text = _size_of(text)
    if not has_request(text):
        text = _bare_requests(text)
    # "It does not tip over" only says that this is no question about toppling.
    text = swap(
        r",? ?(?:\b(?:and|but|you may|we|please) )*(?:\bassum\w+(?: that)? |\bsuppos\w+(?: that)? )?"
        r"(?:(?:<B[\d*]>|it|which|that|they|there) )?(?:(?:does|do|will|did|is|are|can) not|without|never|is no)"
        r"(?: danger of| risk of)?(?: ever)? (?:tip\w*|toppl\w*|tilt\w*|turn\w*|fall\w*(?= over)|overturn\w*)"
        r"(?: over| up)?\b(?: or (?:toppl\w*|tip\w*|tilt\w*|turn\w*)(?: over)?)?",
        "",
        text,
    )
    text = swap(r"(?<=[.?!;]) *[.;,]|^ *[.,;]", "", text)
    # Greetings and thanks: sentences without any quantity or body that ask for help.
    chatty = r"\b(?:help|thanks|thank you|homework|hello|hi|stuck|confused|sorry|urgent)\b"
    for start, end in reversed(sentences(text)):
        if "<" not in text[start:end] and search(chatty, text[start:end]):
            text = text[:start] + text[end:]
    text = swap(r"\bhorizontal plane\b", "horizontal surface", text)
    text = swap(r"\bvertical plane\b", "vertical section", text)
    return swap(r" {2,}", " ", text)


def _landing(text: str) -> str:
    """``It does not rebound``, ``the string goes slack``: what every body that lands does here."""
    text = swap(
        r",? ?(?:\b(?:and|but|where|assum\w+(?: that)?) )?(?:(?:<B[\d*?]>|it|which|that|there) )?"
        r"\b(?:(?:does|do|did|will|is|are) (?:not|n't|no)|without|never|with no|no)(?: any| to)? "
        r"(?:re)?bound(?:s|ing)?\b(?: (?:from|off|when|on|after)[^.,;]*)?|"
        r",? ?(?:\b(?:and|but|where|assum\w+(?: that)?) )?(?:(?:<B[\d*?]>|it|which|that|there) )?"
        r"\b(?:(?:does|do|did|will) not|without|never|with no|no)(?: any)? bounc(?:e|es|ing)\b"
        r"(?: (?:from|off|when|on|after|back|up)[^.,;]*)?",
        "",
        text,
    )
    if search(
        r"\b(?:strik|hit|reach|land|touch)\w*\b[^.]*\b(?:ground|floor|table|surface)\b|\bland(?:s|ed|ing)?\b",
        text,
    ):
        text = swap(
            rf"(?:,? (?:and|so|so that|at which point|whereupon) )?\b(?:the )?{STRING} (?:then |now |immediately )*"
            r"(?:goes|becomes|is|gets|will go|will become) slack\b,?(?: and\b)?",
            " ",
            text,
        )
        text = swap(
            r"(?:<B[\d*]>|\bit|\band) (?:then )?(?:stays|remains|comes to rest|stops|"
            r"rests) (?:at rest )?(?:there|on the "
            r"(?:ground|floor))(?: (?:after|once|when|from)[^.,;]*)?",
            " ",
            text,
        )
    text = swap(r"[ ,]+(?=[.;?!])| +(?=,)", "", text)
    return swap(r"(?<=[.?!;]) *[.;,]", "", text)


def _size_of(text: str) -> str:
    """``A third force balances them. Find its size.``"""
    match = search(
        r"\b(?:its|the) (?:size|magnitude|value)\b(?=[.,;?]|$| and\b(?! direction of))", text
    )
    if match is None:
        return text
    names = listed(
        r"\b((?:third|fourth|unknown|frictional|contact|normal|resultant|net|friction) force|resultant|"
        r"tension|acceleration|reaction|deceleration|force <F\d+>)\b",
        text[: match.start()],
    )
    if not names:
        return text
    return f"{text[: match.start()]}the magnitude of the {names[-1]}{text[match.end() :]}"


def _bare_requests(text: str) -> str:
    """``The force of the floor on Karim?``, ``The tension is required``: requests without a verb."""
    what = (
        r"(?:force|tension|reading|reaction|acceleration|deceleration|push|pull|thrust|speed|distance|time|mass|"
        r"coefficient|angle|weight|friction|height|resistance|extension|stiffness|resultant)"
    )
    made = []
    done = False
    for start, end in sentences(text):
        said = text[start:end].strip()
        wanted = search(
            rf"^(?P<w>(?:the |its |his |her )?(?:[a-z-]+ ){{0,4}}?{what}s?\b.*?) (?:is|"
            rf"are) (?:needed|wanted|required|"
            r"sought|asked for|asked|to be (?:found|calculated|determined|"
            r"worked out))(?P<r>[^a-z].*|(?: (?:if|when|while) .*)?)$",
            said,
        ) or search(
            r"^(?:i|we) (?:need|want|am looking for|are looking for|would like|have)(?: to (?:know|find|get))? "
            r"(?P<w>the .*?)(?P<r>[.?!]?)$",
            said,
        )
        named = match_start(
            rf"(?:and )?(?:the |its |his |her |magnitude of |size of )*(?:[a-z-]+ ){{0,2}}?{what}s?\b",
            said,
        )
        verb = search(
            r"\b(?:is|are|was|has|have|acts?|pulls?|pushes|gives?|makes?|does|moves?|causes?|keeps?|increases?)\b",
            cut(r"\b(?:when|if|while|as|that|which|needed|required)\b|,", said)[0],
        )
        if wanted:
            said, done = f"find {wanted['w']}{wanted['r'] or '.'}", True
        elif named and (verb is None or said.endswith("?")) and asks_in(f"find {said}"):
            said, done = f"find {said}", True
        made.append(said)
    return " ".join(made) if done else text


def first_and_then(text: str) -> tuple[str, list[Part]]:
    """``applied first to A..., and then instead to B``: two problems in one sentence."""
    match = search(
        r"applied first to (<B\d>)([^.]*?),? and then (?:instead )?(?:applied )?to "
        r"(<B\d>)([^.]*)\.",
        text,
    )
    if match is None:
        raise QuestionError(
            "Two situations are described at once. Ask about one of them at a time."
        )
    stem, tail = text[: match.start()], text[match.end() :]
    return "", [
        Part("1", f"{stem}applied to {match[1]}{match[2]}. {tail}"),
        Part("2", f"{stem}applied to {match[3]}. {tail}"),
    ]
