"""One problem as the window holds it: the case, and the words it came from."""

from __future__ import annotations

from dataclasses import dataclass, replace

from mechanicscanvas.domain.problem import ProblemError
from mechanicscanvas.study.notation import Case, parse, write
from mechanicscanvas.study.part_names import part_names
from mechanicscanvas.study.question import understand


@dataclass(frozen=True, slots=True)
class Part:
    """One part of a question, such as Part (b)."""

    name: str
    case: Case


@dataclass(frozen=True, slots=True)
class Entry:
    case: Case
    #: The question as it was typed, unless that was already the short form.
    words: str = ""
    #: What was assumed or converted while reading it.
    notes: tuple[str, ...] = ()
    #: The notes that are about the first part only.
    own_notes: tuple[str, ...] = ()
    #: The parts of the question, if it has several, and which one is shown.
    parts: tuple[Part, ...] = ()
    part: int = 0

    @property
    def text(self) -> str:
        """What belongs in the box."""
        return self.words or write(self.case)

    @property
    def notes_shown(self) -> tuple[str, ...]:
        """The notes that hold for the part that is shown."""
        if self.part == 0:
            return self.notes
        return tuple(note for note in self.notes if note not in self.own_notes)

    def turned_to(self, part: int) -> Entry:
        return replace(self, case=self.parts[part].case, part=part)


def _is_short_form(text: str) -> bool:
    try:
        parse(text)
    except ProblemError:
        return False
    return True


def read_entry(text: str) -> Entry:
    """Understand what was typed or pasted. Raises ProblemError with what to change."""
    found = understand(text)
    parts: tuple[Part, ...] = ()
    if found.others:
        names = part_names(found.first, [label for label, _ in found.others])
        cases = [found.case, *(parse(other) for _, other in found.others)]
        parts = tuple(Part(name, case) for name, case in zip(names, cases, strict=True))
    words = "" if not parts and _is_short_form(text) else text.strip()
    return Entry(found.case, words, tuple(found.notes), tuple(found.own_notes), parts)


def saved_entry(case: Case, question: str) -> Entry:
    """A problem from a file, with its question if that still leads to the same problem."""
    if question:
        try:
            entry = read_entry(question)
        except ProblemError:
            return Entry(case)
        if entry.case == case:
            return entry
        for number, part in enumerate(entry.parts):
            if part.case == case:
                return entry.turned_to(number)
    return Entry(case)
