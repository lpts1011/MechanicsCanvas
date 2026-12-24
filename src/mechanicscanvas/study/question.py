"""Read an ordinary homework question and turn it into a problem.

``words.py`` first marks every quantity and every body of the text. Here the marked text is
split into its parts, each part is read by the first situation that fits (a lift, a stack, a
row of blocks...), and the result is written in the exact notation and solved once as a check.
A wrong reading is far worse than none: whatever is not used is reported, and whatever is
unclear is refused with a hint and the closest set-up (``reading_example.py``).

The other files, in the order in which a text passes through them: ``reading_layout.py`` finds
the parts, ``reading_numbers.py`` marks quantities, ``reading_counts.py`` adds up several things
of one mass, ``reading_bodies.py`` marks bodies,
``reading_parts.py`` splits parts and carries changed values over, ``reading_requests.py`` knows
what is asked for, and ``reading_scene.py`` with ``reading_rows.py``, ``reading_springs.py``,
``reading_points.py`` (ropes and forces that meet at a point), ``reading_special.py`` and
``reading_single.py`` build the problem.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

from mechanicscanvas.domain.problem import PULLEY, Place, Problem, ProblemError
from mechanicscanvas.domain.special import Carried, Knot, Lift, Stack
from mechanicscanvas.formatting import exact

from .notation import Case, parse, parse_with_notes, write
from .reading_bodies import mark_words
from .reading_check import Told, look_again
from .reading_counts import left_alone
from .reading_example import closest, in_metric
from .reading_parts import (
    ADDED,
    CHANGE,
    EXCHANGED,
    FACTORS,
    SCALED,
    Part,
    changed_text,
    first_and_then,
    force_moved,
    has_request,
    letters_settled,
    split_parts,
    without_chatter,
)
from .reading_requests import Fact, QuestionError, asks_in, refuse_unsupported
from .reading_scene import REMOVED, SLIP, STEADY
from .reading_single import Situation
from .solution import Solution
from .words import (
    COUNTS,
    Marked,
    Quantity,
    Words,
    listed,
    match_start,
    search,
    swap,
)


@dataclass(frozen=True, slots=True)
class Reading:
    case: Case
    notation: str
    facts: tuple[Fact, ...] = ()
    #: What had to be assumed or converted, for the reader to confirm.
    notes: tuple[str, ...] = ()
    #: Further parts of the question, as (label, notation): ("b", "20 kg on floor, F = 100 N").
    others: tuple[tuple[str, str], ...] = ()
    #: The label of the part that ``notation`` answers, if the question gives it one.
    first: str = ""
    #: What was assumed for the first part only; ``notes`` has these too.
    own_notes: tuple[str, ...] = ()
    #: The question gives its own g, which then wins over the reader's setting.
    gives_g: bool = False


def understand(text: str) -> Reading:
    """Read either the exact notation or a question in ordinary words."""
    try:
        case, notes = parse_with_notes(text)
    except ProblemError:
        if _is_notation(text):
            raise
    else:
        gives_g = search(r"[;,]\s*g\s*=", text) is not None
        return Reading(case, write(case), (), notes, gives_g=gives_g)
    return read_question(text)


def _is_notation(text: str) -> bool:
    """Whether a text that does not parse was still meant as the exact notation."""
    prose = listed(
        r"\b(?:the|of|is|are|by|that|which|its|it|what|how|calculate|determine|between|"
        r"with|find the|has|rests|placed|pulled|pushed|connected|acts|an)\b",
        text,
        re.I,
    )
    if len(prose) >= 3:
        return False
    if search(r"—|–|--|→|->", text):
        return True
    if (
        match_start(r"\s*(?:\w{1,3}\s*[:=]\s*)?(?:\?|[\d.]+)\s*(?:kg|g|t)\b", text)
        and len(prose) < 2
    ):
        return not search(r"\b(?:find the|what|how|calculate|determine)\b", text, re.I)
    return len(text.split()) < 6 and len(prose) < 2


# ----- The whole question ------------------------------------------------------------------------------


@dataclass(slots=True)
class _Found:
    label: str
    notation: str
    finds: list[str]
    scene: Situation


def read_question(text: str) -> Reading:
    """Turn a question in words into a problem, or raise QuestionError with what is missing."""
    try:
        words = mark_words(text)
    except QuestionError:
        raise
    except ProblemError as error:
        raise QuestionError(str(error), example=_starting_point(text, None, "")) from None
    try:
        return _Reader(text, words).read()
    except QuestionError as error:
        forgotten = left_alone(
            words.crowds, words.things, words.quantity, words.g or 9.8, failed=True
        )
        if forgotten and not error.unsupported:
            # Whatever went wrong first, this has to be settled before anything can be read.
            error.args = (forgotten,)
        if not error.facts:
            error.facts = _facts(text, words, {})
        if not error.unsupported:
            error.example = _starting_point(text, words, error.example, read=error.read)
        raise
    except (IndexError, KeyError, ValueError, AssertionError) as error:
        # Never let odd wording end in a crash; the cause stays attached for whoever looks into it.
        raise QuestionError(
            "I could not make sense of this question. Try shorter sentences, or the exact notation.",
            _facts(text, words, {}),
            _starting_point(text, words, ""),
        ) from error


def _starting_point(text: str, words: Words | None, found: str, *, read: bool = False) -> str:
    """The closest set-up in the exact notation, for the student to correct."""
    if words is None:
        try:
            words = mark_words(in_metric(text))
        except ProblemError:
            return closest(Words(Marked(""), [], []), "", found)
    made = closest(words, without_chatter(words.text), found, read=read)
    if words.g is not None and words.g != 9.8 and "g =" not in made:
        made += f"; g = {exact(words.g)}"
    return made


@dataclass(slots=True)
class _Exchange:
    """``The 2 kg mass is replaced by one of 4 kg``: from that part on, one body has a new mass."""

    before: Words
    after: Words
    old: int
    new: int
    done: bool = False

    @classmethod
    def found(cls, words: Words, text: str) -> _Exchange | None:
        match = search(EXCHANGED, text)
        more = search(ADDED, text) if match is None else None
        if match is None and more is None or search(r"\bsprings?\b", text):
            return None
        if match is not None:
            old, new = (
                int(n) for n in ((match[1], match[2]) if match[1] else (match[4], match[3]))
            )
        else:
            assert more is not None
            new, old = (int(n) for n in more.groups() if n)
            if not has_request(text[: more.start()]):
                return None
        last = len(words.things) - 1
        if new != last or old == new or words.things[new].mass is None:
            return None
        kept = words.things[:last]
        mass = words.things[new].mass
        first = kept[old].mass
        if more is not None and mass is not None:
            if first is None or first.value is None or mass.value is None:
                return None
            total = float(f"{first.value + mass.value:.10g}")
            mass = Quantity("M", total, mass.start, mass.end, use="mass with what was added")
            words.quantities.append(mass)
        changed = [replace(thing, mass=mass) if n == old else thing for n, thing in enumerate(kept)]
        return cls(replace(words, things=kept), replace(words, things=changed), old, new)

    def words(self, part: Part) -> Words:
        if search(EXCHANGED, part.text) or search(ADDED, part.text):
            self.done = True
            part.text = swap(
                rf"(?:,? ?\b(?:if|when|after) )?(?:{EXCHANGED}|{ADDED})[.,]?", " ", part.text
            ).strip()
        if self.done:
            part.text = part.text.replace(f"<B{self.new}>", f"<B{self.old}>")
        return self.after if self.done else self.before


class _Reader:
    def __init__(self, original: str, words: Words) -> None:
        self.original = original
        self.words = words
        self.notes = list(words.notes)

    def read(self) -> Reading:
        text = without_chatter(self.words.text)
        refuse_unsupported(text, gives_g=self.words.g is not None)
        stem, parts = split_parts(text)
        if len(parts) == 1 and search(r"applied first to <B\d>", text):
            stem, parts = first_and_then(text)
        found: list[_Found] = []
        problems: list[tuple[str, QuestionError]] = []
        used: dict[int, str] = {}
        together: QuestionError | None = None
        whole_part: _Found | None = None
        if self._one_problem(stem, parts):
            try:
                whole = " ".join([stem, *(part.text for part in parts)])
                whole_part = self._part("", whole, "", [], [])
                if not whole_part.scene.dropped:
                    return self._reading([whole_part], used | whole_part.scene.used, False)
            except QuestionError as error:
                together = error
        exchange = _Exchange.found(self.words, text)
        for part in parts:
            if exchange is not None:
                self.words = exchange.words(part)
                if exchange.done and part.label:
                    self.notes.append(f"Part ({self._typed(part.label)}) uses the new mass.")
            try:
                common, part.text = letters_settled(self.words, stem, part.text)
                scaled = self._learnt_scaled(found, common, part.text)
                changed = scaled or changed_text(self.words, common, part.text)
                if changed is not None and not found and changed[0] == common:
                    changed = None  # Nothing came before that could have changed.
                if changed is None and found and (moved := force_moved(common, part.text)):
                    common, said = moved
                    if not asks_in(said):
                        # "Then find it if ...": the same request again.
                        said = parts[len(found) - 1].text
                    changed = common, said
                if changed is not None:
                    if found and part.label:
                        self.notes.append(
                            f"Part ({self._typed(part.label)}) uses the changed value."
                        )
                    stem, said = changed
                    common = stem
                else:
                    said = part.text
                # After a change, what the earlier parts asked no longer holds.
                before = [] if changed is not None and found or common != stem else parts
                made = self._part(common, said, part.label, before, found, changed is not None)
            except QuestionError as error:
                problems.append((part.label, error))
                continue
            twin = next((one for one in found if one.notation == made.notation), None)
            if (
                twin is not None
                and set(made.finds) <= set(twin.finds)
                and search(rf"{CHANGE}|\bopposite\b", part.text)
            ):
                same = QuestionError("I could not see what is different here from the part before.")
                problems.append((part.label, same))
                continue
            found.append(made)
            used |= made.scene.used
        if whole_part is not None and len(found) < len(parts):
            return self._reading([whole_part], used | whole_part.scene.used, False)
        if problems and parts[0].label == "1" and "a" not in self.words.labels:
            later = " ".join(part.text for part in parts[1:])
            if not search(rf"<[MFAKCV]\d+>|{SCALED}|{REMOVED}", later):
                # Nothing new was said, so it may still be one situation told in two sentences.
                try:
                    alone = self._part("", text, "", [], [])
                    if not alone.scene.dropped:
                        return self._reading([alone], used | alone.scene.used, False)
                except QuestionError:
                    pass
        if not found:
            raise together or problems[0][1]
        for label, problem in problems:
            self.notes.append(
                f"Part ({self._typed(label)}) was not read: {problem}"
                if label
                else f"One part was not read: {problem}"
            )
        return self._reading(found, used, bool(problems))

    def _typed(self, label: str) -> str:
        """A label as the question has it: parts numbered 1), 2) are (a), (b) inside the reader."""
        return self.words.labels.get(label, label)

    def _one_problem(self, stem: str, parts: list[Part]) -> bool:
        """Whether all parts ask about the same situation, so that they can be read together."""
        if len(parts) < 2 or parts[0].label == "1":
            return False
        if any(search(EXCHANGED, part.text) or search(ADDED, part.text) for part in parts):
            return False
        if search(REMOVED, stem) and len(parts) > 1:
            return False  # Some parts are about the time before, others about the time after.
        if search(r"<S\d+>|\bspring\b", stem) and any("<L" in part.text for part in parts):
            return False  # Another stretch is another moment.
        moment = (
            r"\bwhile\b|\b(?:during|in|for) (?:the|its) (?:first|second|third|last|final|next)\b"
        )
        if sum(search(moment, part.text) is not None for part in parts) > 1:
            return False  # Every part is about its own moment.
        seen = {(q.kind, q.value) for q in self._quantities(stem)}
        extra: dict[str, set[float | None]] = {"T": set(), "L": set()}
        for part in parts:
            if search(rf"{CHANGE}|{STEADY}|{SLIP}|{REMOVED}|\bif\b|\bsuppose\b", part.text):
                return False
            for quantity in self._quantities(part.text):
                if (quantity.kind, quantity.value) in seen:
                    continue
                if quantity.kind not in extra:
                    return False
                extra[quantity.kind].add(quantity.value)
        return sum(len(values) for values in extra.values()) <= 1

    def _quantities(self, text: str) -> list[Quantity]:
        return [self.words.quantity(mark) for mark in listed(r"<[A-Z]\d+>", text) if mark[1] != "B"]

    def _part(
        self,
        stem: str,
        said: str,
        label: str,
        parts: list[Part],
        found: list[_Found],
        changed: bool = False,
    ) -> _Found:
        """Read one part with the common text, and with the earlier parts if it needs them."""
        attempts = [(f"{stem} {said}", len(stem))]
        place = next((n for n, part in enumerate(parts) if part.label == label), 0)
        earlier = " ".join(part.text for part in parts[:place])
        running = bool(stem) and stem[-1] not in ".?!"
        if stem and (
            not has_request(said) or running and match_start(r"(?:is|are|has|does) ", said)
        ):
            # "Find the force when the lift (a) moves up steadily, (b) ...": the request comes first.
            attempts = [(f"{stem} {said}", 0)]
        elif earlier:
            attempts.append((f"{stem} {earlier} {said}", len(stem) + 1 + len(earlier)))
            attempts.append((f"{stem} {earlier} {said}", 0))
        learnt = self._learnt(found)
        known = r"<K\d+>|\bsmooth\b|\bfrictionless|\bno friction"
        where = f"{stem} {said}"
        if "<F" in learnt:
            # Only after a change of the pull: the resistance itself may be asked for again.
            same = search(
                r"\b(?:same|unchanged|constant|as before|still|does not change|do not change)\b",
                said,
            ) and search(r"\b(?:resist\w*|drag|friction\w*)\b", said)
            known = r"(?!)" if same else r"\b(?:resist\w*|drag|friction\w*)\b"
            where = said
            pulled = any(m not in stem for m in listed(r"<F\d+>", said))
            learnt = learnt if changed or same or pulled or search(REMOVED, said) else ""
        if learnt and not search(known, where):
            attempts.insert(0, (f"{stem} {learnt} {said}", len(stem) + 1 + len(learnt)))
        rubs = [
            sentence
            for part in parts[:place]
            for mark in dict.fromkeys(listed(r"<K\d+>", part.text))
            if self.words.quantity(mark).value is not None
            for sentence in [f"the coefficient of friction is {mark}."]
        ]
        if (
            rubs
            and not learnt
            and not search(r"<K\d+>|\bsmooth\b|\bfrictionless|\bno friction", where)
        ):
            # "(a) ... if μs = 0.3?": the surface stays as rough in the next part.
            attempts.insert(
                0, (f"{stem} {' '.join(rubs)} {said}", len(stem) + 1 + len(" ".join(rubs)))
            )
        first: QuestionError | None = None
        fresh = bool(found) and any(m not in stem for m in listed(r"<F\d+>", said))
        fresh = fresh and any(ask.key == "a" for ask in asks_in(said[said.find("what") :]))
        for n, (whole, ask_from) in enumerate(attempts):
            try:
                scene = Situation(self.words, whole, ask_from if label else 0)
                if learnt and learnt in whole:
                    what = "resistance" if "<F" in learnt else "coefficient of friction"
                    scene.note(f"The {what} found in the earlier part is used here.")
                scene.later = bool(found)
                scene.changed = changed or fresh
                scene.own = said if label and stem else ""
                notation, finds = scene.read()
                self._check(notation, scene, finds)
                if scene.late:
                    self._afterwards(scene, whole)
                if scene.dropped and n and ask_from == 0:
                    # Only what the earlier parts ask for could be answered.
                    raise _with_reading(
                        f"I could not see how to work out the {scene.dropped[0]} from what is given.",
                        notation,
                    )
                return _Found(label, notation, finds, scene)
            except QuestionError as error:
                first = first if first is not None and not (learnt and n == 1) else error
        assert first is not None
        raise first

    def _afterwards(self, before: Situation, whole: str) -> None:
        """``How fast is it when the rope breaks, and how far does it go on?``: a second problem."""
        scene = Situation(self.words, whole)
        scene.asks = before.late
        scene.own = " ".join(ask.words for ask in before.late)
        try:
            notation, finds = scene.read()
            self._check(notation, scene, finds)
        except QuestionError as error:
            before.note(f"What happens after the force has ended was not read: {error}")
            return
        before.used |= scene.used
        before.also.append(("afterwards", f"{notation}; find {' '.join(finds)}"))
        for note in scene.notes:
            before.note(note)

    def _learnt_scaled(self, found: list[_Found], stem: str, said: str) -> tuple[str, str] | None:
        """``If the resistance were halved``, when the resistance was found in the part before."""
        match = search(
            rf"(?:\b(?:if|when|suppose|now) )?(?:the |this )?(?:[a-z]+ )?\b(?:resist\w*|friction\w*|drag)\b"
            rf"[^.<,]{{0,40}}?\b({'|'.join(FACTORS)})\b,?",
            said,
        )
        if match is None or search(r"<[FK]\d+>", stem):
            return None
        learnt = self._learnt(found)
        if "<F" not in learnt:
            return None
        old = self.words.quantities[-1]
        old.value = float(f"{(old.value or 0.0) * FACTORS[match[1]]:.6g}")
        self.notes.append(f"The resistance found before is {match[1]} to {old.shown}.")
        rest = f"{said[: match.start()]}{said[match.end() :]}".strip()
        return stem, f"{learnt} {rest}"

    def _learnt(self, found: list[_Found]) -> str:
        """What an earlier part has worked out and a later one may need: friction or resistance."""
        for one in found:
            value = one.scene.answers.get("μ")
            if value is None:
                continue
            quantities = self.words.quantities
            quantities.append(
                Quantity("K", float(f"{value:.4g}"), 0, 0, use="found in an earlier part")
            )
            return f"the coefficient of friction is <K{len(quantities) - 1}>."
        for one in found:
            value = one.scene.answers.get("R")
            if not value or not search(r"(?:resistance|friction) = \? N", one.notation):
                continue
            quantities = self.words.quantities
            quantities.append(
                Quantity("F", float(f"{value:.6g}"), 0, 0, use="found in an earlier part")
            )
            return f"there is a resistance of <F{len(quantities) - 1}>."
        return ""

    def _check(self, notation: str, scene: Situation, finds: list[str]) -> None:
        """Solve it once: a reading that cannot be solved is not worth showing."""
        from .worked import solve

        try:
            asked = f"; find {' '.join(finds)}" if finds else ""
            case, notes = parse_with_notes(self._with_g(notation) + asked)
            solution = solve(case)
        except ProblemError as error:
            raise _with_reading(str(error), notation) from None
        for note in notes:
            scene.note(note)
        answers = {answer.key for answer in solution.answers}
        if "φ" in answers:
            answers.add("θ")  # The angle of a force, not of a slope.
        scene.answers = {a.key: a.value for a in reversed(solution.asked)}
        if isinstance(case, Problem) and case.given is not None and case.given.kind == "rest":
            # "Find the acceleration" of something at rest belongs to another moment.
            answers.discard("a")
        if "a" in finds and "a" not in answers and "f" in finds and "f" in answers:
            finds.remove("a")  # "Its acceleration if it slips or the friction if it does not".
        if "R" in finds and "R" not in answers and "f" in answers:
            finds[finds.index("R")] = "f"
        if "f" in finds and "f" not in answers and "R" in answers and "friction = ?" in notation:
            finds[finds.index("f")] = "R"
        for key in list(finds):
            if key not in answers:
                finds.remove(key)
                name = _NAMES.get(key, key)
                scene.dropped.append(name)
                if not finds:
                    raise _with_reading(
                        f"I could not see how to work out the {name} from what is given.", notation
                    )
                scene.note(f"The {name} is not worked out from what is given.")
        audit(scene, case)
        self._other_case(notation, scene, finds)
        self._after_slipping(notation, scene, case, finds, solution)
        a = next((a.value for a in solution.answers if a.key == "a" and a.value), None)
        if scene.rider and a is not None:
            shown = exact(float(f"{abs(a):.6g}"))
            scene.also.append(("friction", f"{scene.rider} on lorry, a = {shown} m/s²; find f"))
            scene.note("The friction on what rides on top is shown as a problem of its own.")
        if scene.wants_net:
            worked = {a.key: a.value for a in reversed(solution.answers)}
            for index in dict.fromkeys(scene.wants_net):
                self._net_force(scene, index if index < len(scene.things) else 0, worked)

    @staticmethod
    def _other_case(notation: str, scene: Situation, finds: list[str]) -> None:
        """``Find the tension in each case``: at rest or steady, and while it accelerates."""
        text = scene.text
        asked = search(
            r"\bin (?:each|both|either)(?: of (?:these|the two))? (?:cases?|stages?|situations?|"
            r"phases?|parts?)\b|"
            r"\bbefore and (?:during|after|while)\b|\bat (?:each|both) stages?\b",
            " ".join(sentence for sentence in scene.sentences if has_request(sentence)),
        )
        speeding = search(r"a = [\d.]+ m/s² (up|down|right|left)", notation)
        still = search(rf"{STEADY}|\bat rest\b|\bstationary\b|\bhangs\b", text)
        if not asked or not speeding or scene.also:
            return
        if not still or not finds:
            scene.note("Only one of the cases is worked out here.")
            return
        steady = search(STEADY, text) is not None or "in lift" in notation
        other = (
            f"constant speed{'' if 'in lift' in notation else ' ' + speeding[1]}"
            if steady
            else "at rest"
        )
        scene.also.append(
            (
                "steady" if steady else "at rest",
                f"{notation.replace(speeding[0], other)}; find {' '.join(finds)}",
            )
        )
        scene.note("The two cases are two problems: one with the acceleration and one without.")

    @staticmethod
    def _after_slipping(
        notation: str, scene: Situation, case: Case, finds: list[str], solution: Solution
    ) -> None:
        """``The force that just moves it is kept: what is the acceleration then?``"""
        if (
            not isinstance(case, Problem)
            or "a" not in finds
            or len(case.blocks) != 1
            or case.given is None
            or case.given.kind != "slipping"
            or case.unknown is None
            or case.unknown.kind != "force"
            or case.blocks[0].static == case.blocks[0].kinetic
        ):
            return
        size = next((a.value for a in solution.answers if a.key == "F" and a.value), None)
        if size is None:
            return
        finds.remove("a")
        way = case.given.heading
        known = notation.replace("= ? N", f"= {exact(float(f'{size:.6g}'))} N")
        known = swap(r"about to slip \w+", f"v = 1 m/s {way}", known)
        scene.also.append(("sliding", f"{known}; find a"))
        scene.note(
            "Once it slides, the smaller kinetic friction acts. The acceleration with the same force "
            "is a problem of its own, drawn with a small speed."
        )

    @staticmethod
    def _net_force(scene: Situation, index: int, answers: dict[str, float | None]) -> None:
        """The resultant force, as the one force that alone gives the same acceleration."""
        mass = scene.things[index].mass
        a = answers.get("a")
        if mass is None or mass.value is None or a is None:
            scene.note("The resultant force is the mass times the acceleration.")
        elif not a:
            scene.note("Nothing accelerates, so the resultant force is 0 N.")
        else:
            size = exact(float(f"{abs(a):.6g}"))
            scene.also.append(
                (
                    "resultant",
                    f"{mass.shown} on floor, F = ? N right, a = {size} m/s² right; find F",
                )
            )
            scene.note(
                "The resultant force is shown as a problem of its own: the one force that alone "
                "gives this acceleration."
            )

    def _with_g(self, notation: str) -> str:
        g = self.words.g
        return notation if g is None or g == 9.8 else f"{notation}; g = {exact(g)}"

    def _reading(self, found: list[_Found], used: dict[int, str], partly: bool) -> Reading:
        """Put parts that are the same problem together, and the rest under their labels."""
        merged: list[_Found] = []
        for one in found:
            base, after = _split_after(one.notation)
            for old in merged:
                old_base, old_after = _split_after(old.notation)
                if old_base == base and (not after or not old_after or after == old_after):
                    old.notation = base + (after or old_after)
                    old.finds += [key for key in one.finds if key not in old.finds]
                    old.scene.used |= one.scene.used
                    old.scene.also += one.scene.also
                    for note in one.scene.notes:
                        old.scene.note(note)
                    break
            else:
                merged.append(one)
        self._leftovers(used, partly)
        cases = [
            parse(
                self._with_g(one.notation) + (f"; find {' '.join(one.finds)}" if one.finds else "")
            )
            for one in merged
        ]
        notes = [*self.notes]
        for one in merged:
            for note in one.scene.notes:
                first = one is merged[0] or not one.label
                text = note if first else f"Part ({self._typed(one.label)}): {note}"
                if text not in notes and note not in notes:
                    notes.append(text)
        others = [
            (self._typed(one.label) or str(n + 1), write(case))
            for n, (one, case) in enumerate(zip(merged, cases, strict=True))
        ][1:]
        for one in merged:
            others += [
                (label, write(parse(self._with_g(extra)))) for label, extra in one.scene.also
            ]
        notes += self._last_look(merged, cases, [text for _, text in others], notes, used, partly)
        return Reading(
            cases[0],
            write(cases[0]),
            _facts(self.original, self.words, used),
            tuple(notes),
            tuple(others),
            self._typed(merged[0].label) if merged[0].label else "",
            tuple(
                note
                for note in merged[0].scene.notes
                if not all(note in one.scene.notes for one in merged[1:])
            ),
            self.words.g is not None,
        )

    def _last_look(
        self,
        found: list[_Found],
        cases: list[Case],
        others: list[str],
        notes: list[str],
        used: dict[int, str],
        partly: bool,
    ) -> list[str]:
        """Compare everything that was read with the text once more."""
        meanings: dict[int, set[str]] = {}
        for one in found:
            for n, meaning in one.scene.used.items():
                meanings.setdefault(n, set()).add(meaning)
        for n, all_of in meanings.items():
            if all(meaning.endswith("at another moment") for meaning in all_of):
                notes.append(
                    f"The {self.words.quantities[n].shown} was taken as belonging to another moment."
                )
        from .worked import solve

        told = [
            Told(
                one.scene.text,
                solve(case),
                tuple(one.scene.notes),
                later=one.scene.later or one.scene.removed,
            )
            for one, case in zip(found, cases, strict=True)
        ]
        text = " ".join(one.scene.text for one in found)
        shown = {write(case) for case in cases}
        told += [Told(text, solve(parse(more)), later=True) for more in others if more not in shown]
        return look_again(self.words, told, notes, used, partly)

    def _leftovers(self, used: dict[int, str], partly: bool) -> None:
        """Every number has to be used, or named."""
        values = {
            (q.kind, q.value) for n, q in enumerate(self.words.quantities) if n in used or q.use
        }
        for n, quantity in enumerate(self.words.quantities):
            if n in used or quantity.use or quantity.value is None and quantity.letter:
                continue
            shown = self.original[quantity.start : quantity.end].strip()
            if (quantity.kind, quantity.value) in values and quantity.kind in "AFMSVLT":
                alike = [
                    q
                    for q in self.words.quantities
                    if (q.kind, q.value) == (quantity.kind, quantity.value) and q.end > q.start
                ]
                again = any(
                    search(_AGAIN, self.original[max(0, q.start - 40) : q.start].lower())
                    or search(r"\b(?:one|block)\b", self.original[q.end : q.end + 6].lower())
                    for q in (alike[1:] if quantity is alike[0] else [quantity])
                )
                if not again and quantity.end > quantity.start:
                    self.notes.append(
                        f"The second “{shown}” was taken as the same one as the first."
                    )
                continue
            if partly:
                self.notes.append(f"“{shown}” was not used.")
                continue
            if quantity.kind in "LTV":
                # Speeds, distances and times cannot change forces that are already settled.
                self.notes.append(f"“{shown}” was not needed for what is asked.")
                continue
            raise QuestionError(
                f"I could not tell what “{shown}” is for, so I would rather not guess. "
                f"Say it in another way, or write the problem "
                "in the exact notation."
            )


#: Words before a value that was given already: "the 5 kg block", "after 2 s".
_AGAIN = (
    r"\b(?:the|this|that|its|their|same|both|each|these|those|at|when|if|after|between|per)\b"
    r"[^.;?!]*$"
)


def _with_reading(message: str, notation: str) -> QuestionError:
    """An error about a problem that was read, but cannot be solved."""
    error = QuestionError(message, example=notation)
    error.read = True
    return error


_NAMES = {
    "s": "distance",
    "t": "time",
    "v": "speed",
    "back": "speed on the way back",
    "height": "greatest height",
    "W": "work",
    "x": "stretch of the spring",
    "k": "stiffness",
    "period": "period",
    "m": "mass",
    "θ": "angle",
    "μ": "coefficient of friction",
    "R": "force on the pulley",
    "T": "tension",
    "C": "contact force",
    "F": "force",
    "a": "acceleration",
    "N": "normal force",
    "f": "friction",
}


def _split_after(notation: str) -> tuple[str, str]:
    base, mark, after = notation.partition("; after")
    return base, mark + after


# ----- A last look at the text and the result ----------------------------------------------------------------


def audit(scene: Situation, case: Case) -> None:
    """Words that would change the answer have to show in the problem."""
    text = scene.text
    words = scene.words
    if forgotten := left_alone(words.crowds, words.things, words.quantity, words.g or 9.8):
        raise QuestionError(forgotten)
    several = search(
        r"(?<![\w-])(two|three|four|five|six) (?:[a-z-]+ ){0,2}?(blocks|boxes|crates|masses|"
        r"particles|trailers|carriages|coaches|"
        r"wagons|trucks|cars|carts|trolleys|objects|bodies|weights|sledges|sleds)\b",
        text,
    )
    typed = search(
        r"(?<![\w-])(two|three|four|five|six) (?:[a-z-]+ ){0,2}?(blocks|boxes|crates|masses|particles|trailers|"
        r"carriages|wagons|trolleys|sledges|sleds)\b(?! (?:of|hold|sides?))",
        scene.words.marked.original.lower(),
    )
    known = len(scene.words.things)
    as_one = known == 1 and search(
        r"\b(?:total|combined|whole) mass\b|\bmass of the whole\b", words.marked.original.lower()
    )
    added = {crowd.count for crowd in words.crowds if crowd.done}
    if typed and COUNTS[typed[1]] in added:
        typed = None
    if several and COUNTS[several[1]] in added:
        several = None
    if typed and isinstance(case, Problem) and len(case.blocks) == known < COUNTS[typed[1]]:
        several = several or typed
    if several and not as_one and (len(scene.things) < COUNTS[several[1]] or several is typed):
        raise QuestionError(
            f"The question speaks of {several[1]} {several[2]}, but I found "
            f"{len(scene.things)}. Give each its mass."
        )

    def refuse(message: str) -> None:
        raise QuestionError(message, example=write(case))

    if search(
        r"\b(?:string|rope|cord|cable|tow-bar|tow-rope) (?:then |suddenly )?(?:breaks|"
        r"snaps|is cut|goes slack)\b",
        text,
    ) and not (isinstance(case, Lift) or scene.removed or scene.late):
        scene.note("What happens after the rope breaks is not worked out.")
    if (
        isinstance(case, Problem)
        and search(r"\bpulleys?\b", text)
        and PULLEY not in case.joints
        and len(case.blocks) > 1
    ):
        refuse("There is a pulley in the question, but I could not tell where it goes.")
    if search(
        r"\b(?:force|push|pull|engine|power)(?: [a-z]+)? (?:is|are) (?:then )?(?:removed|"
        r"switched off|turned off|shut off)|\bstops? (?:pushing|pulling)",
        text,
    ) and not (scene.removed or scene.late):
        scene.note("What happens after the force is removed is not worked out.")
    if (
        isinstance(case, Problem)
        and search(
            r"\bfriction\b[^.]*\b(?:with|and|between|against) (?:the |a )?(?:[a-z]+ )?wall\b", text
        )
        and not any(block.place is Place.WALL for block in case.blocks)
    ):
        refuse(
            "There is friction with a wall here, but I could not tell what presses the block to it."
        )
    if (
        isinstance(case, Problem)
        and not scene.resisted
        and search(
            r"\b(?:resist(?:s|ances?|ive|ing)|drag force|air drag)\b(?! (?:can|is|are) )", text
        )
        and not any(block.drags or block.static or block.kinetic for block in case.blocks)
        and (case.unknown is None or case.unknown.kind not in ("drag", "friction"))
        and not search(r"\b(?:no|without|zero|negligible) (?:[a-z]+ )?(?:resist\w*|drag)", text)
    ):
        refuse("There is a resistance in this question, but I could not tell how large it is.")
    if (
        isinstance(case, Problem)
        and sum(len(block.forces) for block in case.blocks) > 1
        and search(r"\b(?:north|south)\w*\b", text)
        and search(r"\b(?:east|west)\w*\b", text)
    ):
        refuse("The forces do not lie along one line, and I could not tell how each one points.")
    if (
        isinstance(case, Problem)
        and search(
            r"\b(?:held|pressed|pushed|pushes|kept|rests?|slides?)\b[^.]{0,30}\bwall\b|\bvertical wall\b",
            text,
        )
        and not (case.start or case.end or any(block.place is Place.WALL for block in case.blocks))
        and not search(
            r"\b(?:tied|attached|fixed|fastened|anchored)\b[^.]{0,30}\bwall|"
            r"\boff (?:a|the) wall|\bfrom (?:a|the) wall|\btowards",
            text,
        )
    ):
        refuse("There is a wall in this question, but I could not tell what it does.")
    if isinstance(case, Problem):
        given = case.given is not None or case.journey is not None
        rough = (
            any(b.static or b.drags for b in case.blocks)
            or case.unknown is not None
            and case.unknown.kind in ("friction", "drag")
        )
        if search(r"<K\d+>", text) and not rough and not any(b.static for b in case.blocks):
            refuse("The coefficient of friction was not used.")
        if (
            search(STEADY, text)
            and not given
            and not (scene.removed or scene.changed or scene.calmed)
            and not search(r"does it|whether|is it", text)
        ):
            refuse("It is not clear what moves at constant speed. Say which value to find.")
    elif isinstance(case, Stack | Carried | Knot) and search(
        r"\brough (?:slope|incline|inclined)", text
    ):
        refuse("A slope cannot be used in this kind of problem.")


def _facts(original: str, words: Words, used: dict[int, str]) -> tuple[Fact, ...]:
    """What to underline: every quantity that was used, with its meaning."""
    found: list[Fact] = []
    for n, quantity in enumerate(words.quantities):
        meaning = used.get(n) or quantity.use
        if not meaning or meaning in ("count", "same") or quantity.end <= quantity.start:
            continue
        shown = quantity.shown if meaning not in ("g",) else f"{quantity.value} m/s²"
        start, end = quantity.start, quantity.end
        while end > start and original[end - 1] in " ,.;":
            end -= 1
        if any(start < fact.end and fact.start < end for fact in found):
            continue
        found.append(Fact(start, end, original[start:end], f"{meaning}: {shown}"))
    return tuple(sorted(found, key=lambda fact: fact.start))


__all__ = ["Fact", "QuestionError", "Reading", "read_question", "understand"]
