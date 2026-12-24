"""A solution as HTML (for the Steps view and the PDF) and as plain text."""

from __future__ import annotations

from collections.abc import Collection

from mechanicscanvas.formatting import plain
from mechanicscanvas.study.solution import Answer, Solution

from .rich_text import formula
from .theme import ACCENT_DARK, BORDER, TEXT_SECONDARY, WINDOW

_UNIT = " m/s²"
_HEADER = ("Block", "Mass", "N", "Friction", "a", "Moves")
#: On screen the unit stands in the heading, which keeps the column narrow.
_COLUMNS = ("Block", "Mass", "N", "Friction", "a, m/s²", "Moves")
#: Answers that the table of blocks and ropes already holds.
_IN_TABLE = ("a", "N", "f", "T", "C")


def _table(rows: list[str], padding: int = 4) -> str:
    return (
        f'<table width="100%" border="1" cellspacing="0" cellpadding="{padding}" '
        f'style="border-collapse:collapse;border-color:{BORDER}">{"".join(rows)}</table>'
    )


def steps_html(
    solution: Solution, *, links: bool = True, opened: Collection[int] | None = None
) -> str:
    """Numbered steps; with ``links`` each title can be clicked (``step:3``).

    Steps not in ``opened`` stay closed, with their hint and a link (``show:3``) that opens them.
    """
    rows = []
    for number, step in enumerate(solution.steps):
        title = formula(step.title)
        if links:
            title = (
                f'<a href="step:{number}" style="color:{ACCENT_DARK};'
                f'text-decoration:none">{title}</a>'
            )
        if opened is None or number in opened:
            body = "".join(f"<div>{formula(line)}</div>" for line in step.lines)
        else:
            hint = f"<i>{formula(step.hint)}</i> &nbsp;" if step.hint else ""
            body = (
                f'<div>{hint}<a href="show:{number}" style="color:{ACCENT_DARK}">'
                "Show this step</a></div>"
            )
        rows.append(
            f'<tr><td bgcolor="{WINDOW}" align="center" width="34"><b>{number + 1}</b></td>'
            f'<td><b style="color:{ACCENT_DARK}">{title}</b>{body}</td></tr>'
        )
    return _table(rows, 5)


def _value(answer: Answer) -> str:
    detail = f", {formula(answer.detail)}" if answer.detail else ""
    return f"{formula(answer.symbol)} = {formula(answer.text)}{detail}"


def asked_html(solution: Solution) -> str:
    """What the question asks for, large, under the outcome in words."""
    asked = solution.asked or solution.answers[:1]
    lines = "".join(
        f'<div><span style="color:{TEXT_SECONDARY}">{formula(answer.name)}:</span> '
        f"<b>{_value(answer)}</b></div>"
        for answer in asked
    )
    return f"<div><b>{formula(solution.headline)}</b></div>{lines}"


def _cell(text: str, *, keep: bool = False) -> str:
    shown = formula(text)
    # A number and its unit never part ("42.44" on one line, "N" on the next).
    if keep and "⟦" not in shown:
        return f'<td style="white-space:nowrap">{shown}</td>'
    return f"<td>{shown}</td>"


def results_html(solution: Solution) -> str:
    """Every result: a table of the blocks if there are several, and whatever is not in it."""
    text = ""
    # Formulas are too wide for columns, so answers in letters stand below each other.
    tabled = len(solution.rows) > 1 and not solution.in_letters
    if tabled:
        # No heading breaks inside a word when the window is narrow.
        head = "".join(
            f'<td bgcolor="{WINDOW}" style="white-space:nowrap"><b>{name}</b></td>'
            for name in _COLUMNS
        )
        text += _table(
            [
                f"<tr>{head}</tr>",
                *(
                    "<tr>"
                    + _cell(row.name)
                    + _cell(row.mass, keep=True)
                    + _cell(row.normal, keep=True)
                    + _cell(row.friction)
                    + _cell(row.acceleration.removesuffix(_UNIT))
                    + _cell(row.moves)
                    + "</tr>"
                    for row in solution.rows
                ),
            ]
        )
        if solution.links:
            text += "<p></p>" + _table(
                [f"<tr>{_cell(row.name)}{_cell(row.value)}</tr>" for row in solution.links]
            )
    others = [a for a in solution.answers if not (tabled and a.key in _IN_TABLE)]
    if others:
        between = "<br>" if solution.in_letters else "</td><td>"
        rows = [
            f"<tr><td>{formula(answer.name)}{between}{_value(answer)}</td></tr>"
            for answer in others
        ]
        text += ("<p></p>" if text else "") + _table(rows)
    if solution.motion is not None and solution.motion.moves:
        text += (
            f'<p style="color:{TEXT_SECONDARY}">Forces and accelerations are those at the '
            "start, t = 0.</p>"
        )
    return text


def solution_text(solution: Solution, typed: str) -> str:
    """Plain text for pasting into a document or message."""
    asked = solution.asked or solution.answers[:1]
    blocks = [
        f"Problem: {typed}",
        "\n".join(
            (
                f"Answer: {plain(solution.headline)}",
                *(f"   {a.name}: {a.symbol} = {plain(a.text)} {a.detail}".rstrip() for a in asked),
            )
        ),
    ]
    for number, step in enumerate(solution.steps, start=1):
        blocks.append(
            "\n".join((f"{number}. {step.title}", *(f"   {plain(x)}" for x in step.lines)))
        )
    if len(solution.rows) > 1:
        table: list[tuple[str, ...]] = [
            _HEADER,
            *(
                (row.name, row.mass, row.normal, row.friction, row.acceleration, row.moves)
                for row in solution.rows
            ),
        ]
        table = [tuple(plain(cell) for cell in row) for row in table]
        widths = [max(len(row[column]) for row in table) for column in range(len(_HEADER))]
        blocks.append(
            "\n".join(
                "  ".join(c.ljust(width) for c, width in zip(row, widths, strict=True)).rstrip()
                for row in table
            )
        )
    if solution.links:
        blocks.append("\n".join(f"{row.name}: {plain(row.value)}" for row in solution.links))
    return "\n\n".join(blocks) + "\n"
