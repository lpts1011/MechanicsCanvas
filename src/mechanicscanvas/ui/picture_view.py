"""The picture of the problem: clicking a body, panning, zooming, and the message at the top."""

from __future__ import annotations

import re
from dataclasses import replace

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QContextMenuEvent,
    QMouseEvent,
    QNativeGestureEvent,
    QPainter,
    QPolygonF,
    QResizeEvent,
    QWheelEvent,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGraphicsItem,
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QMenu,
    QStyleOptionGraphicsItem,
    QToolButton,
    QWidget,
)

from mechanicscanvas.drawing.picture import Frame, Look, Picture

from . import svg
from .icons import icon
from .theme import SURFACE, WARNING_TEXT

_LARGEST_FIT = 1.5
#: The arrow that shows how a lift or lorry accelerates.
_ACCELERATION = re.compile(r'<g class="motion">.*?</g>', re.S)


class _Drawing(QGraphicsItem):
    """One frame of the picture. The renderer is kept, so playing only loads new shapes."""

    def __init__(self) -> None:
        super().__init__()
        self.renderer = QSvgRenderer()
        self.box = QRectF()

    def show_frame(self, frame: Frame | None) -> None:
        view = frame.view if frame is not None else None
        box = QRectF(view.x, view.y, view.w, view.h) if view is not None else QRectF()
        if box != self.box:
            self.prepareGeometryChange()
            self.box = box
        if frame is not None:
            svg.load(self.renderer, frame.svg)
        self.update()

    def boundingRect(self) -> QRectF:
        return self.box

    def paint(
        self, painter: QPainter, option: QStyleOptionGraphicsItem, widget: QWidget | None = None
    ) -> None:
        if not self.box.isEmpty():
            self.renderer.render(painter, self.box)


class PictureView(QGraphicsView):
    """Plain scrolling pans; ⌘/Ctrl + scroll or a pinch zooms."""

    MIN_ZOOM, MAX_ZOOM = 0.3, 4.0
    #: Another body was selected (−1: none).
    body_selected = Signal(int)
    body_activated = Signal(int)
    #: Right-click: what to do ("edit", "friction", "force", "remove") and to which block.
    menu_chosen = Signal(str, int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setScene(QGraphicsScene(self))
        self.drawing = _Drawing()
        self.scene().addItem(self.drawing)
        self.picture: Picture | None = None
        self.frame: Frame | None = None
        #: Whether right-clicking a body offers to change it.
        self.editable = True
        self.selected = -1
        self.lit: tuple[int, ...] = ()
        self.forces = True
        #: False while the student is still trying.
        self.answers = True
        self.time = 0.0
        self._pressed_at = QPoint()
        self.setObjectName("pictureView")
        self.setAccessibleName("Picture of the problem")
        self.setBackgroundBrush(QColor(SURFACE))
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
        self.viewport().setMouseTracking(True)
        #: Until the reader zooms, the picture keeps filling the window.
        self._fitted = True

        self.banner = QFrame(self)
        self.banner.setObjectName("banner")
        self.banner.setProperty("kind", "problem")
        banner_layout = QHBoxLayout(self.banner)
        banner_layout.setContentsMargins(12, 8, 12, 8)
        self.banner_label = QLabel()
        self.banner_label.setWordWrap(True)
        banner_layout.addWidget(self.banner_label)
        self.banner.hide()

        self.controls = QFrame(self)
        self.controls.setObjectName("canvasControls")
        controls_layout = QHBoxLayout(self.controls)
        controls_layout.setContentsMargins(3, 3, 3, 3)
        controls_layout.setSpacing(2)
        for name, tip, slot in (
            ("zoom-out", "Zoom out (⌘/Ctrl −)", self.zoom_out),
            ("zoom-in", "Zoom in (⌘/Ctrl +)", self.zoom_in),
            ("fit", "Show the whole picture (⌘/Ctrl 0)", self.fit),
        ):
            button = QToolButton()
            button.setIcon(icon(name))
            button.setIconSize(QSize(18, 18))
            button.setToolTip(tip)
            button.setAccessibleName(tip)
            button.clicked.connect(slot)
            controls_layout.addWidget(button)
        self._place_overlays()

    # ----- What is shown ----------------------------------------------------------------

    def show_picture(self, picture: Picture | None, selected: int = -1) -> None:
        """Show another solution, from its start. Without a picture the view is empty."""
        self.picture = picture
        self.time = 0.0
        self.lit = ()
        self.selected = selected
        self._redraw()
        if not 0 <= self.selected < len(self.outlines):
            self.selected = -1

    @property
    def outlines(self) -> tuple[tuple[tuple[float, float], ...], ...]:
        return self.frame.outlines if self.frame is not None else ()

    def _redraw(self) -> None:
        look = Look(self.forces and self.answers, self.selected, self.lit, hide=not self.answers)
        self.frame = self.picture.frame(self.time, look) if self.picture is not None else None
        if self.frame is not None and not self.answers:
            self.frame = replace(self.frame, svg=_ACCELERATION.sub("", self.frame.svg))
        self.drawing.show_frame(self.frame)

    def show_time(self, time: float) -> None:
        if time != self.time:
            self.time = time
            self._redraw()

    def show_forces(self, shown: bool) -> None:
        if shown != self.forces:
            self.forces = shown
            self._redraw()

    def show_answers(self, shown: bool, picture: Picture | None) -> None:
        """Another drawing of the same moment, with or without what gives the answer away."""
        if shown != self.answers or picture is not self.picture:
            self.answers = shown
            self.picture = picture
            self._redraw()

    def light(self, bodies: tuple[int, ...]) -> None:
        """Outline the bodies a step is about."""
        self.lit = bodies
        self._redraw()

    def select(self, index: int) -> None:
        if index == self.selected:
            return
        self.selected = index
        self._redraw()
        self.body_selected.emit(index)

    def body_at(self, place: QPoint) -> int:
        point = self.mapToScene(place)
        for index in range(len(self.outlines) - 1, -1, -1):
            shape = QPolygonF([QPointF(x, y) for x, y in self.outlines[index]])
            if shape.containsPoint(point, Qt.FillRule.OddEvenFill):
                return index
        return -1

    # ----- Mouse ------------------------------------------------------------------------

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self._pressed_at = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        super().mouseReleaseEvent(event)
        place = event.position().toPoint()
        moved = (place - self._pressed_at).manhattanLength()
        # A drag moves the picture; only a click that stays put selects.
        if event.button() == Qt.MouseButton.LeftButton and moved < QApplication.startDragDistance():
            self.select(self.body_at(place))
        self._point_at(place)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        super().mouseMoveEvent(event)
        if not event.buttons():
            self._point_at(event.position().toPoint())

    def _point_at(self, place: QPoint) -> None:
        over = self.body_at(place) >= 0
        self.viewport().setCursor(
            Qt.CursorShape.PointingHandCursor if over else Qt.CursorShape.OpenHandCursor
        )

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        index = self.body_at(event.position().toPoint())
        if index >= 0:
            self.body_activated.emit(index)

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:
        index = self.body_at(event.pos())
        if index < 0 or not self.editable:
            return
        self.select(index)
        menu = QMenu(self)
        for what, text in (
            ("edit", "Change…"),
            ("friction", "Friction on or off"),
            ("force", "Add a force"),
            ("remove", "Remove"),
        ):
            action = menu.addAction(text)
            action.triggered.connect(
                lambda _checked=False, what=what: self.menu_chosen.emit(what, index)
            )
        menu.exec(event.globalPos())

    # ----- Message and buttons on top ---------------------------------------------------

    def show_problem_message(self, text: str) -> None:
        self.banner_label.setText(
            f"<span style='color:{WARNING_TEXT}'><b>⚠</b>&nbsp; {text}</span>"
        )
        self.banner.show()
        self._place_overlays()

    def hide_message(self) -> None:
        self.banner.hide()

    def _place_overlays(self) -> None:
        width = min(620, max(200, self.width() - 40))
        layout = self.banner.layout()
        height = layout.heightForWidth(width) if layout is not None else 40
        self.banner.setFixedSize(width, max(height, 36))
        self.banner.move((self.width() - width) // 2, 12)
        self.controls.adjustSize()
        self.controls.move(
            self.width() - self.controls.width() - 12, self.height() - self.controls.height() - 12
        )
        self.banner.raise_()
        self.controls.raise_()

    # ----- Panning and zooming ----------------------------------------------------------

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._place_overlays()
        if self._fitted:
            self.fit()

    def refit(self) -> None:
        """After the picture changed: fill the window again, unless the reader has zoomed."""
        if self._fitted:
            self.fit()

    def fit(self) -> None:
        self._fitted = True
        box = self.drawing.box
        if box.isEmpty():
            return
        # Room to drag the picture about, without letting it get lost.
        self.scene().setSceneRect(
            box.adjusted(-box.width(), -box.height(), box.width(), box.height())
        )
        self.fitInView(box, Qt.AspectRatioMode.KeepAspectRatio)
        if self.transform().m11() > _LARGEST_FIT:
            self.resetTransform()
            self.scale(_LARGEST_FIT, _LARGEST_FIT)
        self.centerOn(box.center())

    def _zoom(self, factor: float) -> None:
        now = self.transform().m11()
        factor = max(self.MIN_ZOOM, min(self.MAX_ZOOM, now * factor)) / now
        self._fitted = False
        self.scale(factor, factor)

    def zoom_in(self) -> None:
        self._zoom(1.2)

    def zoom_out(self) -> None:
        self._zoom(1 / 1.2)

    def wheelEvent(self, event: QWheelEvent) -> None:
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
            self._zoom(1.0015 ** event.angleDelta().y())
            self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
            event.accept()
            return
        super().wheelEvent(event)

    def viewportEvent(self, event: QEvent) -> bool:
        if (
            isinstance(event, QNativeGestureEvent)
            and event.gestureType() == Qt.NativeGestureType.ZoomNativeGesture
        ):
            self._zoom(1.0 + event.value())
            return True
        return super().viewportEvent(event)
