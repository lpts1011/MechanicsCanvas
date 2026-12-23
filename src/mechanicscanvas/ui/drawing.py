"""Arrows, labels and springs drawn the same way in the picture and the free-body diagrams."""

from __future__ import annotations

import math
import re
from html import escape

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPolygonF, QTextDocument

from mechanicscanvas.formatting import newtons, number
from mechanicscanvas.solver.forces import Arrow

from .theme import FONT, FORCE_COLOURS

_SUBSCRIPT = re.compile(r"(?<=\w)_(\w+)")


def formula(text: str) -> str:
    """HTML for a line of working: ``f_A`` gets a real subscript."""
    return _SUBSCRIPT.sub(r"<sub>\1</sub>", escape(text))


def arrow_label(arrow: Arrow) -> str:
    if arrow.span is not None:
        # The arrow shows one case; its sizes run between these.
        low, high = sorted((abs(arrow.span[0]), abs(arrow.span[1])))
        if arrow.span[0] < 0 < arrow.span[1]:
            return f"{arrow.symbol} up to {newtons(high)}"
        return f"{arrow.symbol} = {number(low)} to {newtons(high)}"
    return f"{arrow.symbol} = {newtons(arrow.size)}"


def text_document(text: str, colour: str, pixels: int = 13, *, bold: bool = True) -> QTextDocument:
    document = QTextDocument()
    font = QFont(FONT)
    font.setStyleHint(QFont.StyleHint.TypeWriter)
    font.setPixelSize(pixels)
    font.setBold(bold)
    document.setDefaultFont(font)
    document.setDocumentMargin(1)
    document.setHtml(f'<span style="color:{colour}">{formula(text)}</span>')
    return document


def draw_text(painter: QPainter, document: QTextDocument, corner: QPointF) -> None:
    """Text on a pale backing, so lines behind it do not cross it out."""
    size = document.size()
    painter.fillRect(QRectF(corner.x(), corner.y(), size.width(), size.height()), _BACKING)
    painter.save()
    painter.translate(corner)
    document.drawContents(painter)
    painter.restore()


_BACKING = QColor(255, 255, 255, 215)


def arrow_polygon(start: QPointF, end: QPointF, head: float = 11.0) -> QPolygonF:
    """The head of an arrow that ends at ``end``."""
    length = math.hypot(end.x() - start.x(), end.y() - start.y()) or 1.0
    ux, uy = (end.x() - start.x()) / length, (end.y() - start.y()) / length
    back = QPointF(end.x() - ux * head, end.y() - uy * head)
    wide = head * 0.45
    return QPolygonF(
        [
            end,
            QPointF(back.x() - uy * wide, back.y() + ux * wide),
            QPointF(back.x() + uy * wide, back.y() - ux * wide),
        ]
    )


def draw_arrow(
    painter: QPainter,
    start: QPointF,
    end: QPointF,
    colour: str,
    *,
    width: float = 2.6,
    dashed: bool = False,
) -> None:
    pen = QPen(QColor(colour), width, Qt.PenStyle.DashLine if dashed else Qt.PenStyle.SolidLine)
    pen.setCapStyle(Qt.PenCapStyle.FlatCap)
    painter.setPen(pen)
    length = math.hypot(end.x() - start.x(), end.y() - start.y()) or 1.0
    head = min(11.0, length * 0.6)
    # Stop the line inside the head, so the point stays sharp.
    stop = start + (end - start) * ((length - head * 0.8) / length)
    painter.drawLine(start, stop)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(colour))
    painter.drawPolygon(arrow_polygon(start, end, head))
    painter.setBrush(Qt.BrushStyle.NoBrush)


def label_corner(tip: QPointF, way: QPointF, size: QRectF, gap: float = 5.0) -> QPointF:
    """Top left corner for a label just beyond the tip of an arrow pointing ``way``."""
    x = tip.x() + way.x() * gap + (way.x() - 1) * size.width() / 2
    y = tip.y() + way.y() * gap + (way.y() - 1) * size.height() / 2
    return QPointF(x, y)


def place_label(
    tip: QPointF,
    way: QPointF,
    size: QRectF,
    taken: list[QRectF],
    *,
    inside: QRectF | None = None,
) -> QRectF:
    """A spot by the tip that covers nothing already there, if there is one.

    With ``inside``, spots that stick out of that frame are not used.
    """
    side = QPointF(-way.y(), way.x())
    first = label_corner(tip, way, size)
    best, least = None, math.inf
    # Beyond the tip first; if there is no room, back along the arrow at its side.
    for outward in (*range(7), *range(-1, -12, -1)):
        for sideways in (0, 1, -1, 2, -2, 3, -3):
            corner = (
                first
                + way * (outward * 12.0)
                + side * (sideways * (10.0 + abs(side.x()) * size.width() * 0.28))
            )
            spot = QRectF(corner.x(), corner.y(), size.width(), size.height())
            cost = sum(
                (spot & other).width() * (spot & other).height()
                for other in taken
                if spot.intersects(other)
            )
            if inside is not None and not inside.contains(spot):
                cost += 1e6
            if cost == 0:
                return spot
            if cost < least:
                best, least = spot, cost
    assert best is not None
    return best


def spring_path(start: QPointF, end: QPointF, coils: int = 9, wide: float = 9.0) -> QPainterPath:
    length = math.hypot(end.x() - start.x(), end.y() - start.y()) or 1.0
    ux, uy = (end.x() - start.x()) / length, (end.y() - start.y()) / length
    lead = min(12.0, length * 0.15)
    path = QPainterPath(start)
    path.lineTo(start.x() + ux * lead, start.y() + uy * lead)
    span = length - 2 * lead
    for n in range(2 * coils):
        distance = lead + span * (n + 0.5) / (2 * coils)
        offset = wide if n % 2 == 0 else -wide
        path.lineTo(
            start.x() + ux * distance - uy * offset, start.y() + uy * distance + ux * offset
        )
    path.lineTo(end.x() - ux * lead, end.y() - uy * lead)
    path.lineTo(end)
    return path


def force_colour(kind: str) -> str:
    return FORCE_COLOURS[kind]
