"""Export the picture as PNG, and the worked solution as a PDF."""

from __future__ import annotations

from html import escape
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QMarginsF, QUrl
from PySide6.QtGui import (
    QFont,
    QImageWriter,
    QPageLayout,
    QPageSize,
    QPdfWriter,
    QTextBlock,
    QTextCursor,
    QTextDocument,
    QTextFormat,
)

from mechanicscanvas.drawing.free_body import HEIGHT, WIDTH, free_body
from mechanicscanvas.drawing.picture import Look, Picture
from mechanicscanvas.study.files import write_whole
from mechanicscanvas.study.solution import Solution

from .rich_text import formula, set_rich
from .solution_html import asked_html, results_html, steps_html
from .svg import svg_image
from .theme import READING_FAMILIES


def _memory() -> QBuffer:
    """Files are made here first, so that a failure never touches what is on disk."""
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    return buffer


def export_png(path: str | Path, picture: Picture, *, forces: bool = True) -> None:
    """The picture at the start of the motion, with nothing selected."""
    image = svg_image(picture.frame(0.0, Look(forces=forces)).svg)
    buffer = _memory()
    if not QImageWriter(buffer, QByteArray(b"png")).write(image):
        raise OSError("the picture could not be made")
    write_whole(Path(path), bytes(buffer.data().data()))


def _first_under(heading: QTextBlock) -> QTextBlock:
    """What has to stay with a heading: the line under it, or the first two rows of a table."""
    below = heading.next()
    table = QTextCursor(below).currentTable()
    if table is None:
        return below
    last = table.cellAt(min(1, table.rows() - 1), table.columns() - 1)
    return last.lastCursorPosition().block()


def _keep_headings(document: QTextDocument) -> None:
    """Never leave a heading, or a table's heading row, alone at the foot of a page."""
    layout, height = document.documentLayout(), document.pageSize().height()
    block = document.begin()
    while block.isValid():
        if block.blockFormat().headingLevel() == 3:
            pages = [
                int(layout.blockBoundingRect(b).bottom() // height)
                for b in (block, _first_under(block))
            ]
            if pages[0] != pages[1]:
                shape = block.blockFormat()
                shape.setPageBreakPolicy(QTextFormat.PageBreakFlag.PageBreak_AlwaysBefore)
                QTextCursor(block).setBlockFormat(shape)
        block = block.next()


def export_pdf(
    path: str | Path,
    picture: Picture,
    solution: Solution,
    *,
    title: str,
    typed: str,
    read_as: str = "",
    forces: bool = True,
) -> None:
    buffer = _memory()
    writer = QPdfWriter(buffer)
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    writer.setPageMargins(QMarginsF(16, 14, 16, 14), QPageLayout.Unit.Millimeter)
    writer.setTitle(title)
    writer.setCreator("MechanicsCanvas")
    writer.setResolution(96)

    document = QTextDocument()
    font = QFont(list(READING_FAMILIES))
    font.setPixelSize(13)
    document.setDefaultFont(font)
    page = writer.pageLayout().paintRectPixels(writer.resolution())
    document.setPageSize(page.size().toSizeF())
    image_kind = QTextDocument.ResourceType.ImageResource
    drawn = svg_image(picture.frame(0.0, Look(forces=forces)).svg)
    document.addResource(image_kind, QUrl("picture"), drawn)
    # Large enough to read, but never so tall that it takes the page from the answers.
    natural = drawn.deviceIndependentSize()
    width = min(
        page.width() - 10,
        natural.width() * 1.2,
        page.height() * 0.32 * natural.width() / natural.height(),
    )
    cells = []
    across = min(int((page.width() - 24) / 2), 300)
    for index, body in enumerate(solution.bodies):
        diagram = svg_image(free_body(body, letters=solution.in_letters))
        document.addResource(image_kind, QUrl(f"body{index}"), diagram)
        cells.append(
            f'<td><img src="body{index}" width="{across}" '
            f'height="{round(across * HEIGHT / WIDTH)}"></td>'
        )
    rows = "".join(f"<tr>{''.join(cells[n : n + 2])}</tr>" for n in range(0, len(cells), 2))
    question = formula(typed).replace("\n", "<br>")
    set_rich(
        document,
        f"<h2>{escape(title)}</h2><p>{question}</p>"
        + (f"<p>Read as: {formula(read_as)}</p>" if read_as else "")
        + f'<p align="center"><img src="picture" width="{int(width)}"></p>'
        f"<h3>Answer</h3>{asked_html(solution)}"
        f"<h3>Solution steps</h3>{steps_html(solution, links=False)}"
        f"<h3>All results</h3>{results_html(solution)}"
        f"<h3>Free-body diagrams</h3><table>{rows}</table>",
    )
    _keep_headings(document)
    document.print_(writer)
    made = bytes(buffer.data().data())
    if not made.startswith(b"%PDF") or not made.rstrip().endswith(b"%%EOF"):
        raise OSError("the PDF could not be made")
    write_whole(Path(path), made)
