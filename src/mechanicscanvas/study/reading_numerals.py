"""Numbers that are written in words: "two hundred and fifty", "one and a half", "nought point two".

A number word that is only half understood gives another number without any sign of it ("two
hundred kilograms" would be 100 kg), so a phrase is always taken as a whole.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from mechanicscanvas.formatting import exact

from .words import COUNTS, NOUNS, STOP, UNIT, Marked, Unread, every, match_start

_ONES = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
}  # fmt: skip
_TEENS = {
    "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
}  # fmt: skip
_TENS = {
    "twenty": 20, "thirty": 30, "forty": 40, "fourty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
    "eighty": 80, "ninety": 90,
}  # fmt: skip
_NONE = {"zero": 0, "nought": 0, "naught": 0, "oh": 0}
_PARTS = {
    "half": 2, "halves": 2, "third": 3, "thirds": 3, "quarter": 4, "quarters": 4, "fifth": 5, "fifths": 5,
    "sixth": 6, "eighth": 8, "tenth": 10, "tenths": 10, "twentieth": 20, "hundredth": 100,
}  # fmt: skip
_BIG = {"thousand": 1000, "million": 1000000}
_WORD = "|".join(
    sorted(
        (*_ONES, *_TEENS, *_TENS, *_NONE, *_PARTS, *_BIG, "hundred", "dozen", "point"),
        key=len,
        reverse=True,
    )
)
#: Whatever could belong to a number in words.
_PHRASE = (
    rf"(?<![\w.<-])(?:(?:an?[ -]|\d+(?:\.\d+)? )?(?:{_WORD}))\b"
    rf"(?:(?:,?[ -]and[ -]an?[ -]|,?[ -]and[ -]|[ -]an? |(?<=thousand), (?=[a-z]+ hundred\b)|[ -])(?:{_WORD})\b)*"
)


@dataclass(frozen=True, slots=True)
class Said:
    """A number in words: where it stands, its value and how many words it has."""

    start: int
    end: int
    value: float
    words: int
    #: Only a part of something: half, a quarter, three quarters.
    part: bool = False
    dozen: bool = False


def _below_100(words: list[str], n: int) -> tuple[int, int] | None:
    if n < len(words) and words[n] in _TENS:
        if n + 1 < len(words) and words[n + 1] in _ONES:
            return _TENS[words[n]] + _ONES[words[n + 1]], n + 2
        return _TENS[words[n]], n + 1
    if n < len(words) and (words[n] in _ONES or words[n] in _TEENS):
        return (_ONES | _TEENS)[words[n]], n + 1
    return None


def _below_1000(words: list[str], n: int) -> tuple[float, int] | None:
    """``two hundred and five``, ``a hundred``, ``fifteen hundred``, ``3 hundred``."""
    first: tuple[float, int] | None = _below_100(words, n)
    if first is None and n < len(words) and (words[n] == "a" or words[n][0].isdigit()):
        first = (1.0 if words[n] == "a" else float(words[n]), n + 1)
        if first[1] >= len(words) or words[first[1]] not in ("hundred", *_BIG):
            return None
    if first is None and n < len(words) and words[n] == "hundred":
        first = (1.0, n)
    if first is None or first[1] >= len(words) or words[first[1]] != "hundred":
        return first
    value, at = first[0] * 100, first[1] + 1
    more = at + 1 if at < len(words) and words[at] == "and" else at
    rest = _below_100(words, more)
    if rest and not (rest[1] < len(words) and words[rest[1]] == "hundred"):
        return value + rest[0], rest[1]
    return value, at


def _whole(words: list[str], n: int) -> tuple[float, int] | None:
    found = _below_1000(words, n)
    if found is None:
        found = (1.0, n) if n < len(words) and words[n] in _BIG else None
    if found is None or found[1] >= len(words) or words[found[1]] not in _BIG:
        return found
    value, at = found[0] * _BIG[words[found[1]]], found[1] + 1
    more = at + 1 if at < len(words) and words[at] == "and" else at
    rest = _whole(words, more)
    if rest and rest[0] < value and words[more] not in ("a", *_PARTS):
        return value + rest[0], rest[1]
    return value, at


def _read(words: list[str], n: int) -> tuple[float, int, bool, bool] | None:
    """The value of the phrase that starts at word ``n``, where it ends, and what it is."""
    size = len(words)

    def at(k: int) -> str:
        return words[k] if k < size else ""

    # Half, a half, one half, a quarter, three quarters.
    if at(n) in ("half", "quarter"):
        if at(n) == "half" and at(n + 1) == "a" and at(n + 2) == "dozen":
            return 6.0, n + 3, False, True
        return 1 / _PARTS[at(n)], n + 1, True, False
    if at(n) in ("a", "one") and at(n + 1) in _PARTS and at(n + 1)[-1] != "s":
        return 1 / _PARTS[at(n + 1)], n + 2, True, False
    if at(n) in _ONES and at(n + 1) in ("thirds", "quarters", "fifths", "tenths", "halves"):
        return _ONES[at(n)] / _PARTS[at(n + 1)], n + 2, True, False
    # Nought point two five.
    whole = (0.0, n + 1) if at(n) in _NONE else (0.0, n) if at(n) == "point" else _whole(words, n)
    if at(n) == "a" and at(n + 1) == "dozen":
        return 12.0, n + 2, False, True
    if whole is None:
        return None
    value, end = whole
    if at(end) == "dozen":
        return value * 12, end + 1, False, True
    if at(end) == "point":
        digits, k = "", end + 1
        while at(k) in _ONES or at(k) in _NONE:
            digits += str((_ONES | _NONE)[at(k)])
            k += 1
        if not digits and (more := _below_100(words, k)):
            digits, k = str(more[0]), more[1]  # "nought point fifteen"
        return (float(f"{value:.0f}.{digits}"), k, False, False) if digits else None
    if at(n) in _NONE:
        return 0.0, n + 1, False, False
    # One and a half, two and three quarters.
    if at(end) == "and":
        if at(end + 1) == "a" and at(end + 2) in ("half", "quarter", "third"):
            value, end = value + 1 / _PARTS[at(end + 2)], end + 3
            if at(end) in _BIG:  # Two and a half thousand.
                return value * _BIG[at(end)], end + 1, False, False
            return value, end, False, False
        if at(end + 1) in _ONES and at(end + 2) in ("quarters", "thirds"):
            return value + _ONES[at(end + 1)] / _PARTS[at(end + 2)], end + 3, False, False
    return value, end, False, False


def spoken(text: str) -> list[Said]:
    """Every number in words, each phrase once and as long as it goes."""
    found: list[Said] = []
    for match in every(_PHRASE, text, re.I):
        pieces = list(every(r"\d+(?:\.\d+)?|[A-Za-z]+", match[0]))
        words = ["a" if piece[0].lower() == "an" else piece[0].lower() for piece in pieces]
        n = 0
        while n < len(words):
            read = _read(words, n)
            if read is None:
                n += 1
                continue
            value, end, part, dozen = read
            found.append(
                Said(
                    match.start() + pieces[n].start(),
                    match.start() + pieces[end - 1].end(),
                    float(f"{value:.12g}"),
                    end - n,
                    part,
                    dozen,
                )
            )
            n = end
    return found


_UNIT = rf"(?:(?:degrees?|degs?)\b|(?:{UNIT})(?![A-Za-z²/^]))"
#: What is counted to time a swing: "ten complete oscillations", "it bounces eight times in 5 s".
_WAVES = (
    r" (?:(?:[a-z]+ ){0,2}(?:oscillations|swings|vibrations|cycles|bounces|periods)\b|"
    r"times\b(?! (?:the|its|as|that|more|larger|greater|bigger|heavier|his|her|their)\b))"
)
_BETWEEN = r"(?: ?, ?(?:and |or )?| and | or | to |-to-)"


def in_digits(marked: Marked) -> None:
    """Write numbers in words with digits, wherever they are the value of something."""
    text = marked.text
    said = spoken(text)
    changes: list[tuple[int, int, str]] = []
    valued = len(text) + 1  # Where the next number starts, if that one has a unit.
    for number in reversed(said):
        behind = text[number.end :]
        unit = match_start(
            rf"(?: of (?:an? |one )?| an? |[ -]){_UNIT}" if number.part else rf"[ -]?{_UNIT}",
            behind,
        )
        listed = valued <= len(text) and re.fullmatch(_BETWEEN, text[number.end : valued])
        phrase = text[number.start : number.end]
        if unit:
            _one_way(text, number, unit.end())
        plain = phrase.lower() in ("one", *_NONE) or (
            phrase.lower() in COUNTS and not match_start(_WAVES, behind, re.I)
        )
        if not unit and not listed and (number.part or number.dozen or plain):
            continue
        end = number.end
        after = ""
        if unit:
            measure = unit[0]
            where = search_unit(measure)
            end += where
            if match_start(r"deg", measure[where:], re.I):
                end = number.end + unit.end()
                after = "°"
            else:
                after = " "
            valued = number.start
        elif listed:
            valued = number.start
        article = ""
        if match_start(r"an? ", phrase, re.I) and unit:
            rest = text[number.end + unit.end() :]
            if match_start(rf" (?!{STOP}\b)[a-z]", rest):
                article = "a "
        changes.append((number.start, end, f"{article}{exact(number.value)}{after}"))
    for start, end, new in changes:
        marked.put(start, end, new)


def search_unit(measure: str) -> int:
    """Where the unit itself starts in " of a kilogram"."""
    lead = match_start(r"(?: of (?:an? |one )?| an? |[ -])?", measure)
    return lead.end() if lead else 0


def _one_way(text: str, number: Said, stop: int) -> None:
    """``Two hundred-kilogram crates`` are two of 100 kg or some of 200 kg: nobody can tell."""
    phrase = text[number.start : number.end]
    if (
        number.words > 1
        and " " in phrase
        and text[number.end : number.end + 1] == "-"
        and not match_start(r"an? ", phrase, re.I)
        and match_start(rf" (?:[a-z]+ ){{0,2}}{NOUNS}\b", text[number.end + stop :], re.I)
    ):
        raise Unread(
            f"“{text[number.start : number.end + stop].strip()}” can be read in two ways. Write the "
            "numbers in digits."
        )
