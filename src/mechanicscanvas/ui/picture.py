"""The picture of the problem: slopes, ropes, pulleys and blocks with their forces."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QTextDocument,
    QTransform,
)
from PySide6.QtWidgets import (
    QGraphicsItem,
    QGraphicsScene,
    QGraphicsSceneMouseEvent,
    QStyleOptionGraphicsItem,
    QWidget,
)

from mechanicscanvas.domain.problem import Problem
from mechanicscanvas.formatting import quantity
from mechanicscanvas.solver.forces import Analysis
from mechanicscanvas.solver.motion import Moment, Motion

from .drawing import (
    arrow_label,
    draw_arrow,
    draw_text,
    force_colour,
    place_label,
    spring_path,
    text_document,
)
from .layout import BLOCK_HEIGHT, BlockSpot, Layout, Point, along, arrange, rope_ends
from .theme import ACCENT, BORDER, DANGER, GRID, SURFACE, TEXT, TEXT_MUTED

_ROPE = "#5a3a00"
_BLOCK = "#fff3c4"
_SOLID = "#d4d4d4"


def _q(point: Point) -> QPointF:
    return QPointF(*point)


class _Backdrop(QGraphicsItem):
    """Everything that never moves: the slope or floor, pulleys and the wall."""

    def __init__(self, layout: Layout) -> None:
        super().__init__()
        self.plan = layout
        self.setZValue(0)
        shape = QPainterPath()
        for ground in layout.grounds:
            shape.addPolygon(QPolygonF([_q(point) for point in ground.outline]))
        for pulley in layout.pulleys:
            shape.addEllipse(_q(pulley.centre), pulley.radius + 4, pulley.radius + 4)
            shape.addRect(QRectF(_q(pulley.bracket), _q(pulley.centre)).normalized())
            shape.addRect(QRectF(pulley.bracket[0] - 46, pulley.bracket[1] - 12, 92, 12))
        if layout.anchor is not None:
            shape.addRect(QRectF(layout.anchor[0] - 40, layout.anchor[1] - 40, 80, 80))
        self._bounds = shape.boundingRect().adjusted(-4, -4, 4, 4)

    def boundingRect(self) -> QRectF:
        return self._bounds

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionGraphicsItem,
        widget: QWidget | None = None,
    ) -> None:
        line = QPen(QColor(TEXT), 2.0)
        line.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        for ground in self.plan.grounds:
            outline = QPolygonF([_q(point) for point in ground.outline])
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(_SOLID))
            painter.drawPolygon(outline)
            painter.setBrush(QBrush(QColor(BORDER), Qt.BrushStyle.Dense7Pattern))
            painter.drawPolygon(outline)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(line)
            painter.drawPolyline(QPolygonF([_q(point) for point in ground.top]))
            painter.setPen(QPen(QColor(BORDER), 1.0))
            painter.drawPolyline(
                QPolygonF([_q(p) for p in (ground.top[-1], *ground.outline[-2:], ground.top[0])])
            )
        for mark in self.plan.angles:
            self._angle(painter, mark.corner, mark.start, mark.sweep, mark.text)
        for pulley in self.plan.pulleys:
            painter.setPen(
                QPen(QColor(BORDER), 6.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            )
            painter.drawLine(_q(pulley.bracket), _q(pulley.centre))
            if not self.plan.grounds:
                x, y = pulley.bracket
                self._hatched(painter, (x, y), (0.0, -1.0), 46.0)
            painter.setPen(QPen(QColor(TEXT), 2.0))
            painter.setBrush(QColor(SURFACE))
            painter.drawEllipse(_q(pulley.centre), pulley.radius, pulley.radius)
            painter.setBrush(QColor(TEXT))
            painter.drawEllipse(_q(pulley.centre), 3, 3)
            painter.setBrush(Qt.BrushStyle.NoBrush)
        if self.plan.anchor is not None and self.plan.anchor_into is not None:
            self._hatched(painter, self.plan.anchor, self.plan.anchor_into, BLOCK_HEIGHT / 2)

    @staticmethod
    def _hatched(painter: QPainter, point: Point, into: Point, half: float) -> None:
        """A wall seen from the side, square to whatever is fixed to it."""
        side = (-into[1], into[0])
        painter.setPen(QPen(QColor(TEXT), 3.0))
        painter.drawLine(_q(along(point, side, -half)), _q(along(point, side, half)))
        painter.setPen(QPen(QColor(TEXT_MUTED), 1.2))
        steps = int(half * 2 / 9)
        for n in range(steps + 1):
            start = along(point, side, -half + n * 2 * half / steps)
            painter.drawLine(_q(start), _q(along(along(start, into, 9), side, 6)))

    @staticmethod
    def _angle(painter: QPainter, corner: Point, start: float, sweep: float, text: str) -> None:
        radius = 40.0
        painter.setPen(QPen(QColor(TEXT), 1.4))
        box = QRectF(corner[0] - radius, corner[1] - radius, 2 * radius, 2 * radius)
        painter.drawArc(box, round(start * 16), round(sweep * 16))
        away = 1.0 if start == 0 else -1.0
        painter.setPen(QPen(QColor(TEXT), 1.0, Qt.PenStyle.DashLine))
        painter.drawLine(_q(corner), QPointF(corner[0] + away * 62, corner[1]))
        middle = math.radians(start + sweep / 2)
        document = text_document(text, TEXT, 14)
        # Steep enough to fit inside the angle, or else just beyond the arc.
        reach = radius + 20
        x = corner[0] + math.cos(middle) * reach - document.size().width() / 2
        y = corner[1] - math.sin(middle) * reach - document.size().height() / 2
        painter.save()
        painter.translate(x, y)
        document.drawContents(painter)
        painter.restore()


class _RopeItem(QGraphicsItem):
    """A rope or spring that follows the blocks."""

    def __init__(self, layout: Layout, link: int, pulley: int | None, *, spring: bool) -> None:
        super().__init__()
        self.plan, self.link, self.pulley, self.spring = layout, link, pulley, spring
        self.path = QPainterPath()
        self.slack = False
        self.setZValue(1)

    def move(self, shift: tuple[float, ...], slack: bool) -> None:
        self.prepareGeometryChange()
        begin, end = rope_ends(self.plan, self.link, shift)
        assert begin is not None and end is not None
        self.slack = slack
        if self.spring:
            self.path = spring_path(_q(begin), _q(end))
            return
        path = QPainterPath(_q(begin))
        if self.pulley is None:
            if slack:
                middle = QPointF((begin[0] + end[0]) / 2, (begin[1] + end[1]) / 2 + 16)
                path.quadTo(middle, _q(end))
            else:
                path.lineTo(_q(end))
        else:
            spot = self.plan.pulleys[self.pulley]
            centre, radius = spot.centre, spot.radius
            box = QRectF(centre[0] - radius, centre[1] - radius, 2 * radius, 2 * radius)
            start = math.degrees(math.atan2(centre[1] - spot.enter[1], spot.enter[0] - centre[0]))
            stop = math.degrees(math.atan2(centre[1] - spot.leave[1], spot.leave[0] - centre[0]))
            path.lineTo(_q(spot.enter))
            path.arcTo(box, start, -((start - stop) % 360))
            path.lineTo(_q(end))
        self.path = path

    def boundingRect(self) -> QRectF:
        return self.path.boundingRect().adjusted(-4, -4, 4, 4)

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionGraphicsItem,
        widget: QWidget | None = None,
    ) -> None:
        style = Qt.PenStyle.DashLine if self.slack else Qt.PenStyle.SolidLine
        colour = force_colour("spring") if self.spring else _ROPE
        pen = QPen(QColor(colour), 2.4, style, Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.drawPath(self.path)


class BlockItem(QGraphicsItem):
    def __init__(self, layout: Layout, index: int, name: str, mass: str) -> None:
        super().__init__()
        self.index = index
        self.spot = layout.blocks[index]
        self.name, self.mass = name, mass
        self.lit = False
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
        self.setZValue(3)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"{name}, {mass}. Double-click to change it.")
        self.setRotation(self.spot.turn)
        self.move(0.0)

    def move(self, distance: float) -> None:
        self.setPos(_q(self.spot.at(distance)))

    def set_lit(self, lit: bool) -> None:
        self.lit = lit
        self.update()

    def boundingRect(self) -> QRectF:
        w, h = self.spot.width, self.spot.height
        return QRectF(-w / 2 - 5, -h / 2 - 5, w + 10, h + 10)

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionGraphicsItem,
        widget: QWidget | None = None,
    ) -> None:
        w, h = self.spot.width, self.spot.height
        box = QRectF(-w / 2, -h / 2, w, h)
        painter.setPen(QPen(QColor(TEXT), 2.0))
        painter.setBrush(QColor(_BLOCK))
        painter.drawRect(box)
        if self.isSelected() or self.lit:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(ACCENT if self.isSelected() else DANGER), 3.0))
            painter.drawRect(box.adjusted(-3, -3, 3, 3))
        painter.setPen(QColor(TEXT))
        font = painter.font()
        font.setPixelSize(16)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(box.adjusted(0, 4, 0, -h / 2 + 4), Qt.AlignmentFlag.AlignCenter, self.name)
        font.setPixelSize(12 if len(self.mass) < 8 else 10)
        font.setBold(False)
        painter.setFont(font)
        painter.drawText(box.adjusted(0, h / 2 - 2, 0, -4), Qt.AlignmentFlag.AlignCenter, self.mass)


class _ForcesItem(QGraphicsItem):
    """All the force arrows, with labels kept clear of one another."""

    def __init__(self) -> None:
        super().__init__()
        self.setZValue(5)
        self._arrows: list[tuple[QPointF, QPointF, str]] = []
        self._labels: list[tuple[QTextDocument, QPointF]] = []
        self._bounds = QRectF()

    def draw_forces(
        self,
        layout: Layout,
        analysis: Analysis,
        shift: tuple[float, ...],
        largest: float,
        ropes: list[_RopeItem],
    ) -> None:
        self.prepareGeometryChange()
        pulleys = analysis.problem.pulleys
        # Blocks with a short rope straight to a neighbour have less room for its arrows.
        joined = [
            not all(pulleys[max(0, i - 1) : i + 1]) for i in range(len(analysis.problem.blocks))
        ]
        self._arrows, self._labels = [], []
        shapes = []
        taken = []
        for index, spot in enumerate(layout.blocks):
            turn = QTransform()
            turn.translate(*spot.at(shift[index]))
            turn.rotate(spot.turn)
            w, h = spot.width, spot.height
            shapes.append(turn)
            taken.append(turn.mapRect(QRectF(-w / 2, -h / 2, w, h)))
        for pulley in layout.pulleys:
            r = pulley.radius
            taken.append(QRectF(pulley.centre[0] - r, pulley.centre[1] - r, 2 * r, 2 * r))
        for ground in layout.grounds:
            for one, two in zip(ground.top, ground.top[1:], strict=False):
                taken += _dots(one, two)
        for rope in ropes:
            steps = max(2, int(rope.path.length() / 10))
            for n in range(steps + 1):
                point = rope.path.pointAtPercent(n / steps)
                wide = 11.0 if rope.spring else 3.0
                taken.append(QRectF(point.x() - wide, point.y() - wide, 2 * wide, 2 * wide))
        waiting = []
        for index, spot in enumerate(layout.blocks):
            centre = spot.at(shift[index])
            for arrow in analysis.arrows[index]:
                if arrow.size <= 1e-9 * largest and arrow.span is None:
                    continue
                size = arrow.size or 1.0
                way = (arrow.x / size, -arrow.y / size)
                if not arrow.size:
                    way = (-spot.forward[0], -spot.forward[1])
                origin = centre
                aim = None
                if arrow.kind == "friction":
                    # Along the surface, where it acts.
                    origin = along(centre, spot.out, -spot.height / 2 + 6)
                    if spot.turn == 0.0:
                        # On a floor there is always room just below the surface.
                        aim = (0.0, 1.0)
                elif arrow.kind == "applied":
                    origin = along(centre, spot.out, 9.0)
                elif arrow.kind == "spring":
                    # Beside the coils rather than on top of them.
                    origin, aim = along(centre, spot.out, 17.0), spot.out
                elif arrow.kind == "tension":
                    aim = spot.out
                elif arrow.kind == "weight" and _pulled_down(analysis, index):
                    origin = along(centre, spot.out, -14.0)
                start = along(origin, way, _edge(spot, way))
                room = {"tension": 40.0 if joined[index] else 78.0, "spring": 96.0}
                for pulley in layout.pulleys:
                    # Stop short of the wheel, however near the block has come to it.
                    for touch in (pulley.enter, pulley.leave):
                        gap = math.dist(start, touch)
                        ahead = math.dist(along(start, way, gap), touch) < 1.0
                        if arrow.kind == "tension" and ahead:
                            room["tension"] = min(room["tension"], gap - 6.0)
                length = 96.0 * arrow.size / largest
                length = min(room.get(arrow.kind, 120.0), max(26.0, length))
                tip = along(start, way, length)
                self._arrows.append((_q(start), _q(tip), force_colour(arrow.kind)))
                taken += _dots(start, tip)
                if aim is None:
                    waiting.append((arrow, _q(tip), QPointF(*way)))
                else:
                    # Along a rope there is no room at the tip: put the label at its side.
                    waiting.append((arrow, _q(along(start, way, length * 0.6)), QPointF(*aim)))
        for arrow, spot_by, direction in waiting:
            document = text_document(arrow_label(arrow), force_colour(arrow.kind))
            size_box = QRectF(QPointF(0, 0), document.size())
            box = place_label(spot_by, direction, size_box, taken)
            taken.append(box)
            self._labels.append((document, box.topLeft()))
        bounds = QRectF()
        for start_point, end_point, _ in self._arrows:
            bounds |= QRectF(start_point, end_point).normalized().adjusted(-8, -8, 8, 8)
        for document, corner in self._labels:
            bounds |= QRectF(corner, document.size())
        self._bounds = bounds

    def boundingRect(self) -> QRectF:
        return self._bounds

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionGraphicsItem,
        widget: QWidget | None = None,
    ) -> None:
        for start, tip, colour in self._arrows:
            draw_arrow(painter, start, tip, colour)
        for document, corner in self._labels:
            draw_text(painter, document, corner)

    def shape(self) -> QPainterPath:
        return QPainterPath()  # Clicks go through to the blocks.


def _dots(start: Point, end: Point) -> list[QRectF]:
    """Small boxes along a line, for labels to keep away from."""
    steps = max(1, int(math.dist(start, end) / 10))
    return [
        QRectF(
            start[0] + (end[0] - start[0]) * n / steps - 4,
            start[1] + (end[1] - start[1]) * n / steps - 4,
            8,
            8,
        )
        for n in range(steps + 1)
    ]


def _pulled_down(analysis: Analysis, index: int) -> bool:
    """A rope pulls this hanging block down, right where its weight would be drawn."""
    return any(
        arrow.kind != "weight" and arrow.y < 0 and abs(arrow.x) < 1e-6 * arrow.size
        for arrow in analysis.arrows[index]
    )


def _edge(spot: BlockSpot, way: Point) -> float:
    """Distance from the centre of a block to its edge in this direction."""
    angle = math.radians(spot.turn)
    x = abs(way[0] * math.cos(angle) + way[1] * math.sin(angle))
    y = abs(-way[0] * math.sin(angle) + way[1] * math.cos(angle))
    return min(
        spot.width / 2 / x if x > 1e-9 else math.inf,
        spot.height / 2 / y if y > 1e-9 else math.inf,
    )


class PictureScene(QGraphicsScene):
    #: The block that was clicked, or −1 when nothing is selected.
    block_selected = Signal(int)
    block_activated = Signal(int)

    def __init__(self, *, grid: bool = True) -> None:
        super().__init__()
        self._grid = grid
        self.blocks: list[BlockItem] = []
        self.ropes: list[_RopeItem] = []
        self.forces = _ForcesItem()
        self.plan: Layout | None = None
        #: Everything the picture covers from the start of the motion to its end.
        self.extent = QRectF()
        self._largest = 1.0
        self._furthest = 1.0
        self._quiet = False
        self._forces_shown = True
        self.selectionChanged.connect(self._selection_changed)

    def set_problem(self, problem: Problem, motion: Motion | None, selected: int = -1) -> None:
        """Draw a problem. Without a motion (it has no solution) there are no arrows."""
        self._quiet = True
        self.clear()
        self.plan = layout = arrange(problem)
        self.addItem(_Backdrop(layout))
        count = len(problem.blocks)
        self.ropes = []
        over = 0
        for link in range(count + 1):
            pulley = None
            if link in (0, count):
                tie = problem.start if link == 0 else problem.end
                if tie is None:
                    continue
                spring = tie.is_spring
            else:
                spring = False
                if problem.pulleys[link - 1]:
                    pulley, over = over, over + 1
            rope = _RopeItem(layout, link, pulley, spring=spring)
            self.addItem(rope)
            self.ropes.append(rope)
        self.blocks = [
            BlockItem(layout, index, block.name, quantity(block.mass, "kg"))
            for index, block in enumerate(problem.blocks)
        ]
        for item in self.blocks:
            self.addItem(item)
        if 0 <= selected < count:
            self.blocks[selected].setSelected(True)
        self.forces = _ForcesItem()
        self.addItem(self.forces)
        self.forces.setVisible(self._forces_shown and motion is not None)
        still = (0.0,) * count
        for rope in self.ropes:
            rope.move(still, False)
        if motion is not None:
            samples = [motion.at(motion.duration * n / 40) for n in range(41)]
            self._largest = max(
                (a.size for m in samples for arrows in m.analysis.arrows for a in arrows),
                default=1.0,
            )
            self._furthest = max(abs(x) for m in samples for x in m.position) or 1.0
            self.show_moment(motion.at(0.0))
        self._quiet = False
        self._measure(motion)

    def _measure(self, motion: Motion | None) -> None:
        """Room for the whole motion, so nothing leaves the window while it plays."""
        self.extent = self.itemsBoundingRect()
        if motion is not None and motion.moves:
            for n in range(1, 9):
                self.show_moment(motion.at(motion.duration * n / 8))
                self.extent |= self.itemsBoundingRect()
            self.show_moment(motion.at(0.0))
        self.setSceneRect(self.extent.adjusted(-400, -400, 400, 400))

    def show_moment(self, moment: Moment) -> None:
        assert self.plan is not None
        # The drawing has no scale of its own: the furthest any block goes fills the space.
        shift = tuple(x / self._furthest * self.plan.travel for x in moment.position)
        for item, distance in zip(self.blocks, shift, strict=True):
            item.move(distance)
        tight = moment.analysis.outcome.tight
        for rope in self.ropes:
            rope.move(shift, not rope.spring and not tight[rope.link])
        self.forces.draw_forces(self.plan, moment.analysis, shift, self._largest, self.ropes)

    @property
    def forces_shown(self) -> bool:
        return self._forces_shown

    def set_forces_shown(self, shown: bool) -> None:
        self._forces_shown = shown
        self.forces.setVisible(shown)

    def light(self, blocks: tuple[int, ...]) -> None:
        for item in self.blocks:
            item.set_lit(item.index in blocks)

    def select(self, index: int) -> None:
        if 0 <= index < len(self.blocks):
            self.clearSelection()
            self.blocks[index].setSelected(True)

    @property
    def selected(self) -> int:
        items = [item for item in self.selectedItems() if isinstance(item, BlockItem)]
        return items[0].index if items else -1

    def _selection_changed(self) -> None:
        if not self._quiet:
            self.light(())
            self.block_selected.emit(self.selected)

    def mouseDoubleClickEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        for item in self.items(event.scenePos()):
            if isinstance(item, BlockItem):
                self.block_activated.emit(item.index)
                event.accept()
                return
        super().mouseDoubleClickEvent(event)

    def drawBackground(self, painter: QPainter, rect: QRectF | object) -> None:
        assert isinstance(rect, QRectF)
        painter.fillRect(rect, QColor(SURFACE))
        if not self._grid:
            return
        painter.setPen(QPen(QColor(GRID), 0))
        step = 24
        x = math.floor(rect.left() / step) * step
        while x < rect.right():
            painter.drawLine(QPointF(x, rect.top()), QPointF(x, rect.bottom()))
            x += step
        y = math.floor(rect.top() / step) * step
        while y < rect.bottom():
            painter.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
            y += step
