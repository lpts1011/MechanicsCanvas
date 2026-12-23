"""Free-body diagrams: each block on its own, with every force that acts on it."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPaintEvent, QPen, QTransform
from PySide6.QtWidgets import QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from mechanicscanvas.domain.problem import Place, climb, direction_name
from mechanicscanvas.formatting import newtons, quantity
from mechanicscanvas.solver.forces import Analysis, unit

from .drawing import (
    arrow_label,
    draw_arrow,
    draw_text,
    force_colour,
    place_label,
    text_document,
)
from .theme import ACCENT, BORDER, MOTION, SURFACE, TEXT, TEXT_MUTED

DIAGRAM_HEIGHT = 340
_BOX = 30.0


def block_name(analysis: Analysis, index: int) -> str:
    block = analysis.problem.blocks[index]
    return f"{block.name}: {quantity(block.mass, 'kg')}"


def paint_free_body(
    painter: QPainter, area: QRectF, analysis: Analysis, index: int, *, selected: bool = False
) -> None:
    """Draw one diagram. All arrows share one scale, so their lengths can be compared."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.fillRect(area, QColor(SURFACE))
    painter.setPen(QPen(QColor(ACCENT if selected else BORDER), 2.0 if selected else 1.0))
    painter.drawRect(area.adjusted(1, 1, -1, -1))
    title = text_document(block_name(analysis, index), ACCENT, 14)
    draw_text(painter, title, area.topLeft() + QPointF(8, 6))

    problem = analysis.problem
    block = problem.blocks[index]
    arrows = [a for a in analysis.arrows[index] if a.size > 1e-9 or a.span is not None]
    ux, uy = unit(problem, index)
    centre = QPointF(area.center().x(), area.top() + (area.height() - 34) / 2 + 12)
    reach = min(area.width() * 0.34, (area.height() - 90) / 2 - 8)
    largest = max((a.size for a in arrows), default=1.0) or 1.0

    # The two directions used in the working: along the motion and square to it.
    axis = QPen(QColor(BORDER), 1.0, Qt.PenStyle.DotLine)
    painter.setPen(axis)
    if block.place is not Place.HANGING:
        long = reach * 1.12
        for x, y in ((ux, -uy), (-uy, -ux)):
            painter.drawLine(centre - QPointF(x, y) * long, centre + QPointF(x, y) * long)

    box = QTransform()
    box.translate(centre.x(), centre.y())
    turn = 0.0 if block.place is Place.HANGING else -climb(problem, index)
    box.rotate(turn)
    taken = [
        box.mapRect(QRectF(-_BOX / 2, -_BOX / 2, _BOX, _BOX)),
        QRectF(area.topLeft(), title.size()),
    ]

    def tip_of(x: float, y: float) -> QPointF:
        size = math.hypot(x, y)
        length = max(30.0, reach * size / largest)
        return centre + QPointF(x / size, -y / size) * length

    if block.place is Place.SLOPE:
        # The weight split into its two parts, as the working uses them.
        down = next(a for a in arrows if a.kind == "weight")
        along = down.y * uy
        full = tip_of(down.x, down.y) - centre
        parallel = QPointF(ux, -uy) * (along / down.size * math.hypot(full.x(), full.y()))
        colour = "#70a070"
        draw_arrow(painter, centre, centre + parallel, colour, width=1.4, dashed=True)
        draw_arrow(painter, centre, centre + full - parallel, colour, width=1.4, dashed=True)

    waiting = []
    crowd: dict[tuple[int, int], int] = {}
    for arrow in arrows:
        x, y = (arrow.x, arrow.y) if arrow.size > 1e-9 else (-ux * 1e-6, -uy * 1e-6)
        size = math.hypot(x, y)
        way = QPointF(x / size, -y / size)
        # Forces in the same direction are drawn side by side.
        key = (round(way.x() * 50), round(way.y() * 50))
        shift = crowd.get(key, 0)
        crowd[key] = shift + 1
        side = QPointF(-way.y(), way.x()) * (9.0 * ((shift + 1) // 2) * (1 if shift % 2 else -1))
        start, tip = centre + side, tip_of(x, y) + side
        draw_arrow(painter, start, tip, force_colour(arrow.kind))
        steps = 8
        for n in range(1, steps + 1):
            point = start + (tip - start) * (n / steps)
            taken.append(QRectF(point.x() - 4, point.y() - 4, 8, 8))
        waiting.append((arrow, tip, way))
    painter.setTransform(box, True)
    painter.setPen(QPen(QColor(TEXT), 1.8))
    painter.setBrush(QColor("#fff3c4"))
    painter.drawRect(QRectF(-_BOX / 2, -_BOX / 2, _BOX, _BOX))
    painter.setTransform(box.inverted()[0], True)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    for arrow, tip, way in waiting:
        document = text_document(arrow_label(arrow), force_colour(arrow.kind))
        spot = place_label(
            tip,
            way,
            QRectF(QPointF(0, 0), document.size()),
            taken,
            inside=area.adjusted(4, 24, -4, -34),
        )
        taken.append(spot)
        draw_text(painter, document, spot.topLeft())

    acceleration = analysis.outcome.acceleration[index]
    total = block.mass * acceleration
    if abs(acceleration) > 1e-9:
        way_text = direction_name(problem, index, acceleration)
        text = f"ΣF = m·a = {newtons(abs(total))} {way_text}"
        colour = MOTION
    else:
        text, colour = "ΣF = 0: the forces balance", TEXT_MUTED
    note = text_document(text, colour, 13)
    draw_text(
        painter,
        note,
        QPointF(area.center().x() - note.size().width() / 2, area.bottom() - 28),
    )
    painter.restore()


def free_body_image(analysis: Analysis, index: int, width: int = 340, scale: float = 3.0) -> QImage:
    image = QImage(
        round(width * scale),
        round(DIAGRAM_HEIGHT * scale),
        QImage.Format.Format_ARGB32_Premultiplied,
    )
    image.setDevicePixelRatio(scale)
    image.fill(QColor(SURFACE))
    painter = QPainter(image)
    paint_free_body(painter, QRectF(0, 0, width, DIAGRAM_HEIGHT), analysis, index)
    painter.end()
    return image


class _Diagrams(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.analysis: Analysis | None = None
        self.selected = -1
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:
        count = len(self.analysis.problem.blocks) if self.analysis is not None else 0
        return QSize(300, count * (DIAGRAM_HEIGHT + 6))

    def paintEvent(self, event: QPaintEvent) -> None:
        if self.analysis is None:
            return
        painter = QPainter(self)
        for index in range(len(self.analysis.problem.blocks)):
            area = QRectF(0, index * (DIAGRAM_HEIGHT + 6), self.width(), DIAGRAM_HEIGHT)
            if area.intersects(QRectF(event.rect())):
                paint_free_body(
                    painter, area, self.analysis, index, selected=index == self.selected
                )
        painter.end()


class FreeBodyPanel(QScrollArea):
    """Every block's diagram, one under the other."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QScrollArea.Shape.NoFrame)
        holder = QWidget()
        layout = QVBoxLayout(holder)
        layout.setContentsMargins(6, 6, 6, 6)
        self.diagrams = _Diagrams()
        layout.addWidget(self.diagrams)
        layout.addStretch()
        self.setWidget(holder)

    def show_analysis(self, analysis: Analysis | None) -> None:
        before = self.diagrams.sizeHint()
        self.diagrams.analysis = analysis
        if self.diagrams.sizeHint() != before:
            self.diagrams.updateGeometry()
        self.diagrams.update()

    def show_block(self, index: int) -> None:
        self.diagrams.selected = index
        self.diagrams.update()
        if index >= 0:
            self.verticalScrollBar().setValue(index * (DIAGRAM_HEIGHT + 6))
