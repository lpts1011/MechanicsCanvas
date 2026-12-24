"""Springs: what hangs from one, what bounces on one, and what is pulled along by one."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace

from mechanicscanvas.domain.problem import ProblemError
from mechanicscanvas.formatting import exact

from .notation import parse
from .reading_requests import SLOPE, SURFACE
from .reading_rows import Rows
from .reading_scene import STEADY, Motion, Row
from .words import COUNTS, MANY, NUM, STRING, Quantity, listed, match_start, search, sentences, swap

EXAMPLE = "ceiling — spring k = 200 N/m, stretched 10 cm — 2 kg hanging"
PULLED_EXAMPLE = "3 kg on floor, μ = 0.2, F = ? N right by spring 200 N/m, a = 2 m/s² right"
_METERS = (
    r"\bspring[- ](?:balances?|scales?|gauges?|meters?)\b|\bforce[- ]?met(?:er|re)s?\b|"
    r"\bnewton[- ]?met(?:er|re)s?\b"
)
_LOOSE = (
    r"\breleased?\b|\blets? go\b|\boscillat|\bperiod\b|\bvibrat|\bsimple harmonic|\bbob(?:s|"
    r"bing)\b|\bbounc"
)
_WAVES = r"(?:oscillations?|vibrations?|swings?|cycles?|bounces|periods)"


@dataclass(slots=True)
class Load:
    """What a spring carries at one moment, and how far it is stretched then."""

    body: int | None = None
    mass: float | None = None
    force: float | None = None
    #: The mark of a length and its size in metres as a stretch.
    mark: str = ""
    stretch: float | None = None
    #: Whether the words of this part speak about it.
    own: bool = False
    asked: bool = False

    @property
    def wanted(self) -> bool:
        """Whether its force is the unknown."""
        return self.force is not None and self.force < 0

    @property
    def known(self) -> bool:
        weighed = self.mass is not None or self.force is not None and not self.wanted
        return self.stretch is not None and weighed


class Springs(Rows):
    """Reads everything with a spring in it."""

    def spring(self) -> tuple[str, list[str]] | None:
        if not self.has(r"\bsprings?\b") and not self.marks("S"):
            return None
        if self.has(_METERS) and not self.marks("S") and not self.asked("x", "k", "length"):
            # A spring balance only shows a force.
            self._reword(_METERS, "force meter")
            if not self.has(r"\bsprings?\b"):
                return None
        if self.has(
            r"\bnot (?:attached|fixed|fastened|joined|connected)\b|\bleaves the spring|\bloses contact|"
            r"\blaunch|\bfired|\bdropped onto|\bfalls onto|\bslides into|\bhits (?:the|a) spring|"
            r"\bmoving (?:block|cart)|\b(?:onto|into|against) (?:a|the) (?:[a-z]+ )?spring"
        ):
            raise self.refuse(
                "Here a block stays attached to its spring: launching from a spring is not supported.",
                "wall — spring k = 200 N/m, compressed 10 cm — 2 kg on floor",
            )
        lettered = any(quantity.letter in ("k", "K") for quantity in self.words.quantities)
        lettered = lettered or self.has(r"\b(?:constant|stiffness)(?: of)? [kK]\b(?! ?=)")
        if lettered and not self.numbered("S") and (made := self._spring_in_letters()) is not None:
            return made
        if lettered and not self.numbered("S") and self.asked("k") is None:
            raise self.refuse(
                "Springs work with numbers here, not with letters. Put a number in the place of k.",
                EXAMPLE,
            )
        if self._pulls_along():
            return self._along()
        if len(self.things) > 1 and self.has(
            rf"\bpulley\b|\b{STRING}\b|\bjoined in\b|\btouching\b|\bon top of <B"
        ):
            raise self.refuse(
                "A spring can hold one block here, tied to a wall or a ceiling.", EXAMPLE
            )
        return self._attached()

    def _spring_in_letters(self) -> tuple[str, list[str]] | None:
        """``A mass m on a spring of stiffness k``: its stretch at rest and its period are formulas."""
        keys = list(dict.fromkeys(ask.key for ask in self.asks))
        if (
            len(self.things) != 1
            or not keys
            or not set(keys) <= {"x", "period"}
            or self.has(
                rf"\b(?:two|three|both|series|parallel|{SLOPE}|lift|elevator|half|twice|halved|doubled|pulled "
                r"by|friction|rough)\b(?!less)"
            )
            or any(self.numbered(kind) for kind in "LFVCTA")
            or any(ask.limit for ask in self.asks)
        ):
            return None
        typed = search(r"\b(?:[Cc]onstant|[Ss]tiffness)(?: of)? K\b", self.words.marked.original)
        letter = "K" if typed else "k"
        mass = self.mass(0)
        level = self.has(rf"\b{SURFACE}\b|\bhorizontal|\bfrictionless") and not self.has(
            r"\bhang\w*|\bhung\b|\bsuspended\b|\bvertical|\bceiling\b"
        )
        if level and "x" in keys:
            return None
        if level:
            return f"wall — spring k = {letter} — {mass} on floor", keys
        return f"ceiling — spring k = {letter} — {mass} hanging", keys

    def _reword(self, pattern: str, new: str) -> None:
        self.text = swap(pattern, new, self.text)
        self.own = swap(pattern, new, self.own)
        self.sentences = [self.text[a:b].strip() for a, b in sentences(self.text)]
        for ask in self.asks:
            ask.words = swap(pattern, new, ask.words)

    def solved(self, notation: str) -> dict[str, float]:
        """The answers of a problem in the exact notation, by their letters."""
        from .worked import solve

        try:
            g = self.words.g
            solution = solve(
                parse(notation + (f"; g = {exact(g)}" if g is not None and g != 9.8 else ""))
            )
        except ProblemError as error:
            raise self.refuse(str(error), notation) from None
        return {a.key: a.value for a in reversed(solution.answers) if a.value is not None}

    # ----- Pulled along by a spring ----------------------------------------------------------------

    def _in_lift(self) -> bool:
        return self.has(r"\b(?:lift|elevator)\b(?! force)")

    def _pulls_along(self) -> bool:
        if self.has(
            r"\b(?:other|far|one|opposite|left|right|upper|fixed) end (?:of [a-z ]{1,20})?(?:is "
            r")?(?:fixed|attached|"
            r"tied|fastened|anchored|clamped)|\boscillat|\bperiod\b|\bvibrat|\bsimple harmonic"
        ):
            return False
        moves = r"(?:pull|drag|draw|tow|haul|rais|lift|hoist|mov|accelerat|slid)\w*"
        by = self.has(
            rf"\b{moves}\b[^.;]{{0,90}}\b(?:by|with|using|through|via|by means of|on|from)(?: "
            rf"[a-z,]+){{0,6}} springs?\b|"
            rf"\bspring\b[^.;]{{0,60}}\b(?:pulls|drags|tows|draws|hauls|pulling|dragging|towing|used to|"
            rf"(?:is|are) (?:being )?used)\b|"
            rf"\b{moves} (?:on )?(?:the |a )?(?:free |other |far )?(?:end of )?(?:the|a) (?:[a-z]+ "
            rf"){{0,2}}spring\b"
        )
        hangs = self.has(r"\bhang\w*|\bhung\b|\bsuspended\b|\bceiling\b")
        if self._in_lift():
            return True
        if hangs or self.has(r"\breleased\b|\blet go\b"):
            return False
        moving = self.numbered("C") or self.has(STEADY)
        return bool(by or moving)

    def _along(self) -> tuple[str, list[str]]:
        """The spring is a rope that shows how hard it pulls: F = k x."""
        if self.has(r"\bcompress|\bsquash"):
            raise self.refuse(
                "A spring that pushes something along is not supported, only one that pulls.",
                PULLED_EXAMPLE,
            )
        loads, natural = self._lengths_of_spring()
        stretches = [mark for mark, _, _ in loads]
        if self.own and any(mark in self.own for mark in stretches):
            here = [load for load in loads if load[0] in self.own]
            if len(here) < len(loads):
                self.changed = True  # "... when it is stretched by 7.5 cm instead".
                for mark in stretches:
                    if mark not in self.own:
                        self.use(mark, "stretch at another moment")
            loads = here
        if len({size for _, size, _ in loads}) > 1:
            raise self.refuse(
                "The spring is stretched by two different lengths here. Ask about one of them at a time.",
                PULLED_EXAMPLE,
            )
        stretch = loads[0][1] if loads else None
        ask_k = self.asked("k") is not None
        k = None if ask_k else float(self._stiffness(PULLED_EXAMPLE))
        wants_x = self.asked("x", "length") is not None
        size = ""
        for mark, _, _ in loads:
            self.use(mark, "stretch of the spring")
        extra = ""
        if stretch is not None and k is not None:
            force = float(f"{k * stretch:.10g}")
            quantities = self.words.quantities
            quantities.append(Quantity("F", force, 0, 0, use="pull of the spring"))
            size = quantities[-1].shown
            self.note(f"The spring pulls with F = k x = {exact(k)} × {stretch:.6g} = {size}.")
            extra = f" the rope pulls <B0> along with <F{len(quantities) - 1}>."
        elif stretch is None and ask_k:
            raise self.refuse(
                "Give how far the spring is stretched to find its stiffness.", PULLED_EXAMPLE
            )
        length = self.asked("length") is not None
        for mark in [*stretches, *natural]:
            self.text = self.text.replace(mark, "some length")
            self.own = self.own.replace(mark, "some length")
        for mark in self.marks("S"):
            self.text = self.text.replace(mark, "some stiffness")
        self._reword(r"\bspring\b", "rope")
        for ask in self.asks:
            if ask.key in ("x", "length", "k"):
                ask.key, ask.words = "F", "the force"
        self.asks = [
            ask for n, ask in enumerate(self.asks) if ask.key not in [a.key for a in self.asks[:n]]
        ]
        if extra:
            self.text += extra
            if self.own:
                self.own += extra
            self.sentences.append(extra.strip())
        made = self._pulled_in_lift() if self._in_lift() else self._pulled()
        if made is None:
            raise self.refuse("Say what the spring pulls, and how it moves.", PULLED_EXAMPLE)
        text, keys = made
        pull = rf"\b[FPQX] = {swap(r'[.]', '[.]', size) if size else '[?] N'}"
        where = search(
            rf"{pull} (?:right|left|up|down|horizontal)"
            r"(?: at [\d.?]+°(?: (?:above|below)(?: the (?:slope|horizontal))?| to the (?:vertical|"
            r"horizontal))?)?",
            text,
        )
        if where is None:
            raise self.refuse(
                "I could not tell which force the spring gives in this question.", PULLED_EXAMPLE
            )
        if k is None:
            answers = self.solved(text)
            assert stretch is not None
            k = float(f"{answers['F'] / stretch:.6g}")
            self.note(
                f"The stiffness follows from the force: k = F/x = {answers['F']:.4g}/{stretch:.4g} = "
                f"{k:.4g} N/m. The line shows the spring with this value."
            )
        text = f"{text[: where.end()]} by spring {exact(k)} N/m{text[where.end() :]}"
        if wants_x or ask_k:
            keys = list(dict.fromkeys("x" if key == "F" else key for key in keys))
        if length and natural:
            rest = self.quantity(natural[0]).value or 0.0
            long = rest + self.solved(text)["x"]
            self.note(
                f"With its natural length the spring is then {rest * 100:.4g} cm + "
                f"{(long - rest) * 100:.4g} cm = {long * 100:.4g} cm long."
            )
        return text, keys

    def _pulled(self) -> tuple[str, list[str]] | None:
        return self.row() or self.single()

    def single(self) -> tuple[str, list[str]]:
        raise NotImplementedError

    def _lift_acceleration(self, found: Motion) -> str:
        raise NotImplementedError

    def _pulled_in_lift(self) -> tuple[str, list[str]]:
        """Something hangs from a spring in a lift: the spring gives it the lift's acceleration."""
        riders = [
            n for n, thing in enumerate(self.things) if thing.noun not in ("lift", "elevator")
        ]
        if len(riders) != 1:
            raise self.refuse(
                "Only one thing can hang from the spring in the lift here.",
                "2 kg hanging, F = ? N up by spring 200 N/m, a = 1.5 m/s² up",
            )
        way = self._lift_acceleration(self.motion())
        pulls = [m for m in self.numbered("F") if self.quantity(m).use == "pull of the spring"]
        said = f"F = {self.quantity(pulls[0]).shown if pulls else '? N'} up"
        thing = self.things[riders[0]]
        unknown = thing.mass is None or thing.mass.value is None
        head = "? kg" if unknown else self.mass(riders[0])
        if not pulls or unknown:
            if not way:
                raise self.refuse(
                    "Say how the lift moves: its acceleration, up or down, or that its speed is constant.",
                    f"{head}, F = ? N up by spring 200 N/m, a = 1.5 m/s² up",
                )
            said += f", {'constant speed up' if way == 'constant speed' else way}"
        self.note("What hangs in the lift moves exactly as the lift does.")
        keys = ["F" if key in ("T", "N") else key for key in self.finds()]
        return f"{head} hanging, {said}", keys

    # ----- Attached to a wall or a ceiling ----------------------------------------------------------

    def _attached(self) -> tuple[str, list[str]]:
        row = Row(0)
        slopes = self.slope_angles()
        weightless = not any(thing.mass for thing in self.things)
        if slopes:
            row.place, row.angle = "slope", self.use(slopes[0], "angle of the slope")
        elif weightless and (self.numbered("F") or self.asked("F")) and not self.asked("m"):
            row.place = "floor"  # Only a force and a spring.
        elif self.has(
            r"\bhang\w*|\bhung\b|\bsuspended\b|\bvertical|\bceiling\b|\bstands?\b|\bsupport"
        ):
            row.place = "hanging"
        elif self.has(rf"\b{SURFACE}\b|\bfrictionless|\bwithout friction"):
            row.place = "floor"
        else:
            self.note("The question does not say so, but it was read as hanging from the spring.")
            row.place = "hanging"
        self.frictions([row])
        if row.place != "hanging":
            self.assume_smooth([row])
        lengths, natural = self._lengths_of_spring()
        moved = self._moved_from_rest(lengths, row.place)
        lengths = [one for one in lengths if one[0] != moved]
        if self.numbered("V") or self.numbered("C"):
            raise self.refuse(
                "The speed or acceleration of a block on a spring cannot be used here. Give the "
                "stiffness, the stretch or the mass.",
                EXAMPLE,
            )
        loads = self._loads(lengths, row)
        return self._spring_problem(row, loads, natural, moved)

    def _spring_problem(
        self, row: Row, loads: list[Load], natural: list[str], moved: str
    ) -> tuple[str, list[str]]:
        ask_k = self.asked("k") is not None
        period = self._period()
        given = self._given_stiffness(row, loads)
        target = self._target(loads)
        keys = self._spring_keys(row)
        pair = next((load for load in loads if load.known and self._at_rest(load)), None)
        length = (
            f", natural length {exact(round((self.quantity(natural[0]).value or 0.0) * 100, 8))} cm"
            if natural
            else ""
        )

        def line(k: str, load: Load, *, stretch: bool, rest: str = "", more: str = "") -> str:
            tie = "ceiling" if row.place == "hanging" and load.force is None else "wall"
            pulled = f", {self._stretched(load.stretch, row)}" if stretch and load.stretch else ""
            return (
                f"{tie} — spring k = {k} N/m{pulled}{length if 'length' in keys else ''} — "
                f"{self._loaded(row, load)}{more}{rest}"
            )

        for mark in natural:
            self.use(mark, "natural length of the spring")
        if ask_k and given is None:
            if period:
                said = line("?", target, stretch=False, rest=f", period = {period}")
                if moved:
                    self._idle_amplitude(moved)
                return said, keys
            if pair is None:
                raise self.refuse(
                    "Give how far the spring stretches to find its stiffness.",
                    "ceiling — spring k = ? N/m, stretched 5 cm — 0.5 kg hanging, at rest",
                )
            first = line("?", pair, stretch=True, rest=", at rest")
            left = [key for key in keys if key != "k"]
            others = [load for load in loads if load is not pair]
            if left:
                stiff = self._from_pair(row, pair)
                second = others[-1] if others else replace(pair, stretch=None)
                if others or left != ["x"]:
                    text, wanted = self._second(line, exact(stiff), row, second, left, moved)
                    self.also.append(("then", f"{text}; find {' '.join(wanted)}"))
                    self.note(
                        "The stiffness comes first; the rest is a problem of its own with it."
                    )
            return first, ["k"]
        k = given
        if (
            k is None
            and pair is not None
            and row.place in ("hanging", "slope")
            or (k is None and pair is not None and pair.force is not None)
        ):
            assert pair is not None
            k = self._from_pair(row, pair)
            others = [load for load in loads if load is not pair]
            self.note(
                f"The first load gives the stiffness: k = F/x = {k:.4g} N/m. This problem uses it."
            )
            target = others[-1] if others else replace(pair, stretch=None)
        if k is None:
            raise self.refuse(
                "Give the stiffness of the spring, such as k = 200 N/m, or how far a known load "
                "stretches it.",
                EXAMPLE,
            )
        if period:
            if not self.asked("m"):
                raise self.refuse(
                    "The period is given, so ask for the mass or the stiffness.",
                    f"wall — spring k = {exact(k)} N/m — ? kg on floor, period = {period}",
                )
            if moved:
                self._idle_amplitude(moved)
            return line(
                exact(k), replace(target, mass=None), stretch=False, rest=f", period = {period}"
            ), keys
        return self._second(line, exact(k), row, target, keys, moved)

    def _at_rest(self, load: Load) -> bool:
        """Whether the load itself causes this stretch, and nobody pulls it there."""
        if load.force is not None:
            return True
        hung = self.has(
            r"\bhang\w*|\bhung\b|\bsuspend\w*|\bload\b|\b(?:stretches|extends|compresses|elongates|"
            r"lengthens)\b|"
            r"\bvertical\b|\bat rest\b|\bequilibrium\b|<B\d> on\b|\bunloaded\b|\bwith (?:an? )?<B"
        )
        pulled = search(
            r"\breleased\b|\blet go\b|\bpulled\b|\bfurther\b", self.sentence_of(load.mark)
        )
        return hung and pulled is None

    def _second(
        self,
        line: Callable[..., str],
        k: str,
        row: Row,
        load: Load,
        keys: list[str],
        moved: str,
    ) -> tuple[str, list[str]]:
        """The problem with a known stiffness."""
        loose = self.has(_LOOSE) and (
            search(_LOOSE, self.own) is not None or not self.own or bool(moved)
        )
        load = replace(load)
        if "m" in keys or load.mass is None and load.force is None:
            if load.stretch is None:
                raise self.refuse(
                    f"Give {'the mass that' if 'm' not in keys else 'how far what'} hangs from the "
                    f"spring{'' if 'm' not in keys else ' stretches it'}.",
                    f"ceiling — spring k = {k} N/m, stretched 10 cm — ? kg hanging, at rest",
                )
            load.mass = None
            return line(k, load, stretch=True, rest=", at rest"), keys
        if moved:
            size = self.quantity(moved).value or 0.0
            if row.place == "floor":
                self.use(moved, "stretch of the spring")
                load.stretch = size
            else:
                rest = self.solved(line(k, replace(load, stretch=None), stretch=False))["x"]
                self.use(moved, "stretch beyond the position of rest")
                load.stretch = float(f"{rest + size:.8g}")
                self.note(
                    f"At rest the spring is stretched {rest * 100:.4g} cm, so in all it is stretched "
                    f"{rest * 100:.4g} + {size * 100:.4g} = {load.stretch * 100:.4g} cm when it is let go."
                )
            return line(k, load, stretch=True), keys
        if load.wanted and load.stretch:
            return line(k, load, stretch=True, rest=", at rest"), keys
        if load.stretch is not None and load.force is not None:
            raise self.refuse(
                "The stiffness, the stretch and the force are all given. Say which value to find.",
                line("?", load, stretch=True, rest=", at rest"),
            )
        if load.stretch is not None:
            if "F" in keys and self.asked("F"):
                way = "down" if row.place == "hanging" else "right"
                return line(k, load, stretch=True, more=f", F = ? N {way}", rest=", at rest"), keys
            if not loose and not (keys and set(keys) <= {"period"}):
                raise self.refuse(
                    "Say what happens with the stretched spring: is the block released from there?",
                    line(k, load, stretch=True),
                )
            return line(k, load, stretch=True), keys
        return line(
            k,
            load,
            stretch=False,
            rest=", at rest" if "length" in keys and row.place == "slope" else "",
        ), keys

    def _loaded(self, row: Row, load: Load) -> str:
        where = {
            "floor": "on floor",
            "slope": f"on slope {row.angle}",
            "hanging": "hanging",
        }[row.place]
        if load.force is not None and load.mass is None:
            # Only a force pulls: any block can pass it on, for it is at rest on a smooth floor.
            self.note(
                "Only a force stretches the spring here. A 1 kg block on a smooth floor passes it on; "
                "its mass makes no difference."
            )
            size = "?" if load.wanted else exact(load.force)
            way = "left" if (load.stretch or 0) < 0 else "right"
            return f"1 kg on floor, F = {size} N {way}"
        body = load.body if load.body is not None else 0
        name = self.things[body].name if body < len(self.things) else ""
        mass = "? kg" if load.mass is None else f"{exact(load.mass)} kg"
        head = f"{name} = {mass}" if name else mass
        return ", ".join([f"{head} {where}", *self.friction_text(row)])

    def _stretched(self, size: float | None, row: Row) -> str:
        value = size or 0.0
        above = self.has(r"\bceiling\b|\bhangs?\b|\bhanging\b") and self.has(
            r"\breleased\b|\blet go\b"
        )
        if value < 0 and row.place == "hanging" and not above:
            self.note(
                "The block stands on the spring and squashes it. It is drawn hanging from the spring "
                "and stretching it, which gives the same numbers."
            )
            value = -value
        word = "stretched" if value > 0 else "compressed"
        return f"{word} {exact(float(f'{abs(value) * 100:.8g}'))} cm"

    def _spring_keys(self, row: Row) -> list[str]:
        keys = []
        for ask in self.asks:
            key = {"s": "x", "T": "F", "t": "period"}.get(ask.key, ask.key)
            if key == "f" and not self.friction_text(row):
                key = "N"
            if ask.key == "t" or search(r"\bfrequency\b", ask.words):
                self.note(
                    "The period is the time of one oscillation. Its inverse is the frequency, and n "
                    "oscillations take n times as long."
                )
            if key not in keys:
                keys.append(key)
        return keys

    def _target(self, loads: list[Load]) -> Load:
        """What the question is about: the load of its own words, or the last one."""
        own = [load for load in loads if load.own]
        asked = [load for load in loads if load.asked]
        open_ones = [load for load in loads if not load.known]
        for group in (own, asked, open_ones, loads):
            if group:
                return group[-1]
        return Load()

    def _given_stiffness(self, row: Row, loads: list[Load]) -> float | None:
        if self.numbered("S"):
            return float(self._stiffness(EXAMPLE))
        return None

    def _from_pair(self, row: Row, load: Load) -> float:
        """k from a load and the stretch it causes."""
        where = {"slope": f"on slope {row.angle}"}.get(row.place, "hanging")
        tie = "ceiling" if where == "hanging" else "wall"
        if load.force is not None:
            assert load.stretch
            return float(f"{load.force / abs(load.stretch):.8g}")
        size = f"{exact(float(f'{abs(load.stretch or 0.0) * 100:.8g}'))} cm"
        text = f"{tie} — spring k = ? N/m, stretched {size} — {exact(load.mass or 0.0)} kg {where}, at rest"
        return float(f"{self.solved(text)['k']:.8g}")

    def _idle_amplitude(self, mark: str) -> None:
        self.use(mark, "how far it was pulled aside")
        self.note("How far it is pulled aside makes no difference to the period.")

    # ----- The numbers of a spring --------------------------------------------------------------------

    def _lengths_of_spring(self) -> tuple[list[tuple[str, float, str]], list[str]]:
        """Every stretch as (mark, metres, its sentence), and the natural length if it is given."""
        natural: list[str] = []
        found: list[tuple[str, float, str]] = []
        for mark in self.numbered("L"):
            before, after = self.around(mark)
            sentence = self.sentence_of(mark)
            near = before[before.rfind("<L") + 1 :]
            if (
                search(
                    r"\b(?:without (?:an? |any )?(?:load|mass|weight)|natural|unstretched|"
                    r"original|unloaded|normal|relaxed|initial|unextended|free|"
                    r"usual)(?: [a-z]+){0,2}[^.<]{0,20}$",
                    near,
                )
                or match_start(
                    r" (?:long )?(?:when|with|if) (?:it is |there is )?(?:unstretched|unloaded|not stretched|"
                    r"nothing|no |relaxed|empty)",
                    after,
                )
                or search(
                    r"\b(?:nothing (?:attached|hanging|on)|no (?:load|mass|weight)|unloaded|without "
                    r"(?:a |any )?"
                    r"(?:load|mass|weight))[^<]*$",
                    near,
                )
                or search(r"\bfrom (?:a length of |its [a-z]+ length of )?$", near)
                and match_start(r" to ", after)
            ):
                natural.append(mark)
                continue
            if search(r"\b(?:string|rope|table|ramp|plane|slope)\b[^.<]{0,16}\blong\b", after[:30]):
                continue
            value = self.quantity(mark).value or 0.0
            whole = search(
                r"\b(?:length|long)\b[^.<]{0,30}$|\b(?:to|is(?: now)?|becomes|measures)(?: a (?:total "
                r")?length of)? ?$",
                near,
            ) or match_start(r" long\b", after)
            if match_start(r" (?:longer|shorter|more|further)\b", after):
                whole = None
            if search(
                r"\b(?:increas|decreas|chang|lengthen|shorten|extend|stretch)\w*[^.<]{0,16} by ?$",
                near,
            ):
                whole = None
            squashed = search(
                r"\bcompress\w*|\bsquash\w*|\bshorten\w*|\bpushed (?:in|towards|against)", sentence
            )
            if whole:
                if not natural:
                    natural = [
                        m
                        for m in self.numbered("L")
                        if m != mark
                        and search(
                            r"\b(?:natural|unstretched|original|unloaded|normal|relaxed)\b",
                            self.around(m)[0][-60:],
                        )
                    ]
                if not natural:
                    raise self.refuse(
                        "Give the natural length of the spring as well, or by how much it is stretched.",
                        EXAMPLE,
                    )
                rest = self.quantity(natural[0]).value or 0.0
                change = float(f"{value - rest:.10g}")
                self.note(
                    f"From {self.quantity(natural[0]).shown} to {self.quantity(mark).shown} is a "
                    f"{'stretch' if change > 0 else 'compression'} of {abs(change) * 100:.4g} cm."
                )
                found.append((mark, change, sentence))
            else:
                found.append((mark, -value if squashed else value, sentence))
        return found, natural[:1]

    def _moved_from_rest(self, lengths: list[tuple[str, float, str]], place: str) -> str:
        """``pulled down a further 3 cm and released``: measured from where it hangs at rest."""
        marks = []
        for mark, _, sentence in lengths:
            before, after = self.around(mark)
            further = search(
                r"\b(?:further|additional|another|extra|more)(?: distance)?(?: of)? ?$", before
            ) or match_start(r" (?:further|more|farther)\b", after)
            aside = search(
                r"\b(?:pull|push|displac|draw|mov|lift|rais|lower)\w*\b[^.<]{0,60}$|\bamplitude\b[^.<]{0,16}$",
                before,
            )
            level = match_start(
                r" (?:[a-z]+ ){0,3}?(?:below|above|from|beyond|past) (?:its |the |this )?(?:[a-z]+ "
                r")?(?:equilibrium|"
                r"rest|balance|mean)",
                after,
            )
            if (
                (
                    aside
                    and (further or level or place != "floor")
                    or level
                    and search(_LOOSE, self.text)
                )
                or aside
                and search(r"\bamplitude\b", before)
                or further
                and not search(r"\badd|\bhung|\bhang", sentence)
            ):
                marks.append(mark)
        if len(marks) > 1:
            raise self.refuse(
                "It is pulled aside by two different lengths. Ask about one of them at a time.",
                EXAMPLE,
            )
        return marks[0] if marks else ""

    def _loads(self, lengths: list[tuple[str, float, str]], row: Row) -> list[Load]:
        """What hangs on the spring, one after the other, each with its stretch."""
        sizes = {mark: size for mark, size, _ in lengths}
        masses = {n: thing.mass for n, thing in enumerate(self.things)}
        weighed = any(m is not None and m.value is not None for m in masses.values())
        forces = [] if weighed else self.numbered("F")
        loads: list[Load] = []
        current: Load | None = None

        def value_of(mark: str) -> float | None:
            if mark[1] == "F":
                return self.quantity(mark).value
            mass = masses.get(int(mark[2]))
            return mass.value if mass is not None else None

        for sentence in self.sentences:
            asking = any(ask.words and ask.words in sentence for ask in self.asks)
            own = bool(self.own) and sentence in self.own
            marks = list(dict.fromkeys(listed(r"<B\d>|<L\d+>|<F\d+>", sentence)))
            bodies = [
                m
                for m in marks
                if m[1] == "B" and value_of(m) is not None or m[1] == "F" and m in forces
            ]
            spans = [m for m in marks if m in sizes]
            replaced = search(
                r"\b(?:replac\w+|instead of|taken off|removed|in place of)\b", sentence
            )
            pairs = self._paired(sentence, bodies, spans)
            for body, span in pairs:
                if replaced and body and len(bodies) > 1 and span == "" and body == bodies[0]:
                    continue  # "The 2 kg mass is replaced by ...".
                value = value_of(body) if body else None
                force = body[:2] == "<F"
                index = int(body[2:-1]) if body and not force else None
                old = next(
                    (
                        load
                        for load in loads
                        if body
                        and (load.force if force else load.mass) == value
                        and value is not None
                    ),
                    None,
                )
                if (
                    body
                    and old is None
                    and search(
                        rf"\b(?:further|another|extra|additional|more)\b[^.<]{{0,24}}{body}|{body} "
                        rf"(?:more |is |are )*(?:added|"
                        rf"extra|more)|\badd\w*[^.<]{{0,24}}{body}",
                        sentence,
                    )
                ):
                    if current is None or current.mass is None or value is None:
                        raise self.refuse("Say what hung from the spring before.", EXAMPLE)
                    total = float(f"{current.mass + value:.10g}")
                    self.note(
                        f"With what was added, {exact(current.mass)} + {exact(value)} = {exact(total)} kg "
                        "hang from the spring."
                    )
                    value = total
                if body:
                    if force:
                        self.use(body, "force on the spring")
                    elif index is not None:
                        self.mass(index)
                if span:
                    self.use(
                        span,
                        "compression of the spring" if sizes[span] < 0 else "stretch of the spring",
                    )
                size = sizes.get(span)
                if body == "":
                    if (
                        current is not None
                        and current.stretch is None
                        and not (asking and self.asked("m"))
                    ):
                        current.stretch, current.mark = size, span
                        current.own |= own
                        continue
                    current = Load(mark=span, stretch=size, own=own, asked=asking)
                elif old is not None:
                    if size is not None and old.stretch is not None and old.stretch != size:
                        raise self.refuse(
                            "Two different stretches are given for the same load. Ask about one of "
                            "them at a time.",
                            EXAMPLE,
                        )
                    old.stretch = size if size is not None else old.stretch
                    old.own |= own
                    old.asked |= asking
                    current = old
                    continue
                else:
                    current = Load(
                        index,
                        None if force else value,
                        value if force else None,
                        span,
                        size,
                        own,
                        asking,
                    )
                loads.append(current)
            if not pairs and asking and self.asked("F") and not weighed and row.place == "floor":
                loads.append(Load(force=-1.0, asked=True, own=own))
        if weighed and self.numbered("F"):
            raise self.refuse(
                "A force besides the weight on something that hangs from a spring is not read from words.",
                "wall — spring k = 200 N/m — 2 kg on floor, F = 12 N right, at rest",
            )
        if self.asked("F") and not weighed:
            for load in loads:
                if load.force is None and load.mass is None:
                    load.force = -1.0
        return loads or [Load()]

    def _paired(self, sentence: str, bodies: list[str], spans: list[str]) -> list[tuple[str, str]]:
        """Which stretch belongs to which load of a sentence."""
        if len(bodies) == len(spans):
            return list(zip(bodies, spans, strict=True))
        if not bodies:
            return [("", span) for span in spans]
        place = {mark: sentence.find(mark) for mark in (*bodies, *spans)}
        owner = {span: min(bodies, key=lambda b: abs(place[b] - place[span])) for span in spans}
        if len(set(owner.values())) < len(spans):
            raise self.refuse(
                "It is not clear which load causes which stretch. Say it in two sentences.", EXAMPLE
            )
        back = {body: span for span, body in owner.items()}
        return [(body, back.get(body, "")) for body in bodies]

    def _period(self) -> str:
        """The time of one oscillation, given directly, counted, or as a frequency."""
        times = self.numbered("T")
        for mark in self.marks("X"):
            quantity = self.quantity(mark)
            typed = self.words.marked.original[quantity.start : quantity.end]
            number = search(NUM, typed)
            if search(r"(?i:hz|hertz)", typed) and number:
                size = float(number[0])
                self.use(mark, "frequency")
                self.note(
                    f"A frequency of {exact(size)} Hz means a period of 1/f = {1 / size:.4g} s."
                )
                return f"{exact(float(f'{1 / size:.8g}'))} s"
        if not times:
            return ""
        if len(times) > 1:
            raise self.refuse("Two different times are given. Keep the one for the oscillations.")
        mark = times[0]
        sentence = self.sentence_of(mark)
        counted = search(
            rf"(<N\d+>) (?:times|(?:[a-z]+ ){{0,2}}{_WAVES})\b", sentence
        ) or self.find(rf"(<N\d+>) (?:[a-z]+ ){{0,2}}{_WAVES}\b")
        value = self.quantity(mark).value or 0.0
        if counted:
            many = self.quantity(counted[1]).value or 1.0
            self.use(counted[1], "number of oscillations")
            shown = self.use(mark, "time of all of them")
            each = float(f"{value / many:.8g}")
            self.note(f"One oscillation takes {shown}/{exact(many)} = {each:.4g} s.")
            return f"{exact(each)} s"
        if not search(
            rf"\bperiod\b|\b(?:one|each|every|single|complete|full)(?: [a-z]+){{0,2}} {_WAVES}|\bevery\b|"
            r"\bback and forth|\bup and down|\bthere and back",
            sentence,
        ):
            raise self.refuse(
                f"Say what the {self.quantity(mark).shown} is: the time of one oscillation, or of how many?",
                "wall — spring k = ? N/m — 0.5 kg on floor, period = 0.8 s",
            )
        return self.use(mark, "period")

    def _equal_springs(self, mark: str, number: int, beside: bool) -> str:
        """Three or more springs of the same stiffness, as the one spring that can stand for them."""
        one = self.quantity(mark).value or 0.0
        self.use(mark, "stiffness of each spring")
        ask = self.asked("x")
        if ask is not None and not beside and search(r"\beach\b", ask.words):
            self.note(
                "Each of the springs joined end to end carries the whole load, so one is drawn."
            )
            return exact(one)
        whole = float(f"{one * number if beside else one / number:.10g}")
        way = "side by side" if beside else "end to end"
        self.note(f"{number} equal springs {way} act like one with k = {whole:.4g} N/m.")
        return exact(whole)

    def _stiffness(self, example: str) -> str:
        """The stiffness, for two springs together the one of a single spring in their place."""
        marks = self.numbered("S")
        if self.own and len(marks) > 1 and self.marks("S", self.own):
            for mark in marks:
                if mark not in self.own:
                    self.use(mark, "stiffness of another spring")
            marks = [mark for mark in marks if mark in self.own]
        if not marks:
            raise self.refuse("Give the stiffness of the spring, such as k = 200 N/m.", example)
        pair = self.has(
            r"\b(?:two|both|pair of|each of the|twin)(?: of the)? (?:[a-z]+,? ){0,4}?springs\b|"
            r"\bidentical springs\b"
        )
        told = self.find(rf"\b({MANY})(?: of the)? (?:[a-z]+,? ){{0,4}}?springs\b")
        number = COUNTS[told[1]] if told else 2
        if len(marks) == 1 and told is None and not self.has(r"\b(?:both|pair|twin|each of the)\b"):
            pair = False  # "identical springs", and nobody says how many.
        beside = self.has(
            r"\bside by side|\bin parallel|\bparallel springs|\beach (?:one |spring )?(?:supports?|carries|"
            r"holds|bears|takes) half|\bshare\w* (?:the|its) (?:load|weight)|\bnext to each other"
        )
        chained = self.has(
            r"\bend to end|\bin series|\bone (?:below|under|after|beneath) the other|\bhung from the (?:end|"
            r"bottom) of the first|\bone after"
        )
        pair = pair or (beside or chained) and self.has(r"\btwo\b|\beach\b|\bboth\b")
        if len(marks) > 2 or len(marks) == 2 and number > 2:
            raise self.refuse("Two springs are the most that can be read.", example)
        if len(marks) == 1:
            if not pair:
                if self.has(r"\bsprings\b") and not self.has(r"\bof springs\b"):
                    if number > 2 and (beside or chained) and beside != chained:
                        return self._equal_springs(marks[0], number, beside)
                    raise self.refuse(
                        "Say how many springs there are, and whether they are joined end to end or side by side.",
                        example,
                    )
                return self.use(marks[0], "stiffness of the spring").removesuffix(" N/m")
            if beside == chained:
                raise self.refuse(
                    f"Say whether the {told[1] if told else 'two'} springs are joined end to end or side by side.",
                    example,
                )
            if number > 2:
                return self._equal_springs(marks[0], number, beside)
            one = two = self.quantity(marks[0]).value or 0.0
            self.use(marks[0], "stiffness of each spring")
        else:
            one, two = (self.quantity(mark).value or 0.0 for mark in marks)
            for mark in marks:
                self.use(mark, "stiffness of a spring")
        if chained and not beside:
            ask = self.asked("x")
            if ask is not None and search(r"\beach\b", ask.words) and one == two:
                self.note(
                    "Each of two springs joined end to end carries the whole load, so one is drawn."
                )
                return exact(one)
            both = float(f"{one * two / (one + two):.10g}")
            self.note(
                f"Springs joined end to end act like one with k = k₁k₂/(k₁ + k₂) = {both:.4g} N/m."
            )
        elif beside:
            both = one + two
            self.note(
                f"Springs side by side act like one with k = k₁ + k₂ = {both:.4g} N/m, and stretch by the "
                "same length."
            )
        else:
            raise self.refuse(
                "Say whether the two springs are joined end to end or side by side.", example
            )
        return exact(both)
