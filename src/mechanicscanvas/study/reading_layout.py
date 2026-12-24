"""The layout of a pasted question: its paragraphs, bullet points and numbered parts.

Exercise sheets label their parts in many ways: ``(a)``, ``b.``, ``ii.``, ``1)``, ``Part A:``, a
bullet, or just one line for each thing to find. All of them become ``(a) ``, ``(b) `` here, so
that the rest of the reader has only one form to deal with.
"""

from __future__ import annotations

from .words import Found, Marked, every, listed, match_start, search

_LETTERS = "abcdefgh"
_ROMAN = ("i", "ii", "iii", "iv", "v", "vi", "vii")
#: Where a label may stand: at the start of a line or after the end of a sentence.
_LINE = r"(?:^|(?<=\n))[ \t]*"
_AFTER = r"(?:^|(?<=\n)|(?<=[.?!:;] )|(?<=[.?!:;]))[ \t]*"
#: The ways of labelling, each with its label as the only group. The first that fits is used.
_STYLES = (
    rf"{_AFTER}\(?[Pp](?:art|ART) ?\(?([A-Ha-h]|[1-7]|[ivIV]{{1,3}})\)?\s?[:.)–—-]?(?=\s)[ \t]*",
    r"(?<![\w(])\(?([a-h])\)[ \t]*",
    rf"{_LINE}\(?([A-H])\)[ \t]*",
    rf"{_LINE}([A-Ha-h])[.:](?=\s)[ \t]*",
    rf"{_AFTER}([a-h])[.:](?=\s)[ \t]*",
    r"(?<![\w(])\(?(i{1,3}|iv|vi{0,2})\)[ \t]*",
    rf"{_AFTER}(i{{1,3}}|iv|vi{{0,2}})[.:](?=\s)[ \t]*",
    rf"{_LINE}\(?([1-7])\)[ \t]*",
    rf"{_LINE}([1-7])[.:](?=\s)[ \t]*",
    r"(?<![\w(])\(([1-7])\)[ \t]*",
    rf"{_AFTER}([1-7])\)[ \t]*",
    rf"{_AFTER}([1-7])\.(?=\s)[ \t]*(?=[A-Z])",
    rf"{_LINE}[Qq]([1-7])\s?[.:)]?(?=\s)[ \t]*",
)
_BULLET = rf"{_LINE}(?:[•▪‣◦●○∙·*]|[-–—](?=\s)|->|→)[ \t]*"
_ASKING = (
    r"\b(?:find|calculate|determine|work out|compute|obtain|derive|evaluate|state|estimate|"
    r"deduce|write down|what (?:is|are)|show|give|expressions? for)\b"
)


def _order(label: str) -> int:
    """The place of a label in its list, from 0."""
    small = label.lower()
    if small.isdigit():
        return int(small) - 1
    if small in _ROMAN:
        return _ROMAN.index(small)
    return _LETTERS.index(small) if small in _LETTERS else -1


def mark_lists(marked: Marked) -> dict[str, str]:
    """Write every label as ``(a) ``. Returns the labels as they were: ``{"a": "1"}``."""
    marked.sub(r"\r\n?", "\n")
    shown: dict[str, str] = {}
    for style in _STYLES:
        found: list[Found] = []
        for match in every(style, marked.text):
            # Only a list that counts up from the first label is one.
            if _order(match[1]) == len(found):
                found.append(match)
        if style.startswith(r"(?<![\w(])\(?(") and found:
            # "(a)" and "(i)" are read as they are, even inside each other.
            marked.sub(
                r"(?<![\w(])(?<!\d )\(?([a-h]|i{1,3}|iv|vi{0,2})\)[ \t]*",
                lambda m: (
                    f"({m[1]}) " if m[0].count("(") == m[0].count(")") or m[0][0] != "(" else None
                ),
            )
            break
        if len(found) < 2:
            continue
        for match in reversed(found):
            letter = _LETTERS[_order(match[1])]
            shown[letter] = match[1]
            _put(marked, match.start(), match.end(), letter)
        break
    else:
        _unlabelled(marked)
    _paragraphs(marked)
    return shown


def _put(marked: Marked, start: int, end: int, letter: str) -> None:
    before = marked.text[:start].rstrip()
    stop = "" if not before or before[-1] in ".?!:;,(" or _joined(before) else "."
    marked.put(start, end, f"{stop} ({letter}) ")


def _joined(before: str) -> bool:
    """Whether the sentence runs on: "Find (1) the tension and (2) the acceleration"."""
    return bool(
        search(rf"(?:{_ASKING}|\b(?:and|or|for|the|of|when|if|is|are|by))$", before.lower())
    )


def _unlabelled(marked: Marked) -> None:
    """Bullets, or bare lines after "Find:"."""
    text = marked.text
    bullets = list(every(_BULLET, text))
    if len(bullets) >= 2:
        for n, match in reversed(list(enumerate(bullets[: len(_LETTERS)]))):
            _put(marked, match.start(), match.end(), _LETTERS[n])
        return
    lines = list(every(r"[^\n]+", text))
    for n, line in enumerate(lines):
        if not (line[0].rstrip().endswith(":") and search(_ASKING, line[0].lower())):
            continue
        items = [m for m in lines[n + 1 :] if m[0].strip()]
        if len(items) < 2 or any(
            len(m[0]) > 110 or not match_start(r"\s*(?:the|an?|its|how|what|[a-z])\b", m[0].lower())
            for m in items
        ):
            continue
        for k, match in reversed(list(enumerate(items[: len(_LETTERS)]))):
            _put(marked, match.start(), match.start(), _LETTERS[k])
        return


def _paragraphs(marked: Marked) -> None:
    """A blank line ends a sentence even when its full stop was forgotten."""
    marked.sub(r"(?<=[A-Za-z0-9)²])[ \t]*\n\s*\n\s*(?=[A-Z(])", ". ")
    if len(listed(r"\n", marked.text)) > 40:
        return
    # A line that asks on its own: "Find a" above "Find T".
    marked.sub(
        r"(?<=[A-Za-z0-9)²])[ \t]*\n\s*(?=(?:Find|Calculate|Determine|What|How|Show|Work out|Hence|"
        r"State|Take|Use|Assume|Ignore|Neglect|Give|Draw)\b)",
        ". ",
    )
