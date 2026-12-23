"""Saving and opening problems. A file holds the problem as its own text, so it stays readable."""

from __future__ import annotations

import json
import os
from pathlib import Path

from mechanicscanvas.domain.problem import Problem, ProblemError

from .notation import parse_problem, write_problem

SUFFIX = ".mechanicscanvas"
_FORMAT = "mechanicscanvas"
_VERSION = 1


class ProblemFileError(ValueError):
    """The file cannot be opened; the message says why."""


def save_problem(path: Path, problem: Problem) -> None:
    data = {"format": _FORMAT, "version": _VERSION, "problem": write_problem(problem)}
    temporary = path.with_name(path.name + ".tmp")
    try:
        temporary.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", "utf-8")
        # Swap in whole, so a crash part-way leaves the old file, not half a new one.
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def load_problem(path: Path) -> Problem:
    try:
        data = json.loads(path.read_text("utf-8"))
    except OSError as error:
        raise ProblemFileError(f"{path.name} could not be read: {error.strerror}.") from error
    except ValueError:
        raise ProblemFileError(f"{path.name} is not a MechanicsCanvas problem.") from None
    if not isinstance(data, dict) or data.get("format") != _FORMAT:
        raise ProblemFileError(f"{path.name} is not a MechanicsCanvas problem.")
    if not isinstance(data.get("version"), int) or data["version"] > _VERSION:
        raise ProblemFileError(f"{path.name} was saved by a newer version of MechanicsCanvas.")
    try:
        return parse_problem(str(data.get("problem", "")))
    except ProblemError as error:
        raise ProblemFileError(
            f"{path.name} holds a problem that cannot be read: {error}"
        ) from None
