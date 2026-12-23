"""The window onto the picture: panning, zooming, and the message at the top."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QSize, Qt, Signal
from PySide6.QtGui import (
    QContextMenuEvent,
    QNativeGestureEvent,
    QPainter,
    QResizeEvent,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QMenu,
    QToolButton,
    QWidget,
)

from .icons import icon
from .picture import BlockItem, PictureScene
from .theme import WARNING_TEXT


class PictureView(QGraphicsView):
    """Plain scrolling pans; ⌘/Ctrl + scroll or a pinch zooms."""

    MIN_ZOOM, MAX_ZOOM = 0.3, 4.0
    #: Right-click: what to do ("edit", "friction", "force", "remove") and to which block.
    menu_chosen = Signal(str, int)

    def __init__(self, scene: PictureScene, parent: QWidget | None = None) -> None:
        super().__init__(scene, parent)
        self.picture = scene
        self.setObjectName("pictureView")
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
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
            button.clicked.connect(slot)
            controls_layout.addWidget(button)
        self._place_overlays()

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
        box = self.picture.extent.adjusted(-30, -24, 30, 24)
        self.fitInView(box, Qt.AspectRatioMode.KeepAspectRatio)
        if self.transform().m11() > 1.35:
            self.resetTransform()
            self.scale(1.35, 1.35)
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

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:
        item = next((i for i in self.items(event.pos()) if isinstance(i, BlockItem)), None)
        if item is None:
            return
        self.picture.select(item.index)
        menu = QMenu(self)
        for what, text in (
            ("edit", "Change…"),
            ("friction", "Friction on or off"),
            ("force", "Add a force"),
            ("remove", "Remove"),
        ):
            action = menu.addAction(text)
            action.triggered.connect(
                lambda _checked=False, what=what, index=item.index: self.menu_chosen.emit(
                    what, index
                )
            )
        menu.exec(event.globalPos())
