"""Compare a solution with the known answers of a question."""

from __future__ import annotations

import json
from pathlib import Path

DATA = Path(__file__).parent / "data"


def questions(name: str = "questions.jsonl") -> list[dict]:
    return [json.loads(line) for line in (DATA / name).read_text("utf-8").splitlines() if line]


def missing_answers(question: dict, solution, *, close: float = 6e-3) -> list[str]:
    """The expected numbers that appear neither in an answer nor at the end of a range."""
    import re

    values = [abs(a.value) for a in solution.answers if a.value is not None]
    for answer in solution.answers:
        values += [float(x) for x in re.findall(r"\d+(?:\.\d+)?", answer.text)]
    return [
        f"{key} = {value}"
        for key, value in question.get("ans", {}).items()
        if not any(abs(v - abs(value)) <= close * max(abs(value), 1e-9) for v in values)
    ]
