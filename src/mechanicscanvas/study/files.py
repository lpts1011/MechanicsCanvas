"""Saving and opening problems. A file holds the problem as its own text, so it stays readable."""

from __future__ import annotations

import errno
import json
import os
from dataclasses import dataclass
from pathlib import Path

from mechanicscanvas.domain.problem import ProblemError

from .notation import Case, parse, write

SUFFIX = ".mechanicscanvas"
_FORMAT = "mechanicscanvas"
_VERSION = 1


class ProblemFileError(ValueError):
    """The file cannot be opened; the message says why."""


@dataclass(frozen=True, slots=True)
class Saved:
    case: Case
    #: The question in the words it was typed in, if it was not typed in the short form.
    question: str = ""
    #: Text that was typed but not solved yet. Only an autosave has it.
    typed: str = ""


def write_whole(path: Path, content: bytes) -> None:
    """Write a file so that a failure part-way leaves the old one, not half a new one."""
    if path.exists() and not os.access(path, os.W_OK):
        # Swapping in a new file would get round this without a word.
        raise PermissionError(errno.EACCES, "this file is read-only", str(path))
    temporary = path.with_name(path.name + ".tmp")
    try:
        temporary.write_bytes(content)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def save_problem(path: Path, case: Case, question: str = "", typed: str = "") -> None:
    data = {"format": _FORMAT, "version": _VERSION, "problem": write(case)}
    if question:
        # Older versions of the app read only "problem" and ignore this.
        data["question"] = question
    if typed:
        data["typed"] = typed
    write_whole(path, (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))


def load_saved(path: Path) -> Saved:
    not_ours = f"{path.name} is not a MechanicsCanvas problem."
    try:
        data = json.loads(path.read_text("utf-8"))
    except OSError as error:
        raise ProblemFileError(f"{path.name} could not be read: {error.strerror}.") from error
    except (ValueError, RecursionError):
        raise ProblemFileError(not_ours) from None
    if not isinstance(data, dict) or data.get("format") != _FORMAT:
        raise ProblemFileError(not_ours)
    version = data.get("version")
    if type(version) is not int or version < 1:  # true and false are integers to Python
        raise ProblemFileError(not_ours)
    if version > _VERSION:
        raise ProblemFileError(f"{path.name} was saved by a newer version of MechanicsCanvas.")
    question, typed = data.get("question", ""), data.get("typed", "")
    try:
        case = parse(str(data.get("problem", "")))
    except ProblemError as error:
        raise ProblemFileError(
            f"{path.name} holds a problem that cannot be read: {error}"
        ) from None
    return Saved(
        case,
        question if isinstance(question, str) else "",
        typed if isinstance(typed, str) else "",
    )
