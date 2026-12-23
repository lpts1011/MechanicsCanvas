"""A worked solution as HTML (for the Steps view and the PDF) and as plain text."""

from __future__ import annotations

from html import escape

from mechanicscanvas.study.worked import WorkedSolution

from .drawing import formula
from .theme import ACCENT_DARK, BORDER, TEXT_SECONDARY, WINDOW

_UNIT = " m/s²"
_HEADER = ("Block", "Mass", "N", "Friction", "a", "Moves")
#: On screen the unit stands in the heading, which keeps the column narrow.
_COLUMNS = ("Block", "Mass", "N", "Friction", "a, m/s²", "Moves")


def steps_html(solution: WorkedSolution, *, links: bool = True) -> str:
    """Numbered steps; with ``links`` each title is clickable (``step:3``)."""
    rows = []
    for number, step in enumerate(solution.steps, start=1):
        title = formula(step.title)
        if links:
            title = (
                f'<a href="step:{number - 1}" style="color:{ACCENT_DARK};'
                f'text-decoration:none">{title}</a>'
            )
        lines = "".join(f"<div>{formula(line)}</div>" for line in step.lines)
        rows.append(
            f'<tr><td bgcolor="{WINDOW}" align="center" width="34"><b>{number}</b></td>'
            f'<td><b style="color:{ACCENT_DARK}">{title}</b>{lines}</td></tr>'
        )
    return (
        f'<table width="100%" border="1" cellspacing="0" cellpadding="5" '
        f'style="border-collapse:collapse;border-color:{BORDER}">{"".join(rows)}</table>'
    )


def _cell(text: str, *, keep: bool = False) -> str:
    shown = formula(text)
    # A number and its unit never part ("42.44" on one line, "N" on the next).
    if keep:
        shown = shown.replace(" ", "&nbsp;")
    return f"<td>{shown}</td>"


def _table(rows: list[str]) -> str:
    return (
        f'<table width="100%" border="1" cellspacing="0" cellpadding="4" '
        f'style="border-collapse:collapse;border-color:{BORDER}">{"".join(rows)}</table>'
    )


def answers_html(solution: WorkedSolution, *, headline: bool = False) -> str:
    head = "".join(f'<td bgcolor="{WINDOW}"><b>{name}</b></td>' for name in _COLUMNS)
    body = [
        "<tr>"
        + _cell(row.name)
        + _cell(row.mass, keep=True)
        + _cell(row.normal, keep=True)
        + _cell(row.friction)
        + _cell(row.acceleration.removesuffix(_UNIT))
        + _cell(row.moves)
        + "</tr>"
        for row in solution.rows
    ]
    text = f"<p><b>{escape(solution.headline)}</b></p>" if headline else ""
    text += _table([f"<tr>{head}</tr>", *body])
    if solution.links:
        text += "<p></p>" + _table(
            [f"<tr>{_cell(row.name)}{_cell(row.value)}</tr>" for row in solution.links]
        )
    if solution.motion.moves:
        text += f'<p style="color:{TEXT_SECONDARY}">These are the values at the start, t = 0.</p>'
    return text


def solution_text(solution: WorkedSolution, typed: str) -> str:
    """Plain text for pasting into a document or message."""
    blocks = [f"Problem: {typed}", f"Answer: {solution.headline}"]
    for number, step in enumerate(solution.steps, start=1):
        blocks.append("\n".join((f"{number}. {step.title}", *(f"   {x}" for x in step.lines))))
    table = [
        _HEADER,
        *(
            (row.name, row.mass, row.normal, row.friction, row.acceleration, row.moves)
            for row in solution.rows
        ),
    ]
    widths = [max(len(row[column]) for row in table) for column in range(len(_HEADER))]
    blocks.append(
        "\n".join(
            "  ".join(cell.ljust(width) for cell, width in zip(row, widths, strict=True)).rstrip()
            for row in table
        )
    )
    if solution.links:
        blocks.append("\n".join(f"{row.name}: {row.value}" for row in solution.links))
    return "\n\n".join(blocks) + "\n"
