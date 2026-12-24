"""What a question asks for, and the words that several parts of the reader look for."""

from __future__ import annotations

import re
from dataclasses import dataclass

from mechanicscanvas.domain.problem import ProblemError

from .words import ROD_WORDS, STRING, cut, listed, match_start, search, swap


@dataclass(frozen=True, slots=True)
class Fact:
    """One thing found in the text: where it stands and what it was taken to mean."""

    start: int
    end: int
    #: The words themselves, and their meaning in a few plain words ("mass of A: 5 kg").
    words: str
    means: str


class QuestionError(ProblemError):
    """The question could not be turned into a problem; the message says what is missing."""

    def __init__(self, message: str, facts: tuple[Fact, ...] = (), example: str = "") -> None:
        super().__init__(message)
        self.facts = facts
        #: A problem in the exact notation that is close to what was asked, to start from.
        self.example = example
        #: Whether the topic itself is outside this app, so that no example can help.
        self.unsupported = False
        #: Whether the example is what was read, and not only a pattern.
        self.read = False


# ----- What is asked for ---------------------------------------------------------------------

SURFACE = (
    r"(?:table|table-?top|floor|ground|surface|desk|bench|road|track|ice|snow|counter|"
    r"shelf|lawn|path|street|"
    r"pavement|driveway|runway|rail|rails|motorway|highway|level|horizontal|air track|"
    r"carpet|grass|sand|field|pond|lake|rink|warehouse|platform|deck|corridor|hallway|bar|plank)"
)
SLOPE = (
    r"(?:slope|incline|inclined plane|inclined surface|inclined track|ramp|plane|hill|"
    r"hillside|chute|slide|piste|wedge|roof|board|plank|driveway|embankment|bank|slipway|gradient|"
    r"(?:faces?|sides?)(?= of (?:an? |the )(?:[a-z]+ ){0,3}(?:wedge|prism|hill|ridge|roof)))"
)
_VERB = (
    r"(?:find|calculate|determine|work out|evaluate|compute|estimate|obtain|derive|"
    r"deduce|state|write(?: down)?|express|predict|establish|specify|confirm|"
    r"give|show that|prove that|show|prove|explain|describe|draw|sketch|verify|decide|"
    r"solve for|hence)"
)
CUE = re.compile(
    rf"(?:^|(?<=[,:;)] )|(?<=\band )|(?<=\bthen )|(?<=\bhence )|(?<=\bto )|(?<=\bplease )|"
    rf"(?<=\byou )|(?<=\balso )|(?<=\()|(?<=^\([a-z]\) )|(?<=\bjourney )|(?<=\bcase )|(?<=\bstage )|"
    rf"(?<=\bphase )|(?<=\bmotion ))"
    # "The brakes act on the engine and give a force of 20 N" asks for nothing.
    r"(?!(?<=\band )give (?:an?|the) (?!value|magnitude|direction|size|reason|expression|answer))"
    rf"{_VERB}\b"
    r"|\b(?:for |between |at |with )?which (?:[a-z]+ )?(?:mass|value|force|angle|speed|acceleration)\w*\b"
    r"|(?:\b(?:at|with|for|by|between|from|in|to|under|through|after) )?\b(?:what|how (?:far|"
    r"fast|long|much|many|large|high|big|hard|great|strong|heavy|quickly|steep|small|deep|tall))\b"
    r"|^\W*(?:does|will|is|do|can|would|are) "
)
_STOPS = re.compile(
    r"\b(?:that|which|when|if|needed|required|necessary|such|so|to|after|before|as|with|"
    r"by|from|during|exerted|"
    r"acting|at|given|assuming|while|until|just|must|should|can|will|does|do|would|for|in which)\b"
)
#: Patterns that need the whole phrase, tried first.
_ASK_WHOLE = (
    (
        "T",
        rf"\b(?:tensions?|thrusts?|forces?|compressions?|pull) (?:carried |transmitted )?(?:in|along|"
        rf"through|by) "
        rf"(?:the |each |this |that |a |both )?(?:[a-z]+ ){{0,3}}?(?:{STRING}|{ROD_WORDS})\b(?! of greatest)|"
        r"\b(?:coupling|tow-?bar|rope|cable|string|cord|rod) (?:force|tension|pull)\b",
    ),
    (
        "R",
        r"\b(?:force|reaction|load|thrust|push|pressure|pull|exert)\w*\b[^,]*\bpulley\b(?! (?:system|"
        r"moves|accelerat))|"
        r"\b(?:force|load|pull)\b[^,]* (?:on|in|by) the (?:hook|axle|bracket|clamp|support)\b|"
        r"\bpulley\b[^,]*\b(?:force|support|carry|bear|exert|load)\w*\b",
    ),
    ("k", r"(?:spring|force|stiffness) constant|\bstiffness|constant of the spring"),
    ("?natural length", r"(?:natural|unstretched|original|unloaded) length"),
    (
        "length",
        r"\blength of the spring|spring's (?:[a-z]+ )?length|"
        r"(?:total|new|full|stretched|overall|final|actual) length|how long (?:is|will|does|would) the spring|"
        r"^(?:the |its )?length ?$",
    ),
    (
        "x",
        r"\b(?:lower|free|bottom) end\b[^,]*\b(?:drop|move|go|sink|fall|come)|"
        r"\bextension|\bcompression of|\belongation|stretch|how "
        r"(?:much|far)[^,]*(?:extend|compress)",
    ),
    ("period", r"\bperiod\b|time (?:for|of) one"),
    ("between", r"angle between"),
    ("θ", r"\bangle|\binclination\b|\bsteep"),
    (
        "height",
        r"(?:greatest|maximum|max|total) height|how high|(?:greatest|maximum) distance [^,]*ris|"
        r"how (?:far|much)[^,]*\b(?:rises?|goes up|climbs?|moves? up(?:wards?)?)\b(?! the)",
    ),
    (
        "back",
        r"(?:speed|velocity|how fast)[^,]*(?:return|(?:comes|gets|is|arrives|slides|slid|falls) back|"
        r"starting point|on (?:its|the) way (?:back|down)|back (?:at|to|in|through|past)\b|"
        r"\b(?:through|past|at|to|reaches|by) (?!rest|a stop)(?:[a-z]+ ){1,3}again\b)",
    ),
    ("μ", r"\bcoefficients?\b|<K\d+>"),
    (
        "N",
        r"^(?:<B[\d*?]>|it|they) (?:read|show|say)\b|\b(?:upward )?push (?:of|from) the (?:floor|"
        r"ground|table|surface)|\bappears? to weigh|\bnormal\b|\breaction\b(?! "
        r"(?:between <B|of <B))|apparent weight|\breadings?\b|"
        r"scales? (?:read|show|say|"
        r"indicat|register|display)|\bscales?\b[^,]*\b(?:read|show|say|indicate|register|"
        r"display)|scale'?s? reading"
        r"|\bbalance\b[^,]*\b(?:reads?|shows?|says?|indicates?|registers?)\b"
        r"|\bforce\b[^,]*\b(?:by|from|of) the (?:floor|ground|table|surface|plane|slope|"
        r"seat|scales?|road|incline|"
        r"lift|elevator|ramp)\b|\bforce\b[^,]*\b(?:floor|ground|table|scales?|seat|lift|"
        r"elevator)(?: floor)? "
        r"(?:exerts?|applies|pushes)|\bforce\b[^,]*(?:on|against) the (?:floor|scales?|"
        r"ground|table|slope|plane)",
    ),
    (
        "N",
        r"how (?:hard|strongly) (?:is|does|do|will|would|must) the (?:floor|ground|table|surface|seat|scales?|"
        r"lift|elevator|slope|ramp)[^,]* push|how (?:hard|strongly)[^,]*<B\d>[^,]* press\w* (?:down )?on the",
    ),
    (
        "C",
        r"how (?:hard|strongly|much)[^,]*<B\d>[^,]*\b(?:push|press)\w* (?:back )?(?:on |against )?<B\d>|"
        r"how (?:hard|strongly)[^,]*(?:push|press)\w* (?:on |against )?(?:each other|one another)|"
        r"contact force|force (?:acting )?between|(?:force|reaction|push)[^,]*(?:each "
        r"other|one another|between <B|between them|"
        r"between the (?:two )?(?:blocks|boxes|crates|masses|particles|bodies)|"
        r"one [a-z]+ exerts|exerts on the other)|force[^,]*<B\d> (?:exerts?|applies|"
        r"apply|pushes|push)\b|"
        r"force[^,]*(?:exerted|applied|acting)? ?(?:by|on|of|from) <B\d>[^,]* (?:by|on|from) <B\d>",
    ),
    (
        "m",
        r"\b(?:values?|limits|range)\b[^,]{0,12} (?:can|could|may|must|should|might|for|of) (?:the )?"
        r"(?:(?:hanging )?mass )?(?:<[BM]\d>|[mM]\b)(?! of)|\brange of values of (?:<[BM]\d>|[mM]\b)",
    ),
    ("F", r"\bvalues? (?:can|could|may|must|might) <F\d+>"),
    (
        "m",
        r"\b(?:must|should|would|does|do) <[BM]\d> (?:have to |need to )?(?:be|weigh)\b|\bvalue of "
        r"<[BM]\d>|^(?:what is )?<[BM]\d>(?= if\b| when\b|"
        r"$)|<B\d>'s mass",
    ),
)
#: Patterns for the main word of the phrase.
_ASK_HEAD = (
    ("?resultant force", r"(?:net|resultant|unbalanced|overall) force|\bresultant\b"),
    ("f", r"force of (?:static |kinetic |dynamic )?friction|friction(?:al)? force|\bfriction\b"),
    ("T", r"\btensions?\b|(?:thrust|forces?|compression) in"),
    (
        "res",
        r"\bresistances?\b|resistive force|\bdrag\b|retarding force|resisting force|braking force|"
        r"resistance force",
    ),
    (
        "a",
        r"\baccelerations?\b|\bdecelerations?\b|\bretardation\b|\baccelerate|"
        r"how (?:quickly|rapidly|fast)[^,]*(?:speed(?:s|ing)? up|slow|gain|accelerat|pick)|rate of "
        r"change of (?:velocity|speed)",
    ),
    ("v", r"\bspeeds?\b|\bvelocit(?:y|ies)\b|how fast"),
    ("t", r"\btimes?\b|how long|\bduration\b|how many (?:seconds|minutes)"),
    (
        "s",
        r"\b(?:run|runway) (?:is|are) (?:needed|required|necessary)|\btake-?off run\b|"
        r"\blengths? of (?:the |a )?(?:runway|track|road|path|skid)\w*|\bdistances?\b|how (?:far|much "
        r"(?:further|farther|higher))|\b(?:further|farther|extra|"
        r"additional) (?:vertical )?height\b|\bdisplacement\b|how (?:deep|high)|\bdepth\b|\bheight of\b",
    ),
    ("m", r"\bmass(?:es)?\b|value of <B\d>|<M\d+>|how heavy"),
    ("m", r"\bweight\b"),
    ("W", r"\bwork\b"),
    ("?energy", r"\benerg(?:y|ies)\b"),
    ("?power", r"\bpower\b"),
    ("?momentum", r"\bmomentum\b|\bimpulse\b"),
    (
        "F",
        r"\blift (?:force|on|from)\b|\bupward lift\b|\bforces?\b|\bpull\b|\bpush\b|\bthrust\b|"
        r"\beffort\b|<F\d+>|how hard|\bload\b",
    ),
)


#: "in terms of m, M and g": the letters that an answer may use.
_SYMBOL = (
    r"(?:<[A-Z][\d*]+>|[a-zA-Z][₀-₉]?(?![\w'])|gravity|(?:the )?(?:fundamental|physical|given) "
    r"(?:constants?|quantities|symbols)|(?:the )?(?:masses|mass|weight|angle|force|coefficient)"
    r"(?: of [a-z]+)?(?= |,|$))"
)
TERMS = (
    rf",? ?\b(?:in terms of|as (?:an? )?functions? of|using(?: only)?)(?: only)? {_SYMBOL}"
    rf"(?:(?:,? and |, | or |,? and/or ){_SYMBOL})*"
    r"(?: only| alone)?(?:,? (?:as|where) (?:appropriate|needed|required|necessary|applicable))?,?"
)


@dataclass(slots=True)
class Ask:
    key: str
    #: "min", "max" or "".
    limit: str = ""
    #: The words of the request.
    words: str = ""
    marks: tuple[str, ...] = ()

    @property
    def side(self) -> str:
        """Which of the two coefficients of friction is meant: static or kinetic."""
        if self.key != "μ":
            return ""
        kinetic = search(r"\b(?:kinetic|dynamic|sliding)\b", self.words)
        return "k" if kinetic else "s" if search(r"\b(?:static|limiting)\b", self.words) else ""


def asks_in(request: str) -> list[Ask]:
    """The things one request asks for, in order."""
    request = swap(TERMS, " ", request)
    request = swap(
        r",? ?\bin terms of [^.]{0,40}?(?:,|\band) [^ ,]{1,5}, (?=(?:the|an?|its|expressions?)\b)",
        " ",
        request,
    )
    request = swap(
        r"\b(?:in terms of|as a function of|giving your answers?|give your answers?|correct to|to "
        r"(?:two|three|2|3|<N\d+>) (?:significant|decimal)|stating|leaving)\b.*$",
        "",
        request,
    )
    request = swap(
        r"\b(static|kinetic|dynamic|limiting) (?:friction )?and (?:of )?(static|kinetic|dynamic)\b",
        r"\1/\2",
        request,
    )
    # "Its acceleration if it does or the friction force if it does not": both are wanted.
    request = swap(
        r" if (?:<B[\d*]>|it|they|this|that) (?:does|do|slides?|moves?|slips?|is|will)(?: move| slip| "
        r"slide)?,? or ",
        " and ",
        request,
    )
    request = swap(r" {2,}", " ", request)
    # "The pull between the engine and <B0>" is one thing, not two.
    request = swap(
        r"\b(between (?:(?!<B|and\b)[^ ,]+ ){1,5})and (?=(?:the |an? )?(?:[a-z]+ )?<B)",
        lambda m: f"{m[1]}\x01 ",
        request,
    )
    found = []
    limit = ""
    for number, chunk in enumerate(
        cut(
            r"(?:(?<!<B\d>)|(?= and (?!<B\d>))),? and (?:hence |then |also )?|, (?:and )?|: |; |"
            r",? (?:together with|along with|as well as) ",
            request,
        )
    ):
        chunk = chunk.replace("\x01", "and")
        chunk = swap(rf"^[^\w<]*(?:\([a-z]+\) ?)?(?:{_VERB}(?:[: ]+|$))*", "", chunk).strip(" .?!")
        chunk = swap(
            r"^(?:an? |the )?(?:algebraic |simplified )?(?:expressions?|one|formulae?|"
            r"formulas|equations?) (?:for|giving) ",
            "",
            chunk,
        )
        if number and match_start(
            r"(?:given|if|assuming|when|where|while|provided|taking|using|modelling)\b", chunk
        ):
            break
        level = search(
            r"\b(?:(min\w*|least|smallest|lowest|lightest)|(max\w*|greatest|largest|"
            r"highest|biggest|heaviest|steepest))\b",
            chunk,
        )
        if level:
            limit = "min" if level[1] else "max"
        key = _ask_key(chunk)
        if key is None:
            continue
        marks = tuple(listed(r"<[A-Z][\d*]+>", chunk))
        found.append(Ask(key, limit if level or number == 0 else "", chunk, marks))
    return found


def _ask_key(chunk: str) -> str | None:
    lead = swap(
        r"^by (?=how much)|"
        r"^(?:at|with|for|by|between|from|in|to|under|through)? ?wh(?:at|ich) (?:is |are |was |"
        r"were |will be |must be |would be |should be |does |do )?",
        "",
        chunk,
    )
    # "Find a": single letters, except t and f, which could each mean two things.
    if match_start(r"T(?: (?:have|need|has) to be| must be| be\b| in the| for\b)", lead):
        return "T"
    letters = {"a": "a", "v": "v", "n": "N", "k": "k", "s": "s", "T": "T"}
    if lead.strip() in letters:
        return letters[lead.strip()]
    if match_start(
        r"how (?:quickly|rapidly|fast)\b[^,]*\b(?:accelerat|decelerat|slow|speed(?:s|ing)? up)",
        lead,
    ):
        return "a"
    if match_start(r"rate(?! (?:of|at))\b", lead):
        return "a"  # "... speeding up or slowing down, and at what rate?"
    if search(r"rate (?:at which|of)[^,]*(?:accelerat|decelerat|slow|speed)", lead):
        return "a"
    if match_start(
        r"(?:the )?(?:(?!total|least|max|min)[a-z]+ )?mass of (?:the |an? )?<B\d>", lead
    ):
        return "m"
    # What follows "where", "if" or "when" is given, not asked for.
    back = r"(?! (?:<B\d>|it|he|she) (?:returns|(?:gets|comes|is|arrives|slides) back|passes))"
    lead = cut(rf"\b(?:where|if|given|when{back})\b", lead)[0] or lead
    if search(r"\bforce\b|\breaction\b", lead) and search(r"\bfriction", lead):
        pass
    else:
        for key, pattern in _ASK_WHOLE:
            match = search(pattern, lead)
            if match and not search(r"<[A-Z]\d+>", lead[: match.start()] if key == "θ" else ""):
                # "The acceleration of the block down the 30° slope" is not about an angle.
                earlier = _head(lead[: match.start()])
                if earlier is None or key in ("R", "N", "C", "back", "between", "height"):
                    return key
    if search(r"\bcoefficients?\b", lead):
        return "μ"
    stop = _STOPS.search(lead, 1)
    head = lead[: stop.start()] if stop else lead
    return _head(head) or (
        _head(lead)
        if match_start(
            r"how|what|(?:the )?(?:[a-z]+ ){0,2}(?:values?|sizes?|magnitude|range|limits)\b", lead
        )
        else None
    )


def _head(text: str) -> str | None:
    best: tuple[int, int, str] | None = None
    for order, (key, pattern) in enumerate(_ASK_HEAD):
        match = search(pattern, text)
        if match and (best is None or (match.start(), order) < best[:2]):
            best = (match.start(), order, key)
    return best[2] if best else None


# ----- Situations that are not supported -----------------------------------------------------

_UNSUPPORTED = (
    (
        r"\bcollid|\bcollision|\bcoalesce|\brebound|(?<!complete )(?<!full )\bbounces?\b(?! (?:up|on the spring))|"
        r"\bbounced\b|\belastic(?:ally)? collision|\bimpulse\b|\bstick(?:s|ing)? together|"
        r"\bjoined together (?:after|on impact)|\block(?:s|ed)? together|\bon impact\b|\brecoil|"
        r"\b(?:runs?|ran|crash(?:es|ed)?|bumps?|smash(?:es|ed)?) into (?:an?|the|<B|another)|"
        r"\bembed|\bconservation of (?:linear )?momentum|\bexplo(?:des|sion)",
        "collisions and impulses",
    ),
    (
        r"\bcircular|\bin a circle|\borbit|\bcentripetal|\bcentrifugal|\brevolutions?\b|"
        r"\bbanked\b|\bconical\b|"
        r"\b(?:a?round|on|through|takes?|taking) (?:an? |the )?(?:[a-z]+,? ){0,3}(?:bend|curve|corner|hump)"
        r"(?! of (?:the )?(?:frame|picture|table|room))\b|\bpendulum|\bwhirl|\broundabout\b|"
        r"\bcarousel\b|\bturntable\b|"
        r"\bloop\b|\bferris\b|"
        r"\b(?:unbanked|flat|level) curve\b|\bradius of (?:curvature|the (?:bend|circle|curve))",
        "circular motion",
    ),
    (
        r"\bmoments? (?:about|of)\b|\btorques?\b|\btoppl|\btip(?:s|ping)? over|\btilt "
        r"over|\bladder\b|\bhinge|"
        r"\b(?:taking|principle of|using) moments\b|\bpivot|\bsee-?saw|\bfulcrum|\blever\b|"
        r"\b(?:two|the) supports,? (?:one )?at\b|\breactions? (?:at|of) (?:each|the|both|the two) "
        r"supports?\b|\bon two supports|\bmoment of inertia|\bangular (?:acceleration|velocity|speed)|"
        r"\broll(?:s|ing)? without (?:any )?(?:slip|slid)|"
        r"\bcentre of (?:mass|gravity) of the (?:rod|beam|ladder)|\buniform (?:rod|beam|"
        r"plank|ladder)",
        "moments, toppling and turning",
    ),
    (
        r"\bprojectile|\btrajectory|\bthrown (?:horizontally|at)|\blaunched at an angle|"
        r"\bfired (?:horizontally|at)|\bfires\b|\bangle of projection|\bflies? off|\bflying off|"
        r"\bflight\b|(?<!falls )(?<!falling )(?<!drops )(?<!fall )(?<!down )\bthrough the air\b|"
        r"\binto the air\b|\bcannon|"
        r"\bhorizontal(?:ly)? (?:distance|range)? ?(?:from|away from) the (?:foot|base|bottom|edge)|"
        r"\b(?:slid|roll|fall|run|go|driv|slip|push)\w* (?:off|over) (?:the |an? )?(?:[a-z]+ )?"
        r"(?:edge|end|table|bench|cliff|roof|desk|counter)\b|"
        r"\bleav\w+ the (?:[a-z]+ )?(?:edge|table|bench|cliff|roof|desk|ramp|slope|counter)\b|"
        r"\bfrom the (?:foot|base) of the (?:table|bench|cliff|building|desk|tower|counter)\b",
        "projectiles",
    ),
    (
        r"\bbuoyan|\bupthrust|\bimmersed|\bsubmerged|\bfloats?\b|\bdensity\b|\bviscosity|\bstokes",
        "forces in fluids",
    ),
    (r"\bmodulus of elasticity|\belastic (?:string|rope|cord|band)|\bbungee", "elastic strings"),
    (r"\belectric field|\bcharged?\b|\bmagnetic", "electric and magnetic forces"),
    (
        r"\bproportional to (?:the |its |his |her )?(?:square|speed|velocity)|\bvaries "
        r"(?:with|as)\b|\bvariable force|\bforce (?:[a-z]+ ){0,2}(?:increases|grows|decreases) "
        r"(?:steadily|uniformly|linearly|with)|\bas a function of (?:time|t|speed|position)\b",
        "forces that change with speed or time",
    ),
    (
        r"\bpulley (?:has|of|with) (?:a )?(?:mass|radius|moment)|\bmassive pulley|"
        r"\bpulley is not (?:light|massless)|\brough pulley|\bpulley of <B|\bheavy pulley",
        "pulleys with mass or friction",
    ),
    (
        r"\bovertak|\bcatch(?:es)? (?:up|it|the)\b|\b(?:when|where|until) (?:do )?they (?:meet|pass)",
        "one body catching up with another",
    ),
    (r"\bmechanical advantage|\bblock and tackle|\bpulley system with", "block-and-tackle systems"),
    (
        r"\bsprings? (?:is |are )?(?:connects?|connected|joins?|placed|attached|"
        r"compressed|fixed|joining|connecting)?"
        r" ?between (?:<B|the (?:two )?(?:blocks|masses|boxes|carts|trolleys))|"
        r"<B\d> (?:and|to) <B\d> (?:are |is )?(?:connected|joined|attached|coupled) by a spring",
        "springs between blocks",
    ),
    (
        r"\bwedge (?:is|that is|which is) (?:free|able) to (?:move|slide)|\bwedge (?:itself |then |now )?"
        r"(?:is (?:now |then )?(?:pushed|pulled|moved)|accelerates|moves|slides)|"
        r"\b(?:accelerat\w+|push\w*|pull\w*|mov\w+) (?:of )?the (?:smooth |rough )?wedge\b|"
        r"\b(?:slope|incline|ramp|wedge|plane) (?:itself )?(?:is |that is )?accelerat",
        "wedges that move",
    ),
)


def refuse_unsupported(text: str, *, gives_g: bool = False) -> None:
    for pattern, what in _UNSUPPORTED:
        if search(pattern, text):
            error = QuestionError(
                f"This looks like a question about {what}, which this app cannot solve."
            )
            error.unsupported = True
            raise error
    if search(r"\b(?:moon|mars|jupiter|another planet|a planet)\b", text) and not (
        gives_g or "gravity" in text
    ):
        raise QuestionError(
            "The question is not on Earth, so give the value of g, such as g = 1.6 m/s²."
        )
