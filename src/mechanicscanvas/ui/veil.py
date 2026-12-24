"""A pale cover over the old solution while the text above it no longer matches."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QResizeEvent
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget


class _Veil(QWidget):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 24, 20, 20)
        self.label = QLabel("The text has changed. Press Enter to solve it, or Esc to go back.")
        self.label.setObjectName("veilText")
        self.label.setWordWrap(True)
        self.label.setMinimumWidth(560)
        layout.addWidget(self.label, 0, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(192, 192, 192, 165))
        painter.end()


class Veiled(QWidget):
    """Holds one widget and can cover it."""

    def __init__(self, inner: QWidget, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.inner = inner
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(inner)
        self.veil = _Veil(self)
        self.veil.hide()

    def set_covered(self, covered: bool) -> None:
        # Disabled as well as covered, so the keyboard cannot reach it either.
        self.inner.setEnabled(not covered)
        self.veil.setGeometry(self.rect())
        self.veil.setVisible(covered)
        self.veil.raise_()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.veil.setGeometry(self.rect())
