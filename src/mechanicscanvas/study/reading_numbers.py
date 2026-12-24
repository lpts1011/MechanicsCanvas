"""The first steps of reading a question: signs, spelling, quantities, letters and weights."""

from __future__ import annotations

import re

from mechanicscanvas.formatting import exact

from .reading_counts import add_up
from .reading_numerals import in_digits
from .words import (
    ADJ,
    IMPERIAL,
    NOUN,
    NOUNS,
    NUM,
    STRING,
    UNIT,
    UNITS,
    Crowd,
    Marked,
    Quantity,
    Unread,
    every,
    listed,
    match_start,
    respell,
    search,
    sentences,
    swap,
)

_CHARACTERS = str.maketrans(
    {
        "，": ",",
        "；": ";",
        "：": ":",
        "（": "(",
        "）": ")",
        "＝": "=",
        "µ": "μ",
        "º": "°",
        "˚": "°",
        "∘": "°",
        "Θ": "θ",
        "ϑ": "θ",
        "ϕ": "φ",
        "−": "-",
        "‐": "-",
        "‑": "-",
        "⁻": "-",
        "²": "2",
        "¹": "1",
        "³": "3",
        "×": "x",
        "⁄": "/",
        "∕": "/",
        "·": ".",
        "\u00a0": " ",
        "\u202f": " ",
        "\u2009": " ",
        "\u200b": " ",
        "\t": " ",
        "\r": " ",
        "\n": " ",
        "’": "'",
        "‘": "'",
        "“": '"',
        "”": '"',
        "[": "(",
        "]": ")",
    }
)
_SUBSCRIPT = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")


def tidy(marked: Marked) -> None:
    """One way of typing each sign, no marks for the teacher, and common misspellings mended."""
    marked.sub(r"(?<=\S) {2,}", " ")
    text = marked.text
    # Superscripts first: after "10" they are a power, after a unit part of the unit.
    marked.text = text
    marked.sub(r"(?<=10)([⁰¹²³⁴⁵⁶⁷⁸⁹]+)", lambda m: "^" + _plain_power(m[1]))
    marked.sub(r"(?<=10)⁻([¹²³⁴⁵⁶])", lambda m: "^-" + _plain_power(m[1]))
    marked.text = marked.text.translate(_CHARACTERS)
    marked.sub(r"\\(?:mathrm|text|rm)\s?\{([^}]*)\}", r"\1")
    marked.sub(r"\^\s?\{?\s?\\?circ\s?\}?", "°")
    marked.sub(r"\\d?frac\{(\d+)\}\{(\d+)\}", r"\1/\2")
    marked.sub(r"\\(theta|alpha|beta|mu|phi)\b", lambda m: _greek(m[1]))
    marked.sub(r"\\times", "x")
    marked.sub("ﬁ", "fi")
    marked.sub("ﬀ", "ff")
    marked.sub(r"\\[,;! ]|\$", " ")
    marked.sub(r"\b(theta|alpha|beta|phi)\b", lambda m: _greek(m[1]), re.I)
    marked.sub(r"\bmu(?=\b|_)", "μ", re.I)
    marked.sub(r"½", "0.5")
    marked.sub(r"¼", "1/4")
    marked.sub(r"¾", "3/4")
    marked.sub(r"⅓", "1/3")
    marked.sub(r"⅔", "2/3")
    marked.sub(r"(?<=[A-Za-z]) ?\^ ?(?:\{ ?(-?[12]) ?\}|(-?[12]))", lambda m: m[1] or m[2])
    # Marks and numbering of the exercise sheet.
    marked.sub(r"\(\s?\d+\s?(?:marks?|points?|pts?)?\s?\)", " ", re.I)
    marked.sub(r"\b\d+\s?marks?\b", " ", re.I)
    marked.sub(
        r"^\s*(?:(?:question|problem|exercise|example|q|ex)\.?\s?)?\d+(?:\.\d+)*\s?[.):]\s(?=\D)",
        " ",
        re.I,
    )
    marked.sub(
        r"^\s*(?:question|problem|exercise|example|q)\.?\s?\d+(?:\.\d+)*\s?[.):]?\s", " ", re.I
    )
    # "Question 7 of my homework", "problem 3.12 from the book", "on page 40".
    marked.sub(
        r"(?:\b(?:in|on|with|for|about|by|from|of|is|at) )?\b(?:the |this |my )?(?:question|problem|exercise|"
        r"task|homework|assignment|q)\.?,? (?:no\.? ?|number |nr\.? ?|#)?\d+(?:\.\d+)*(?: ?\(?[a-z]\))?"
        r"(?![\d.]*\d| ?(?:kg|N|m|s|°))"
        r"(?:,? (?:of|from|in|on) (?:(?:my|the|our|this|a) )?(?:[a-z]+ ){0,3}?(?:homework|sheet|book|"
        r"textbook|worksheet|assignment|exam|paper|test|list|set|chapter|course|class|workbook|quiz)s?"
        r"(?: \d+)?)?(?=[ ,.:;?!)])",
        " ",
        re.I,
    )
    marked.sub(r",? ?\b(?:on |from |see )?(?:page|chapter|p\.) ?\d+(?=[ ,.:;?!)])", " ", re.I)
    # "Can you help me with this? 7. A box ...".
    marked.sub(r"\A([^\d]{0,90}[.?!:]) \d{1,2}[.)] (?=[A-Z])", r"\1 ")
    marked.sub(
        r"\((?:see |as shown in )?(?:the )?(?:fig(?:ure)?|diagram)\.?\s?\d*(?:\.\d+)?\s?\)",
        " ",
        re.I,
    )
    marked.sub(
        r",? (?:as (?:is )?)?(?:shown|seen|illustrated|drawn) in (?:the )?"
        r"(?:fig(?:ure)?|diagram|picture|sketch)\.?(?:\s?\d+(?:\.\d+)*)?(?: (?:below|"
        r"above|opposite))?",
        " ",
        re.I,
    )
    marked.sub(r"\bfig(?:ure)?\.?\s?\d+(?:\.\d+)*", " ", re.I)
    marked.sub(r"\b(approx|vs|eq|no)\.", r"\1", re.I)
    marked.sub(r"\bi\.\s?e\.|\be\.\s?g\.", "", re.I)
    marked.sub(r"\bcoeff?\.?(?= of| friction)", "coefficient", re.I)
    # Degrees.
    marked.sub(r"(?<=\d)\s?-?\s?(?:degrees?|degress|degs?)\b(?!\s?c\b)", "°", re.I)
    marked.sub(r"(?<=\d)\s?[oO](?=[\s,.;:?!)]|$)", "°")
    marked.sub(r"(?<=\d) °", "°")
    # T₁ and T_AB are tensions, whatever index they have.
    marked.sub(
        r"(?<![A-Za-z<])T_?\{?(?:[1-4₁₂₃₄]|[A-D]{2})\}?(?![A-Za-z0-9])(?! ?=)", "the tension", 0
    )
    # "Show that the acceleration is g(1 − 3μ)/4": the result itself is no information.
    marked.sub(
        r"(\b(?:show|prove|verify|confirm) that [^.;]*?\b(?:is|are|equals|equal to|given by)\b|"
        r"\b(?:show|prove|verify|confirm) that [^.;=]{1,60}=) ?"
        r"(?=(?:(?! (?:when|if|while|for|given|provided)\b)[^.;])*?(?:[a-zA-Zμθ₀-₉)] ?[(/+−-]|[)/] ?[a-zA-Zμθ(]))"
        r"(?!\d+(?:\.\d+)? ?(?:N|kN|m/s\S{0,2}|kg|m|s|°)(?![a-zA-Z/]))"
        r"[-−0-9a-zA-Zμθαβ₀-₉ ()+/*·√^{}]*?"
        r"(?=,? and (?:find|hence|determine|calculate|state|obtain|derive|that|then)\b|,? (?:when|"
        r"if|while|given|provided)\b|[.;]|$)",
        r"\1 as shown",
        re.I,
    )
    marked.sub(
        r"(\b(?:show|prove|verify|confirm) that [^.;]*?\b(?:distance|time|length|height|speed|force|tension|"
        r"acceleration)(?: of)?) (?=\S*[a-zμ²√]\S*[/²√(])\S+(?: ?[/+·] ?\S+)*",
        r"\1 as shown",
        re.I,
    )
    # Which of two letters is larger only decides which way the drawing moves.
    marked.sub(
        r",? ?\(?(?:(?:where|given(?: that)?|with|and|such that|assuming(?: that)?|if|assume) )?"
        r"[mM]_?\{?[₀-₉\d]?\}? ?(?:<|>|≥|≤|is (?:greater|less|larger|smaller) than) ?"
        r"(?:\d*[mM]_?\{?[₀-₉\d]?\}?|\d+(?:\.\d+)?)(?: ?kg)?(?: ?(?:sin|cos|tan) ?\(?[θαβφ]\)?)?"
        r"\)?(?![A-Za-z])",
        " ",
    )
    marked.sub("<", "＜")
    marked.sub(">", "＞")
    # Numbers.
    marked.sub(r"(?<=\d)\.(?= ?-?(?:N|kN|kg|m/s|m s|km|cm|°|newtons?|kilograms?)(?![A-Za-z]))", "")
    marked.sub(r"(?<=\d),(?=\d{3}(?!\d))", "")
    marked.sub(r"(?<=\d) (?=000(?!\d))", "")
    # "11 300 N" and "0.012 5 m": groups of three before a unit.
    marked.sub(
        rf"(?<![\d.,])\d{{1,3}}(?: \d{{3}})+(?=(?:\.\d+)?\s?-?(?:{UNIT})(?![A-Za-z]))",
        lambda m: m[0].replace(" ", ""),
    )
    marked.sub(r"(?<=\d)\s?(?:x|\*)\s?10\s?\^?\s?\{?(-?\d)\}?(?!\d)", lambda m: f"e{m[1]}")
    marked.sub(r"(\d+(?:\.\d+)?)e(-?\d)\b", lambda m: exact(float(f"{m[1]}e{m[2]}")))
    marked.sub(r"[A-Za-z][a-z]{5,}", respell)
    # "Cord 1", "string 2": the first and the second one.
    marked.sub(
        rf"\b(?:the |a |an )?((?:(?:upper|lower|horizontal|vertical|light|sloping) )?"
        rf"(?:string|cord|rope|cable|wire|chain|force|spring)) (?:no\.? ?|number |#)?([123])\b"
        rf"(?!\.\d| ?/| ?-?(?:{UNIT})(?![A-Za-z])| ?°)",
        lambda m: f"the {('first', 'second', 'third')[int(m[2]) - 1]} {m[1].lower()}",
        re.I,
    )
    named = (
        rf"\b(?:the |a |an )?((?:(?:upper|lower|horizontal|vertical|light|sloping) )?{STRING}) "
        rf"([ABC])\b(?! and)"
    )
    if len(set(listed(rf"\b{STRING} ([ABC])\b", marked.text))) > 1 and not search(
        rf"\b(?i:{NOUN}|{NOUNS}) (?:[a-z]+ )?[ABC]\b", marked.text
    ):
        # "Rope A", "string B": these letters are no blocks.
        marked.sub(named, lambda m: f"the {('first', 'second', 'third')['ABC'.index(m[2])]} {m[1]}")
        marked.sub(rf"\b(?:{STRING} )?A(?:, B)?(?:,)? and B\b|\bB(?:,)? and C\b", "each rope")
    marked.sub(r"\bBob\b|\bbob(?= (?:pull|push|with \d))", "Rob")
    marked.sub(r"\b(blokc|blcok|bolck|bock)(s?)\b", r"block\2", re.I)
    marked.sub(r"\b(?:forse|froce|foce)(s?)\b", r"force\1", re.I)
    marked.sub(r"\b(?:sloep|solpe)\b", "slope", re.I)
    marked.sub(r"\b(?:agnle|angel)\b", "angle", re.I)
    marked.sub(r"\b(?:stirng|sting)\b", "string", re.I)
    marked.sub(r"\b(elevator|lift) (?:cab|car|cage|compartment)\b", r"\1", re.I)
    marked.sub(r"\b(?:mass|weight)[ -](?:carrier|hanger|holder)(s?)\b", r"carrier\1", re.I)
    marked.sub(r"\bwon't\b", "will not", re.I)
    marked.sub(r"\b(what|that|how|where)s\b", r"\1 is", re.I)
    marked.sub(
        r"\b(on (?:the )?one (side|end)\b[^.]*?\bon the other)\b(?! (?:side|end))", r"\1 \2", re.I
    )
    marked.sub(r"\bcan't\b", "can not", re.I)
    marked.sub(r"\b(do|does|did|is|are|was|were|has|have|would|should|could)n't\b", r"\1 not", re.I)
    marked.sub(r"\bsky[ -]diver", "skydiver", re.I)
    # "Friction is so small that it can be ignored" says no more than "negligible".
    left_out = r"(?:ignored|neglected|disregarded|discounted|left out|overlooked)"
    marked.sub(
        rf"\b(is|are) (?:so |too |very |extremely |negligibly |vanishingly )(?:small|slight|low|weak|little)"
        rf"(?:,? (?:that|and) (?:it|they|this|these) (?:can|may|could|should|is|are|will)"
        rf"(?: safely)?(?: be)? {left_out}|,? (?:enough )?to (?:be )?"
        rf"(?:ignored?|neglected|neglect|matter|be {left_out}))",
        r"\1 negligible",
        re.I,
    )
    marked.sub(
        rf"\bfriction,? (?:that is |which is )?(?:so|too) (?:small|slight|low|weak|little),? (?:that )?"
        rf"(?:(?:it|this|we) (?:can|may|could)(?: safely)?(?: be)? (?:{left_out}|ignore it|neglect it)|"
        rf"to matter)",
        "friction negligible",
        re.I,
    )
    marked.sub(
        r"\b(is|are) (?:(?:small|slight|low) enough to (?:be )?(?:ignored?|neglected|neglect)|"
        r"of no importance|not (?:to be )?(?:considered|taken into account))\b(?=[,.;]|$| and| so)",
        r"\1 negligible",
        re.I,
    )
    marked.sub(r" {2,}", " ")


def _plain_power(text: str) -> str:
    return text.translate(str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789"))


def _greek(word: str) -> str:
    return {"theta": "θ", "alpha": "α", "beta": "β", "phi": "φ", "mu": "μ"}[word.lower()]


def _number(text: str) -> float:
    if "/" in text:
        above, below = (float(part) for part in text.split("/"))
        if not below:
            raise Unread(f"“{text}” divides by zero.")
        return float(f"{above / below:.10g}")
    return float(text)


class Maker:
    """Turns the numbers of a text into quantities, in a fixed order of attempts."""

    def __init__(self, marked: Marked) -> None:
        self.marked = marked
        self.original = marked.original
        self.found: list[Quantity] = []
        self.notes: list[str] = []
        self.g: float | None = None
        self.symbols: dict[str, str] = {}
        self.names: list[str] = []
        self.crowds: list[Crowd] = []
        self.vectors: dict[str, tuple[float, float]] = {}

    def mark(
        self, kind: str, value: float | None, start: int, end: int, letter: str = "", side: str = ""
    ) -> str:
        where = self.marked.span(start, end)
        self.found.append(Quantity(kind, value, *where, letter=letter, side=side))
        return f"<{kind}{len(self.found) - 1}>"

    def run(self) -> None:
        in_digits(self.marked)
        self.commas()
        self.shared_units()
        self.angles_by_ratio()
        self.converted()
        self.components()
        self.numbers()
        add_up(self)
        self.counts()
        self.twice()
        self.slopes_by_size()
        self.shares()
        self.gravity()
        self.multiples_of_g()
        self.masses_in_letters()
        self.forces_in_letters()
        self.coefficients()
        self.angles_in_letters()
        self.speeds_in_letters()

    # ----- Numbers with units ----------------------------------------------------------------

    def commas(self) -> None:
        def decimal(match: re.Match[str]) -> str:
            self.notes.append(f"“{match[0]}” was read as {match[1]}.{match[2]}.")
            return f"{match[1]}.{match[2]}"

        # "2,3 and 5 kg" is a list; "0,25" and "2,5 kg" are decimals.
        self.marked.sub(r"(?<![\d.,])(\d+),(\d+)(?=\s?(?:,|and\b))(?!\s?and an?\b)", r"\1, \2")
        self.marked.sub(r"(?<![\d.,])(\d+),(\d+)(?![\d,])", decimal)

    def shared_units(self) -> None:
        """``masses of 2, 3 and 5 kg``: give every number the unit of the last one."""
        lists = (
            r"\b(mass(?:es)?|weights?|resistances?|forces?|tensions?|angles?|speeds?|"
            r"stiffness(?:es)?|constants?)\b((?: [a-z]+)*?,? ?=? ?)"
            rf"({NUM}(?:, ?{NUM})*)(,? (?:and|&|or) )(?=({NUM})\s?-?\s?({UNIT})(?![A-Za-z]))"
        )

        def share(match: re.Match[str]) -> str:
            unit = match[6]
            return match[1] + match[2] + swap(NUM, rf"\g<0> {unit}", match[3]) + match[4]

        self.marked.sub(lists, share, re.I)
        # "from 0 to 100 km/h".
        self.marked.sub(
            rf"(\bfrom {NUM})( to (?:{NUM})\s?({UNIT})(?![A-Za-z²/^]))",
            lambda m: f"{m[1]} {m[3]}{m[2]}",
            re.I,
        )

    def angles_by_ratio(self) -> None:
        """``α, where tan α = 3/4`` becomes the angle itself, wherever α stands."""
        import math

        inverse = {"tan": math.atan, "sin": math.asin, "cos": math.acos}

        def degrees(function: str, ratio: str, where: str) -> float:
            value = _number(ratio)
            if function != "tan" and value > 1:
                raise Unread(f"“{where}” cannot be: a {function} is never more than 1.")
            return float(f"{math.degrees(inverse[function](value)):.10g}")

        for match in list(
            every(rf"\b(tan|sin|cos) ?\(?([θαβφ])\)? ?(?:=|is|of) ?({NUM})", self.marked.text)
        ):
            value = degrees(match[1], match[3], match[0])
            mark = self.mark("A", value, match.start(), match.end())
            letter = match[2]
            self.marked.sub(
                rf"(?:,? ?\(?(?:where|such that|given(?: that)?|with|and|so that|if|for "
                rf"which|when|take)? ?){re.escape(match[0])}\)?",
                " ",
                re.I,
            )
            if not search(rf"(?<![A-Za-z]){letter}", self.marked.text):
                raise Unread(
                    f"“{match[0]}” is given, but the question does not say what {letter} is."
                )
            self.marked.sub(rf"(?:angle )?(?<![A-Za-z ]){letter}|(?<= ){letter}", mark)
            self.notes.append(f"{match[0]} gives {letter} = {value:.4g}°.")
        self.marked.sub(
            rf"\b(?:arc ?(tan|sin|cos)|(?:inv ?)?(tan|sin|cos) ?\^? ?-1) ?\(? ?({NUM}) ?\)?",
            lambda m: self.mark(
                "A", degrees((m[1] or m[2]).lower(), m[3], m[0]), m.start(), m.end()
            ),
            re.I,
        )
        names = {"tangent": "tan", "sine": "sin", "cosine": "cos"}
        self.marked.sub(
            rf"whose (tangent|sine|cosine) is ({NUM})",
            lambda m: self.mark("A", degrees(names[m[1].lower()], m[2], m[0]), m.start(), m.end()),
            re.I,
        )

        def gradient(match: re.Match[str]) -> str:
            value = degrees("sin", f"{match[1]}/{match[2]}", match[0])
            self.notes.append(
                f"“{match[0].strip()}” was read as rising {match[1]} m for every "
                f"{match[2]} m along the slope: sin θ = {match[1]}/{match[2]}."
            )
            return " slope of " + self.mark("A", value, match.start(), match.end())

        self.marked.sub(
            rf" ?\b(?:gradient|slope|incline|inclination) of ({NUM}) in ({NUM})\b", gradient, re.I
        )

    def converted(self) -> None:
        """``55 ft (16.8 m)`` and ``10 lb (4.5 kg)``: the metric value is the one to use."""
        said = (
            r"(?:that's |that is |this is |which is |i\.?e\.?,? |or |about |approx(?:imately)? |= "
            r"?|≈ ?|~ ?)*"
        )
        self.marked.sub(
            rf"(?<![\w.]){NUM}[ -]?{IMPERIAL}(?:/s|/h)?,? ?\({said}({NUM}\s?-?\s?(?:{UNIT}))\)",
            r"\1",
        )
        self.marked.sub(
            rf"((?<![\w.]){NUM}[ -]?(?:{UNIT})) ?\({said}{NUM}[ -]?{IMPERIAL}(?:/s|/h)?\)", r"\1"
        )

    def components(self) -> None:
        """``(3i − 2j) N``: a force by its parts along two directions at right angles."""
        text = self.marked
        text.sub(r"\\(?:hat|mathbf|vec|boldsymbol|bm|underline)\s?\{?\s?([ijk])\s?\}?", r"\1")
        text.sub(r"\*\*([ijk])\*\*", r"\1")
        text.sub("[îîî𝐢𝒊]", "i")
        text.sub("[ĵĵ𝐣𝒋]", "j")
        size = rf"(?:{NUM})?"
        unit = rf"(?P<u>\s?(?:{UNIT})(?![A-Za-z]))?"
        both = (
            rf"(?<![\w.])(?P<o>\(\s?)?(?P<x>[+-]?\s?{size})\s?i\s?(?P<s>[+-])\s?(?P<y>{size})\s?j\b"
            rf"(?P<k>\s?[+-]\s?{size}\s?k\b)?(?(o)\s?\)){unit}"
        )
        one = rf"(?<![\w.])\(?(?P<v>[+-]?\s?{NUM})\s?(?P<d>[ij])\b\)?(?P<u>\s?(?:kN|N|newtons?)(?![A-Za-z]))"
        letter = rf"\bi\s?[+-]\s?{size}\s?[a-z]?\s?j\b"
        if not any(search(shape, text.text) for shape in (both, one, letter)):
            return
        if search(rf"\d?\s?[a-hl-z]\s?i\s?[+-]|\bi\s?[+-]\s?{size}\s?[a-hl-z]\s?j\b", text.text):
            raise Unread(
                "A part of a force with i and j is a letter. Only numbers can be used there."
            )

        def value(sign: str, shown: str) -> float:
            number = shown.replace(" ", "").lstrip("+")
            turned = -1.0 if (sign == "-") != number.startswith("-") else 1.0
            number = number.lstrip("-")
            return turned * (_number(number) if number else 1.0)

        def made(match: re.Match[str], x: float, y: float) -> str:
            named = (match["u"] or "").strip()
            kilo = 1e3 if named.lower().startswith(("kn", "kilo")) else 1.0
            if named and not re.fullmatch(r"kN|N|(?i:kilo ?newtons?|newtons?)", named):
                raise Unread(
                    f"“{match[0].strip()}” is not a force. With i and j only forces are read, not speeds, "
                    f"accelerations or positions."
                )
            if not named:
                self.notes.append(f"“{match[0].strip()}” has no unit, so it was read in newtons.")
            across, up = x * kilo, y * kilo
            mark = self.mark(
                "F", float(f"{(across**2 + up**2) ** 0.5:.10g}"), match.start(), match.end()
            )
            self.vectors[mark] = (across, up)
            return mark

        def pair(match: re.Match[str]) -> str:
            if match["k"]:
                raise Unread(
                    "Forces with i, j and k do not lie in one plane, so they cannot be drawn here."
                )
            return made(match, value("+", match["x"]), value(match["s"], match["y"]))

        def single(match: re.Match[str]) -> str:
            size = value("+", match["v"])
            return made(match, size, 0.0) if match["d"] == "i" else made(match, 0.0, size)

        text.sub(both, pair)
        text.sub(one, single)

    def twice(self) -> None:
        """``55 mph (that's 24.6 m/s)``: one speed, written in two units."""

        def choose(match: re.Match[str]) -> str | None:
            one, two = (self.found[int(match[n][2:-1])] for n in (1, 3))
            if not one.value or not two.value or abs(one.value / two.value - 1) > 0.03:
                return None
            # The value in plain metres and seconds is the one that the answer key uses.
            keep, drop = (1, one) if exact(one.value) == self._typed(one) else (3, two)
            other = two if drop is one else one
            other.use = "same"
            return match[keep]

        said = (
            r"(?:that's |that is |this is |which is |i\.?e\.?,? |or |about |approx(?:imately)? |"
            r"roughly |equal to |= ?|≈ ?|~ ?)*"
        )
        self.marked.sub(rf"(<([VMLFT])\d+>),? ?\({said}(<\2\d+>)\)", choose, re.I)
        self.marked.sub(
            rf"(<([VMLFT])\d+>) ?(?:= ?|≈ ?|, (?:which|that) is |, i\.?e\.?,? ){said}(<\2\d+>)",
            choose,
            re.I,
        )

    def slopes_by_size(self) -> None:
        """``a ramp 5 m long and 1.5 m high``: its height and length give the angle."""
        import math

        ramp = r"(?:ramp|slope|incline|inclined plane|plank|hill|chute|slide|plane|board|driveway)"
        length = r"(?P<l><L\d+>)"
        height = r"(?P<h><L\d+>)"
        shapes = (
            rf"{length}(?:[- ]long|(?: in)? length)?,? (?:and|with|which|whose|"
            rf"that)?[^.<]{{0,24}}{height}(?: high| in height)\b",
            rf"{height} high and {length} long\b",
            rf"\blength (?:of )?{length} and (?:a |its )?(?:vertical )?height (?:of |is )?{height}",
            rf"\brises? (?:by )?(?:a (?:vertical )?(?:height|distance) of )?{height}(?: vertically)? "
            rf"(?:over|for|in|along) "
            rf"(?:(?:a |its |every |each )?(?:length|distance)? ?(?:of )?){length}(?: (?:along|of) "
            rf"(?:the |its )?(?:{ramp}|length))?",
        )
        text = self.marked.text
        if not search(rf"\b{ramp}\b", text, re.I) or search(r"<A\d+>", text):
            return
        for shape in shapes:
            match = search(shape, text, re.I)
            if match is None:
                continue
            long, high = (self.found[int(match[k][2:-1])] for k in "lh")
            if not long.value or not high.value or high.value >= long.value:
                continue
            angle = float(f"{math.degrees(math.asin(high.value / long.value)):.10g}")
            high.use = "height of the slope"
            long.use = "length of the slope"
            made = self.mark("A", angle, match.start(), match.end())
            self.notes.append(
                f"The slope rises {high.shown} over a length of {long.shown}, so sin θ = "
                f"{exact(high.value)}/{exact(long.value)} and θ = {angle:.4g}°."
            )
            self.marked.put(match.start(), match.end(), f"{match['l']} long, inclined at {made},")
            return

    def _typed(self, quantity: Quantity) -> str:
        typed = search(NUM, self.original[quantity.start : quantity.end])
        return exact(_number(typed[0])) if typed else ""

    def shares(self) -> None:
        """``200 N per tonne of its mass``: a force for every tonne or kilogram."""
        kilos = {"t": 1000.0, "k": 1.0}
        whose = (
            r"(?: of (?:(?:its|their|the|each) )?(?:own |total |vehicle's |train's )?(?:mass|weight|"
            r"load|(?:the |each )?(?:vehicle|train|locomotive|truck|car|body))s?)?"
        )

        def made(match: re.Match[str]) -> str:
            self.found[int(match[2])].per = kilos[match[3][0].lower()]
            self.found[int(match[2])].kind = "F"
            return f"<F{match[2]}>"

        self.marked.sub(
            rf"<(F)(\d+)> ?(?:(?:per|for each|for every) |/ ?)(tonnes?|t|kilogram(?:me)?s?|kg)\b{whose}",
            made,
            re.I,
        )
        # "0.2 N/kg" of resistance is not a value of g.
        self.marked.sub(
            rf"(?<=resistance of )<(G)(\d+)>()(?:{whose})",
            lambda m: self._per_kilogram(m[2]),
            re.I,
        )

    def _per_kilogram(self, number: str) -> str:
        self.found[int(number)].per = 1.0
        self.found[int(number)].kind = "F"
        return f"<F{number}>"

    def numbers(self) -> None:
        def made(match: re.Match[str]) -> str | None:
            text, unit = match["number"], match["unit"]
            before = self.marked.text[max(0, match.start() - 24) : match.start()]
            if unit is None:
                bare = search(
                    r"\b(?:(mass|masses)(?: (?:of|is))?|(force|push|pull|tension|thrust|"
                    r"resistance)(?: (?:of|is))?|"
                    r"(angle of|angle|inclined at|incline of|slope of|tilted at|tilted to)(?: an "
                    r"angle of)?) ?(?:= ?)?$",
                    before,
                    re.I,
                )
                behind = self.marked.text[match.end() : match.end() + 12]
                earlier = self.marked.text[max(0, match.start() - 120) : match.start()]
                rubs = search(r"\bcoefficient[^.]*$", earlier, re.I) and not search(
                    r"\b(?:mass|force)[^.]{0,8}$", earlier, re.I
                )
                if (
                    bare
                    and not rubs
                    and not match_start(r" ?(?:times|%|per|and \d|, ?\d|or \d|[:/x*+=])", behind)
                ):
                    kind = "M" if bare[1] else "F" if bare[2] else "A"
                    made = self.mark(kind, _number(text), match.start(), match.end())
                    self.notes.append(
                        f"“{text}” has no unit, so it was read as {self.found[-1].shown}."
                    )
                    return made
                return self.mark("N", _number(text), match.start(), match.end())
            # "mass 2m" is two times the letter m, not two metres.
            if unit == "m" and " " not in match[0] and search(r"\bmass(?:es)?\b[^.]*$", before):
                return None
            for pattern, kind, factor in UNITS:
                if re.fullmatch(pattern, unit):
                    if re.fullmatch(IMPERIAL, unit):
                        raise Unread(
                            f"“{match[0].strip()}”: use kilograms, metres and newtons in "
                            f"the question."
                        )
                    size = _number(text)
                    size = size / round(1 / factor) if factor in (0.01, 0.001) else size * factor
                    return self.mark(kind, float(f"{size:.12g}"), match.start(), match.end())
            return None

        self.marked.sub(
            rf"(?<![A-Za-z<\d.₀-₉])(?<!\bg/)(?<!\bg / )(?<!\bg "
            rf"/)(?P<number>{NUM})(?:\s?-?\s?(?P<unit>{UNIT})(?![A-Za-z²/^]))?(?![A-Za-z\d])",
            made,
        )

    def counts(self) -> None:
        """``2 blocks`` counts them, and "34 years old" makes no difference."""
        words = {2.0: "two", 3.0: "three", 4.0: "four"}

        def count(match: re.Match[str]) -> str | None:
            found = self.found[int(match[1])]
            if found.value not in words:
                return None
            found.use = "count"
            return words[found.value]

        self.marked.sub(
            rf"<N(\d+)>(?= (?:[a-z-]+ ){{0,3}}(?:{NOUNS}|{STRING}|forces|people|pulleys|"
            rf"springs)\b)",
            count,
            re.I,
        )

        def idle(match: re.Match[str]) -> str:
            """Numbers that only count or date things: "34 years old", "a crew of 23"."""
            found = self.found[int(match["n"])]
            found.use = "count"
            shown = "many" if match["after"] else ""
            if match["counted"]:
                self.notes.append(
                    f"“{exact(found.value or 0.0)} {match['counted'].strip()}” makes no difference here."
                )
            return f"{match['before'] or ''}{shown}{match['after'] or ''}"

        self.marked.sub(
            r"(?P<before>\b(?:aged?|at the age of|seat|room|page|chapter|lane|platform|grade|route|class|"
            r"number|no|numbers|numbering|day|year|in|since|by|bus|flight|kilometre|mile) )"
            r"<N(?P<n>\d+)>(?P<after>(?= ?(?:$|[.,;)]| (?:is|was|and|a|the|who)\b)))(?P<counted>)",
            lambda m: idle(m) if self._idle_number(m) else None,
            re.I,
        )
        self.marked.sub(
            r"(?P<before>)(?<!by a factor of )<N(?P<n>\d+)>(?P<after>[ -]?(?:year|month|week|"
            r"day)s?(?:[ -]old)?\b"
            r"| (?:am|pm|a\.m\.?|p\.m\.?|o'clock)(?!\w))(?P<counted>)",
            idle,
            re.I,
        )
        self.marked.sub(
            r"(?P<before>\b(?:crew|team|group|class|total|party|cargo|load) of )<N(?P<n>\d+)>"
            r"(?P<after>)(?P<counted>(?: people| men| students| sailors)?)(?= ?(?:[.,;)]|$))",
            idle,
            re.I,
        )
        self.marked.sub(
            r"(?P<before>)<N(?P<n>\d+)>(?P<after>(?P<counted> (?:[a-z]+ )?(?!"
            r"(?:times|oscillations|vibrations|swings|cycles|bounces|periods|parts|units|significant|sig|"
            r"decimal|figures|identical|equal|more|turns|loops|strands|sections|supports|ropes|degrees|"
            r"faces|sides|metres|meters|surfaces|stages|minutes|seconds|hours|dp|sf)\b)(?:people|crew|"
            r"men|women|children|"
            r"passengers|students|pupils|wheels|tyres|tires|doors|seats|floors|storeys|stories|windows|legs|"
            r"[a-z]{3,}(?<!s)s)\b))",
            lambda m: idle(m) if not self._about_friction(m) else None,
        )

    def _idle_number(self, match: re.Match[str]) -> bool:
        """Whether "in 1998" or "lane 4" is no quantity of the problem."""
        value = self.found[int(match["n"])].value or 0.0
        if value != int(value):
            return False
        word = match["before"].strip().lower()
        if word in ("in", "since", "by"):
            return 1500 <= value <= 2100
        return word not in ("number", "no", "numbers") or value > 3

    def _about_friction(self, match: re.Match[str]) -> bool:
        before = self.marked.text[max(0, match.start() - 60) : match.start()]
        return bool(search(r"\bcoefficients?\b[^.]*$|μ[^.]*$|[=+/*-] ?$", before, re.I))

    def gravity(self) -> None:
        def take(match: re.Match[str]) -> str:
            mark = next(part for part in match.groups() if part)
            found = self.found[int(mark[2:-1])]
            found.use = "g"
            if self.g is not None and self.g != found.value:
                raise Unread("Two different values of g are given. Keep one of them.")
            self.g = found.value
            return " "

        between = (
            r"(?: ?(?:,|=|≈|~|:|is|as|to be|be|of|equal to|equals|has|have|a|the|value|"
            r"approximately|about|approx|taken|magnitude|here|there))* ?"
        )
        names = (
            r"(?:the )?(?:(?:acceleration|value) (?:due to|of|caused by) (?:free[ -]fall|"
            r"gravity|g)|gravitational (?:acceleration|field strength)|gravity|free[ -]?fall "
            r"acceleration|\bg\b)(?: ?,? ?\(?g\)?,?)?"
        )
        self.marked.sub(
            rf"\(?(?:\b(?:use|take|taking|using|assume|where|with|and|given)(?: that)? "
            rf")?(?<![<\w/]){names}{between}(<[CNG]\d+>)\)?(?: downwards?)?",
            take,
            re.I,
        )
        self.marked.sub(
            rf"(?:(?:use|take|taking|using) )?(<[CG]\d+>) (?:for|as) {names}", take, re.I
        )
        self.marked.sub(
            rf",? ?(?:where )?g (?:is|=|denotes|represents) {names}|{names}(?= is (?:g|denoted))|"
            r"(?:the )?acceleration (?:due to|of|caused by) (?:gravity|free[ -]fall)",
            " gravity ",
            re.I,
        )

    def multiples_of_g(self) -> None:
        """``g/4`` and ``0.2g`` are accelerations."""

        def made(match: re.Match[str]) -> str:
            above = _number(match[1]) if match[1] else 1.0
            value = above * (self.g or 9.8) / float(match[2] or 1)
            return self.mark("C", float(f"{value:.12g}"), match.start(), match.end())

        self.marked.sub(rf"(?<![\w<./])(?:({NUM}) ?)?g ?/ ?(\d+)(?!\w|\.\d)", made)
        marks = self.found

        def grams(match: re.Match[str]) -> str | None:
            found = marks[int(match[2])]
            assert found.value is not None
            value = found.value * 1000 * (self.g or 9.8)
            found.use = "read as a multiple of g"
            return match[1] + self.mark(
                "C", float(f"{value:.12g}"), match.start(2) - 2, match.end()
            )

        # "accelerates at 0.2g": never grams.
        self.marked.sub(
            r"(accelerat\w+ (?:of |at |is |upwards? at |downwards? at )?)<M(\d+)>", grams, re.I
        )

    # ----- Letters ---------------------------------------------------------------------------

    def masses_in_letters(self) -> None:
        self.marked.sub(
            r"(?<![\w<])([mM])_?\{?(\d)\}?(?!\w)", lambda m: m[1] + m[2].translate(_SUBSCRIPT)
        )
        one = r"(?:\d+(?:\.\d+)?|\d/\d ?)?[mM][₀-₉]?(?:/\d)?"
        text = self.marked.text
        changes: list[tuple[int, int]] = []
        before = rf"(?:(?:<M\d+>|{one}(?: ?kg)?)(?:, and |, | and (?:an? |of mass )?))*"
        for match in every(
            rf"\b(?:[Mm]ass(?:es)?)(?:, (?={one}(?: ?kg)?(?:,? and |, )))?"
            rf"(?: (?:of|is|are|be|equal to|=))* ?({before}{one})(?: ?kg)?"
            rf"(?![\w₀-₉=/<]| ?=)",
            text,
        ):
            for letter in every(rf"(?<![\w<]){one}(?: ?kg)?(?![\w₀-₉>])", match[1]):
                changes.append((match.start(1) + letter.start(), match.start(1) + letter.end()))
        for match in every(rf"\b(?:[Tt]he|[Aa]n?|and) ({one})(?= (?:{NOUN}|{NOUNS})\b)", text):
            changes.append(match.span(1))
        for match in every(r"(?<![\w<])[mM] ?kg\b", text):
            changes.append(match.span())
        whole = [
            c
            for c in set(changes)
            if not any(o != c and o[0] <= c[0] <= c[1] <= o[1] for o in changes)
        ]
        for start, end in sorted(whole, reverse=True):
            letter_text = swap(r" ?kg| ", "", self.marked.text[start:end])
            self.marked.put(start, end, self.mark("M", None, start, end, letter_text))

    def forces_in_letters(self) -> None:
        text = self.marked.text
        # Which capitals are names of particles, and which are forces?
        noun = f"(?i:{NOUN}|{NOUNS}|end|blocks?)"
        names: list[str] = []
        capital = r"[A-HJ-LN-Z]"  # I is a word, and M a mass
        for match in every(
            rf"\b{noun},? \(?(?:(?:called|labelled|labeled|named|marked) )?"
            rf"({capital}(?:(?:, and |, | and |,){capital})*)\b(?!')",
            text,
        ):
            names += listed(r"[A-Z]", match[1])
        if not names:
            for match in every(rf"\b({capital}) and ({capital})\b(?! (?:newtons|N)\b)", text):
                if not search(r"force|magnitude|expression", text[: match.start()][-30:], re.I):
                    names += [match[1], match[2]]
        for match in every(rf"\b({capital}) (?:has|of|with|having) (?:a )?mass\b", text):
            names.append(match[1])
        for match in every(r"\bm_\{?([A-Z])\}?\b", text):
            names.append(match[1])
        # "Boxes A (4 kg) and B (6 kg)": the letters that follow a name are names too.
        for first in names:  # The list grows while it is read: A brings B, and B brings C.
            letter = {"A": "B", "B": "C", "C": "D", "P": "Q", "Q": "R", "X": "Y", "Y": "Z"}.get(
                first, ""
            )
            if (
                letter
                and letter not in names
                and search(
                    rf"(?:\band |\bor |, |\b(?:on|to|from|towards|against|between|of|"
                    rf"block|with) ){letter}\b(?!'| ?=)",
                    text,
                )
            ):
                names.append(letter)
        self.names = list(dict.fromkeys(names))

        # F₁ and F₂: the ones with a value need no name, and one without is simply F.
        given = r"\bF_?\{?[1-4₁₂₃₄]\}?\s?(?:=|is|of) ?(?=<F)"
        without = r"(?<![\w<])F_?\{?([1-4₁₂₃₄])\}?(?!\w)(?!\s?(?:=|is|of) ?<F)"
        valued = set(listed(r"\bF_?\{?([1-4₁₂₃₄])\}?\s?(?:=|is|of) ?<F", self.marked.text))
        left = set(listed(without, self.marked.text)) - valued
        if valued and len(left) == 1 and not search(r"(?<![\w<])F(?![\w₁₂₃₄_])", self.marked.text):
            self.marked.sub(given, "")
            self.marked.sub(without, "F")

        def known(match: re.Match[str]) -> str | None:
            """``F = 20 N``: the letter is just a name for the number."""
            if match[1] in self.names:
                return None
            if match[1] in self.symbols or self._asked_before(match[1], match.start()):
                # "(a) Find the largest F. (b) Now F = 20 N": in (a) it is still a letter.
                if match[1] not in self.symbols:
                    self.symbols[match[1]] = self.mark(
                        "F", None, match.start(1), match.end(1), match[1]
                    )
                self.found[int(match[2][2:-1])].letter = match[1]
                return f"{self.symbols[match[1]]} = {match[2]}"
            self.found[int(match[2][2:-1])].letter = match[1]
            self.symbols.setdefault(match[1], match[2])
            return match[2]

        self.marked.sub(rf"\b({capital})\s?(?:=|,? of|is) ?(<F\d+>)", known)

        def unit(match: re.Match[str]) -> str | None:
            letter = match[1]
            if letter in self.symbols:
                return self.symbols[letter]
            self.symbols[letter] = self.mark("F", None, match.start(), match.end(), letter)
            return self.symbols[letter]

        self.marked.sub(rf"\b({capital})\s?(?:newtons?|N)\b", unit)

        def after_word(match: re.Match[str]) -> str | None:
            if (
                match[2] in self.names
                or match[2] in "NWA"
                or (match[2] in "TR" and "force" not in match[1])
            ):
                return None
            letter = match[2]
            if letter in self.symbols:
                return match[1] + self.symbols[letter]
            self.symbols[letter] = self.mark("F", None, match.start(2), match.end(2), letter)
            return match[1] + self.symbols[letter]

        self.marked.sub(
            r"\b((?:[Ff]orces?|[Pp]ush|[Pp]ull|[Tt]hrust|[Mm]agnitude|[Ee]ffort),? (?:of "
            r"(?:magnitude )?)?\(?)([A-Z])\b(?!')",
            after_word,
        )
        for letter, mark in self.symbols.items():
            if letter in self.names:
                continue
            self.marked.sub(
                rf"(?<![<\w]){letter}(?![\w>'])(?! (?:{noun}|[a-z]+ of mass))"
                if letter == "A"
                else rf"(?<![<\w]){letter}(?![\w>'])",
                mark,
            )

    def _asked_before(self, letter: str, place: int) -> bool:
        """Whether an earlier part asks for the letter that gets its value here."""
        before = self.marked.text[:place]
        label = None
        for match in every(r"(?:^|[\s.?!:;(])([b-h]|i{2,3}|iv)\) ", before):
            label = match
        if label is None:
            return False
        earlier = before[: label.start() + 1]
        return bool(
            search(
                r"\b(?:largest|greatest|maximum|smallest|least|minimum|find|calculate|determine|what|"
                rf"value of|magnitude of)\b[^.]{{0,40}}(?<![\w<]){letter}(?![\w>'])",
                earlier,
                re.I,
            )
        )

    def coefficients(self) -> None:
        text = self.marked
        text.sub(r"μ ?_?\{?\s?(static|s)\}?(?![a-z])", "μ₁", re.I)
        text.sub(r"μ ?_?\{?\s?(kinetic|dynamic|k|d)\}?(?![a-z])", "μ₂", re.I)
        side = {"₁": "s", "₂": "k", "": ""}

        def valued(match: re.Match[str]) -> str:
            found = self.found[int(match[2])]
            found.kind, found.side = "K", side[match[1] or ""]
            return f"μ<K{match[2]}>"

        text.sub(r"μ([₁₂])?,? ?(?:=|is|of|was|be|equals|equal to)? ?<N(\d+)>", valued)
        text.sub(r"\(?\bμ\)? ?(?=μ<K)", "")
        text.sub(
            r"μ[₁₂]?(?= (?:between|for|of) (?!the <K|<K)[^.]*<N\d+>)",
            lambda m: (
                f"coefficient of {({'₁': 'static ', '₂': 'kinetic '}).get(m[0][-1], '')}friction"
            ),
        )
        for start, end in reversed(sentences(text.text)):
            self._coefficients_in(start, end)
        # What is left of μ is a letter.
        named = {"": "μ", "₁": "μs", "₂": "μk"}

        def letter(match: re.Match[str]) -> str:
            mark = self.mark(
                "K", None, match.start(), match.end(), named[match[1] or ""], side[match[1] or ""]
            )
            return mark

        text.sub(r"μ([₁₂])?(?!<)", letter)
        text.sub(r"μ(?=<K)", "")

    def _coefficients_in(self, start: int, end: int) -> None:
        part = self.marked.text[start:end]
        if not search(r"coefficient", part, re.I):
            return
        if search(r"restitution|drag coefficient|coefficient of drag", part, re.I):
            raise Unread("Bouncing and drag coefficients are not supported: only friction is.")
        numbers = [m for m in every(r"<N(\d+)>", part)]
        # "μ between the box and the floor": here the letter is short for the words.
        words = [
            (m.start(), "s" if m[0].lower() in ("static", "limiting") else "k")
            for m in every(
                r"\b(?:static|limiting|kinetic|dynamic|sliding(?= friction))\b", part, re.I
            )
        ]
        first = numbers[0].start() if numbers else 0
        before = [kind for where, kind in words if where < first]
        for n, match in enumerate(numbers):
            found = self.found[int(match[1])]
            if len(numbers) == 2 and sorted(before) == ["k", "s"]:
                found.side = before[n]
            else:
                earlier = [kind for where, kind in words if where < match.start()]
                later = [kind for where, kind in words if where > match.start()]
                found.side = earlier[-1] if earlier else (later[0] if later else "")
            # "0.6 (static) and 0.42 (kinetic)": the word right behind it.
            told = match_start(
                r" ?\(?(?:for )?(static|limiting|kinetic|dynamic|sliding)\b(?: friction)?\)?(?=[ ,.;)]|$)",
                part[match.end() :],
                re.I,
            )
            if told:
                found.side = "s" if told[1].lower() in ("static", "limiting") else "k"
            found.kind = "K"
        for match in reversed(numbers):
            self.marked.put(start + match.start(), start + match.end(), f"<K{match[1]}>")

    def angles_in_letters(self) -> None:
        made: dict[str, str] = {}

        def known(match: re.Match[str]) -> str:
            made[match[1]] = match[2]
            return match[2]

        self.marked.sub(r"(?:angle )?([θαβφ]) ?(?:=|is|of|equal to)? ?(<A\d+>)", known)

        def letter(match: re.Match[str]) -> str:
            name = match[1]
            if name not in made:
                made[name] = self.mark("A", None, match.start(1), match.end(1), name)
            return made[name]

        self.marked.sub(r"([θαβφ])°?", letter)
        self.marked.sub(r"(?<![\w<])([xy])°", letter)

    def speeds_in_letters(self) -> None:
        """``is given an initial speed v``: a letter where the speed at the start should be."""
        if any(quantity.kind == "V" for quantity in self.found):
            return

        def made(match: re.Match[str]) -> str:
            letter = match["v"] + ("₀" if match["o"] else "")
            return match["w"] + self.mark("V", None, match.start("v"), match.end(), letter)

        self.marked.sub(
            r"(?P<w>\b(?:(?:initial|starting|original) (?:speed|velocity)(?: of| is|,| =)?|"
            r"(?:with|at|has|have|given|having) (?:an? |the )?(?:(?:initial|starting|horizontal|constant) )?"
            r"(?:speed|velocity)(?: of| =|,)?|"
            r"(?:moving|travelling|projected|launched|sliding|pushed off|going) at) )"
            r"(?P<v>[uvV])(?P<o>_?\{?[0₀o]\}?)?(?![\w'²^]|2)",
            made,
        )


# ----- Weights, scales and names of masses -------------------------------------------------------


def weights_to_masses(maker: Maker) -> None:
    """``a 200 N crate`` and ``weighs 490 N`` give a mass once g is known."""
    g = maker.g or 9.8
    nouns = f"(?:{NOUN})"

    def convert(match: re.Match[str]) -> str:
        old = maker.found[int(match["f"][2:-1])]
        old.use = "weight"
        assert old.value is not None
        mass = float(f"{old.value / g:.6g}")
        made = maker.mark("M", mass, match.start("f"), match.end("f"))
        maker.found[-1].each, maker.found[-1].count = old.each / g, old.count
        maker.notes.append(
            f"The weight {old.shown} was turned into a mass: m = W/g = {mass:.4g} kg."
        )
        return f"{match['w'] or ''}{made}"

    known = [n for n, q in enumerate(maker.found) if q.kind == "F" and q.value is not None]
    if not known:
        return
    mark = "(?P<f><F(?:" + "|".join(map(str, known)) + ")>)"
    maker.marked.sub(
        rf"(?P<w>)(?<!force of )(?<!pull of ){mark}(?=,? (?:{ADJ}{{0,2}})(?:{nouns})\b)",
        convert,
        re.I,
    )

    def weighs(match: re.Match[str]) -> str:
        return "of mass " + convert(match).removeprefix(match["w"] or "")

    maker.marked.sub(
        rf"(?P<w>\b(?:(?:which|that|who) )?(?:weighs|weighing|weighed|whose weight is|"
        rf"(?:has|having|with|of) (?:an? )?(?:total )?weight(?: of| equal to)?)) {mark}",
        weighs,
        re.I,
    )

    maker.marked.sub(
        rf"(?P<w>(?<!has )(?<!have )(?<!with )(?<!having )\b(?:an?|another) weight of ){mark}"
        r"(?=[^.;]{0,30}\b(?:hang|hung|suspend|attach|tied|on the other|at the other|is (?:placed|"
        r"put))|[ ,]+(?:which|that))",
        lambda m: m["w"] + "mass " + convert(m).removeprefix(m["w"]),
        re.I,
    )

    def weights(match: re.Match[str]) -> str:
        """``two weights of 20 N and 30 N``."""
        made = match["w"].lower().replace("weight", "mass").replace("masss", "masses")
        rest = match["l"]
        for part in reversed(list(every(r"<F(\d+)>", match["l"]))):
            old = maker.found[int(part[1])]
            assert old.value is not None
            old.use = "weight"
            mass = float(f"{old.value / g:.6g}")
            start = match.start("l") + part.start()
            rest = (
                rest[: part.start()]
                + maker.mark("M", mass, start, start + len(part[0]))
                + rest[part.end() :]
            )
            maker.notes.append(
                f"The weight {old.shown} was turned into a mass: m = W/g = {mass:.4g} kg."
            )
        return made + rest

    any_force = mark.replace("?P<f>", "?:")
    maker.marked.sub(
        rf"(?P<w>\bweights(?: of)? )(?P<l>{any_force}(?:(?:, | and |, and ){any_force})+)",
        weights,
        re.I,
    )

    maker.marked.sub(rf"(?P<w>\bload of ){mark}", convert, re.I)

    def weight_of(match: re.Match[str]) -> str:
        return match["w"].lower().replace("weight", "mass") + convert(match).removeprefix(
            match["w"]
        )

    maker.marked.sub(
        rf"(?P<w>\bweight of (?:the |an? )?[a-z<>0-9]+ (?:is|=) ){mark}", weight_of, re.I
    )


_PARTS = {
    "half": 0.5, "third": 1 / 3, "quarter": 0.25, "fifth": 0.2, "sixth": 1 / 6, "eighth": 0.125,
    "tenth": 0.1, "twentieth": 0.05, "hundredth": 0.01, "twice": 2.0, "double": 2.0,
    "three times": 3.0, "four times": 4.0, "five times": 5.0, "ten times": 10.0,
}  # fmt: skip


def forces_as_weights(maker: Maker) -> None:
    """``a resistance equal to one tenth of its weight``: worked out when there is one mass."""
    words = "|".join(sorted(_PARTS, key=len, reverse=True))
    share = (
        rf"(?:(?P<n><[NX]\d+>)(?P<how> ?%| ?per ?cent| times)?|(?:one[- ]|an? )?(?P<w>{words})s?)"
        r"(?: of)? (?:its|the|her|his|their)(?: own| total)? weight\b(?: of (?:the )?[a-z]+)?"
    )
    text = maker.marked.text
    if not search(share, text, re.I):
        return
    masses = {q.value for q in maker.found if q.kind == "M" and q.value is not None}
    if len(masses) != 1:
        raise Unread("A force is given as a part of a weight. Write it in newtons.")
    mass = masses.pop() or 0.0

    def made(match: re.Match[str]) -> str:
        if match["w"]:
            part = _PARTS[match["w"].lower()]
        else:
            number = maker.found[int(match["n"][2:-1])]
            number.use = "part of the weight"
            part = number.value or 0.0
            if number.kind == "X" or (match["how"] or "").strip() in ("%", "per cent", "percent"):
                part /= 100
        size = float(f"{part * mass * (maker.g or 9.8):.10g}")
        maker.notes.append(f"“{match[0].strip()}” is {size:.4g} N, from W = m g.")
        return maker.mark("F", size, match.start(), match.end())

    maker.marked.sub(share, made, re.I)


def scales_to_forces(maker: Maker) -> None:
    """Scales that read kilograms show the force divided by g."""
    g = maker.g or 9.8

    def convert(match: re.Match[str]) -> str:
        old = maker.found[int(match[2])]
        old.use = "reading"
        assert old.value is not None
        force = float(f"{old.value * g:.12g}")
        maker.notes.append(f"A reading of {old.shown} means a force of {force:.4g} N.")
        return match[1] + maker.mark("F", force, match.start(2) - 2, match.end())

    maker.marked.sub(
        r"(\b(?:reads?|reading(?: (?:is|of|on the scales?(?: is)?))?|shows?|indicates?|registers?)"
        r"(?: a mass of)? )<M(\d+)>",
        convert,
        re.I,
    )


def masses_as_names(maker: Maker) -> None:
    """``m₁ = 4 kg``: the letter is a name for the block as much as for its mass."""

    def known(match: re.Match[str]) -> str:
        maker.found[int(match[2][2:-1])].letter = ""
        maker.found[int(match[2][2:-1])].note = "named by its mass"
        labels[match[1]] = match[2]
        return match[2]

    labels: dict[str, str] = {}
    maker.marked.sub(r"(?<![\w<])([mM][₀-₉]?) ?= ?(<M\d+>)", known)
    for label, mark in labels.items():
        # Later mentions repeat the mass, and so point at the same block.
        def again(match: re.Match[str], mark: str = mark) -> str:
            old = maker.found[int(mark[2:-1])]
            return maker.mark("M", old.value, match.start(), match.end())

        maker.marked.sub(rf"(?<![\w<]){label}(?![\w₀-₉>=/])(?! ?=)", again)
